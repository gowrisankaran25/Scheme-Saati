"""The seven specialist agents plus the orchestrator nodes."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta

from flask import current_app

from app.agents import responses
from app.agents.language import detect_language, field_label, to_english_query
from app.agents.state import AgentState
from app.documents.services import build_checklist
from app.extensions import db
from app.models import Application, ChatMessage, GovernmentScheme, Notification, SavedScheme, User
from app.schemes.eligibility import (
    VERDICTS,
    aggregate_missing,
    evaluate_scheme,
    persist_checks,
    summarise,
)
from app.services.llm import get_llm_client
from app.services.rag import get_retriever, invalidate_retriever

GREETINGS = {"hi", "hello", "hey", "vanakkam", "namaste", "good morning", "good evening", "வணக்கம்", "नमस्ते", "नमस्कार"}

INTENT_KEYWORDS = {
    "tracking": ["my application", "application status", "track my", "tracking", "saved scheme", "progress", "நிலை", "स्थिति", "டிராக்", "ट्रैक"],
    "eligibility": ["eligible", "eligibility", "qualify", "am i", "can i get", "do i qualify", "தகுதி", "पात्र"],
    "documents": ["document", "documents", "certificate", "paperwork", "ஆவண", "சான்ற", "दस्तावेज", "दस्तावेज़", "प्रमाण"],
    "application": ["apply", "application", "how to", "procedure", "process", "portal", "submit", "விண்ணப்ப", "எப்படி", "आवेदन", "कैसे", "जमा"],
    "discovery": ["scheme", "schemes", "benefit", "benefits", "available", "find", "திட்ட", "योजना", "लाभ"],
}

SCHEME_ALIASES = {
    "kisan": "pm-kisan",
    "pm kisan": "pm-kisan",
    "fasal bima": "pmfby",
    "pmfby": "pmfby",
    "ayushman": "ayushman-bharat-pmjay",
    "pmjay": "ayushman-bharat-pmjay",
    "cmchis": "cmchis-tamil-nadu",
    "pmay": "pmay-gramin",
    "awas": "pmay-gramin",
    "scholarship": "nsp-post-matric-sc",
    "nsp": "nsp-post-matric-sc",
    "pudhumai": "pudhumai-penn-tn",
    "mudra": "pm-mudra-yojana",
    "stand up": "stand-up-india",
    "svanidhi": "pm-svanidhi",
    "vishwakarma": "pm-vishwakarma",
    "atal": "atal-pension-yojana",
    "jeevan jyoti": "pmjjby",
    "pmjjby": "pmjjby",
    "suraksha bima": "pmsby",
    "pmsby": "pmsby",
    "old age pension": "ignoaps",
    "widow pension": "ignwps",
    "ration": "nfsa-food-security",
    "food": "nfsa-food-security",
    "ujjwala": "pm-ujjwala",
    "surya ghar": "pm-surya-ghar",
    "solar": "pm-surya-ghar",
    "mgnrega": "mgnrega",
    "nrega": "mgnrega",
    "kaushal": "pmkvy-4",
    "pmkvy": "pmkvy-4",
    "magalir": "kalaignar-magalir-urimai",
    "jan dhan": "pm-jan-dhan",
}


def _sum(state: AgentState, node: str, text: str) -> None:
    state.setdefault("summaries", {})[node] = text


def _load_profile(user_id: int | None):
    if not user_id:
        return None
    return db.session.get(User, user_id)


def language_node(state: AgentState) -> dict:
    requested = state.get("language") or "en"
    detected = detect_language(state.get("message", ""), fallback=requested)
    language = detected
    message_en = to_english_query(state.get("message", ""))
    _sum(
        state,
        "language",
        f"Detected {language.upper()} input and prepared an English retrieval query.",
    )
    return {"language": language, "message_en": message_en}


def classify_intent(message: str, message_en: str) -> str:
    text = f"{message} {message_en}".lower()
    words = set(re.findall(r"[a-z]+", message_en.lower()))
    if len(text) < 60 and any(token in text for token in GREETINGS) and not any(
        token in text for token in ("scheme", "eligible", "document", "apply")
    ):
        return "greeting"
    if len(words) <= 3 and text.strip() in GREETINGS:
        return "greeting"

    scores = {intent: 0 for intent in INTENT_KEYWORDS}
    for intent, keywords in INTENT_KEYWORDS.items():
        for keyword in keywords:
            if keyword in text:
                scores[intent] += 3 if " " in keyword else 1
    best = max(scores, key=scores.get)
    if scores[best] == 0:
        return "general"
    # A single ambiguous word such as "application" should not override a
    # clear "how to apply" question.
    if scores["application"] and scores["documents"] and "document" in text:
        return "documents"
    return best


def intent_node(state: AgentState) -> dict:
    intent = classify_intent(state.get("message", ""), state.get("message_en", ""))
    mentioned = _detect_mentioned_scheme(f"{state.get('message', '')} {state.get('message_en', '')}")
    _sum(state, "intent", f"Intent classified as '{intent}'." + (" Scheme referenced by name." if mentioned else ""))
    return {"intent": intent, "mentioned_scheme_id": mentioned}


def _detect_mentioned_scheme(text: str) -> int | None:
    lowered = (text or "").lower()
    for alias, slug in sorted(SCHEME_ALIASES.items(), key=lambda item: -len(item[0])):
        if alias in lowered:
            scheme = GovernmentScheme.query.filter_by(slug=slug, status="active").first()
            if scheme:
                return scheme.id
    return None


def profile_node(state: AgentState) -> dict:
    user = _load_profile(state.get("user_id"))
    if not user or not user.profile:
        core = ["age", "gender", "state", "area_type", "occupation", "annual_income", "category"]
        _sum(state, "profile", "No citizen profile found; the assistant will ask for the details it needs.")
        return {"profile": {}, "profile_missing": core, "profile_completion": 0}

    profile = user.profile
    context = profile.to_eligibility_context()
    missing = [field for field in profile.missing_fields if field in context]
    _sum(
        state,
        "profile",
        f"Profile loaded ({profile.completion_percent}% complete); "
        f"{len(missing)} field(s) missing. No assumptions made.",
    )
    return {
        "profile": context,
        "profile_missing": missing,
        "profile_completion": profile.completion_percent,
    }


def _merge_results(*result_groups) -> list[dict]:
    merged: dict[int, dict] = {}
    for group in result_groups:
        for item in group:
            scheme = item["scheme"]
            if scheme.id not in merged or item["score"] > merged[scheme.id]["score"]:
                merged[scheme.id] = item
    return sorted(merged.values(), key=lambda item: item["score"], reverse=True)


def discovery_node(state: AgentState) -> dict:
    retriever = get_retriever()
    context = state.get("profile") or {}
    intent = state.get("intent", "discovery")
    mentioned = state.get("mentioned_scheme_id")
    last_scheme = state.get("last_scheme_id")
    query = state.get("message_en") or state.get("message", "")

    if mentioned and intent in {"eligibility", "documents", "application"}:
        scheme = db.session.get(GovernmentScheme, mentioned)
        results = [{"scheme": scheme, "score": 1.0, "matched_terms": ["named in question"]}] if scheme else []
        similar = retriever.search(scheme.name if scheme else query, limit=3)
        results = _merge_results(results, similar)
        _sum(state, "discovery", f"Found the scheme named in the question: {scheme.name if scheme else 'none'}.")
    elif last_scheme and intent in {"documents", "application"}:
        scheme = db.session.get(GovernmentScheme, last_scheme)
        results = [{"scheme": scheme, "score": 1.0, "matched_terms": ["from earlier turn"]}] if scheme else []
        results = _merge_results(results, retriever.search(scheme.name if scheme else query, limit=3))
        _sum(state, "discovery", f"Used the scheme discussed earlier: {scheme.name if scheme else 'none'}.")
    else:
        keyword_results = retriever.search(query, limit=8)
        profile_results = retriever.for_profile(context, limit=8) if context else []
        results = _merge_results(keyword_results, profile_results)
        if mentioned:
            scheme = db.session.get(GovernmentScheme, mentioned)
            if scheme:
                results = _merge_results(
                    [{"scheme": scheme, "score": 1.0, "matched_terms": ["named in question"]}], results
                )
        _sum(
            state,
            "discovery",
            f"Semantic + keyword retrieval returned {len(results)} candidate scheme(s) "
            "from the active library.",
        )

    return {"retrieved": results[:10]}


def eligibility_node(state: AgentState) -> dict:
    retrieved = state.get("retrieved") or []
    if not retrieved:
        schemes = GovernmentScheme.query.filter_by(status="active").limit(10).all()
        retrieved = [{"scheme": scheme, "score": 0.0} for scheme in schemes]
    context = state.get("profile") or {}
    assessments = [evaluate_scheme(item["scheme"], context) for item in retrieved]
    assessments.sort(key=lambda a: (VERDICTS[a.verdict]["order"], -a.score, -a.confidence))

    focus = None
    mentioned = state.get("mentioned_scheme_id")
    last_scheme = state.get("last_scheme_id")
    preferred_id = mentioned or (last_scheme if state.get("intent") in {"documents", "application"} else None)
    if preferred_id:
        focus = next((a for a in assessments if a.scheme.id == preferred_id), None)
    if focus is None:
        focus = next((a for a in assessments if a.is_actionable), assessments[0] if assessments else None)

    counts = summarise(assessments)
    payload = [a.to_dict() for a in assessments]
    missing = aggregate_missing(assessments)
    if assessments:
        persist_checks(state.get("user_id"), assessments[:12], source="assistant")

    top = focus
    if top:
        _sum(
            state,
            "eligibility",
            f"{counts['counts']['eligible']} eligible, {counts['counts']['potentially_eligible']} "
            f"need information, {counts['counts']['ineligible']} not eligible. "
            f"Focus: {top.scheme.name} ({top.verdict}).",
        )
    else:
        _sum(state, "eligibility", "No schemes available to assess.")

    return {
        "assessments": assessments,
        "assessment_payload": payload,
        "summary_counts": counts,
        "focus_scheme_id": top.scheme.id if top else None,
        "missing_fields": missing,
    }


def documents_node(state: AgentState) -> dict:
    focus_id = state.get("focus_scheme_id")
    if not focus_id:
        _sum(state, "documents", "No scheme selected, so no checklist was generated.")
        return {"checklist": []}
    scheme = db.session.get(GovernmentScheme, focus_id)
    user = _load_profile(state.get("user_id"))
    checklist = build_checklist(user, scheme) if scheme else []
    matched = sum(1 for item in checklist if item["matched_document"])
    _sum(
        state,
        "documents",
        f"Checklist created for {scheme.name if scheme else 'the scheme'}: "
        f"{matched} of {len(checklist)} document(s) already uploaded.",
    )
    return {"checklist": checklist}


def guidance_node(state: AgentState) -> dict:
    focus_id = state.get("focus_scheme_id")
    if not focus_id:
        _sum(state, "guidance", "No scheme selected for application guidance.")
        return {"guidance": {}}
    scheme = db.session.get(GovernmentScheme, focus_id)
    if not scheme:
        return {"guidance": {}}
    steps = scheme.application_process or []
    guidance = {
        "scheme_id": scheme.id,
        "scheme": scheme.name,
        "steps": steps,
        "official_url": scheme.official_url,
        "application_mode": scheme.application_mode,
        "source_name": scheme.source_name,
        "source_url": scheme.source_url,
        "data_status": scheme.data_status,
        "warnings": [
            "Apply only through the official portal or office listed here.",
            "Scheme Saathi does not submit applications and cannot guarantee approval.",
        ],
    }
    _sum(
        state,
        "guidance",
        f"Prepared {len(steps)} official application step(s); no submission performed.",
    )
    return {"guidance": guidance}


def followup_node(state: AgentState) -> dict:
    user = _load_profile(state.get("user_id"))
    if not user:
        _sum(state, "followup", "No signed-in citizen; follow-up context skipped.")
        return {"followup": {"applications": [], "saved_count": 0, "reminders": []}}

    applications = (
        Application.query.filter_by(user_id=user.id)
        .order_by(Application.last_activity_at.desc())
        .limit(5)
        .all()
    )
    saved_count = SavedScheme.query.filter_by(user_id=user.id).count()
    unread = Notification.query.filter_by(user_id=user.id, is_read=False).count()
    stale_before = datetime.utcnow() - timedelta(days=7)
    stale = [
        app for app in applications
        if app.is_open and app.status != "draft" and app.last_activity_at and app.last_activity_at <= stale_before
    ]
    reminders = [
        f"{app.scheme.name}: no update recorded since {app.last_activity_at.strftime('%d %b %Y')}."
        for app in stale
    ][:2]

    _sum(
        state,
        "followup",
        f"{len(applications)} tracked application(s), {saved_count} saved scheme(s), "
        f"{unread} unread notification(s).",
    )
    return {
        "followup": {
            "applications": [
                {
                    "id": app.id,
                    "scheme": app.scheme.name if app.scheme else "Scheme",
                    "status": app.status_label,
                    "progress": app.progress_percent,
                }
                for app in applications
            ],
            "saved_count": saved_count,
            "unread_notifications": unread,
            "reminders": reminders,
        }
    }


def _llm_context(state: AgentState) -> dict:
    assessments = state.get("assessments") or []
    focus_id = state.get("focus_scheme_id")
    payload = []
    for assessment in assessments[:4]:
        data = assessment.to_dict()
        data["rules"] = [
            {
                "label": rule.label,
                "status": rule.status,
                "is_hard": rule.is_hard,
                "actual": rule.actual,
                "expected": rule.expected,
            }
            for rule in assessment.rules
        ]
        data["description"] = assessment.scheme.short_description
        payload.append(data)
    focus = next((a for a in assessments if a.scheme.id == focus_id), assessments[0] if assessments else None)
    return {
        "profile": state.get("profile") or {},
        "profile_missing": state.get("profile_missing") or [],
        "intent": state.get("intent"),
        "focus_scheme": focus.to_dict() if focus else None,
        "assessments": payload,
        "documents": state.get("checklist") or [],
        "application_guidance": state.get("guidance") or {},
        "tracking": state.get("followup") or {},
        "unanswered_fields": aggregate_missing(assessments),
    }


SYSTEM_PROMPT = """You are Scheme Saathi, a careful assistant for Indian government welfare schemes.
Follow these rules strictly:
1. Use ONLY the provided context for schemes, benefits, eligibility, documents and links.
2. Never invent a scheme, amount, deadline, document, office or URL.
3. Never change an eligibility verdict from the context. Explain it using the rule results.
4. If data_status is "sample", say the details are sample data that must be verified on the official portal.
5. If facts are missing, ask at most 3 short follow-up questions instead of assuming.
6. Never claim to submit an application, officially verify a document, or guarantee approval.
7. Answer in {language}. Use simple sentences and short bullets. Maximum 200 words.
8. Mention the official portal URL for the main scheme.
Return strict JSON with the shape:
{{"answer": "markdown answer", "suggestions": ["short follow-up question", "..."]}}
"""


def synthesize_node(state: AgentState) -> dict:
    language = state.get("language", "en")
    language_name = {"en": "English", "ta": "Tamil", "hi": "Hindi"}.get(language, "English")
    client = get_llm_client()
    provider = "offline"
    llm_error = None
    answer = ""
    suggestion_list: list[str] = []

    if client.available:
        context = _llm_context(state)
        history = state.get("history") or []
        history_text = "\n".join(
            f"{item.get('role', 'user')}: {str(item.get('content', ''))[:400]}" for item in history[-6:]
        )
        user_prompt = (
            "CONTEXT (authoritative JSON):\n"
            + json.dumps(context, ensure_ascii=False, default=str)[:12000]
            + "\n\nRECENT CONVERSATION:\n"
            + (history_text or "(none)")
            + "\n\nCITIZEN QUESTION:\n"
            + state.get("message", "")
        )
        result = client.complete(
            SYSTEM_PROMPT.format(language=language_name),
            user_prompt,
            json_mode=True,
            max_tokens=800,
        )
        if result.ok:
            data = result.as_json()
            answer = (data.get("answer") or "").strip()
            raw_suggestions = data.get("suggestions") or []
            if isinstance(raw_suggestions, list):
                suggestion_list = [str(item)[:200] for item in raw_suggestions if item][:4]
            if not answer and result.text.strip():
                answer = result.text.strip()
            if len(answer) >= 20:
                provider = result.provider
                if result.model:
                    provider = f"{result.provider}:{result.model}"
            else:
                answer = ""
                llm_error = "empty_response"
        else:
            llm_error = result.error

    if not answer:
        answer = responses.compose(state)
        provider = "offline"

    if not suggestion_list:
        suggestion_list = responses.suggestions(state)

    assessments = state.get("assessments") or []
    focus = next(
        (a for a in assessments if a.scheme.id == state.get("focus_scheme_id")),
        assessments[0] if assessments else None,
    )
    if state.get("intent") in {"eligibility", "discovery"} and "official" not in answer.lower() and focus:
        answer += f"\n\nOfficial portal: {focus.scheme.official_url}"
    if state.get("intent") in {"eligibility", "discovery"}:
        disclaimer_marker = "not an official decision" if language == "en" else ""
        if language == "en" and disclaimer_marker not in answer:
            answer += "\n\n_This is guidance, not an official decision._"

    sources = []
    seen = set()
    candidates = [focus] if focus else []
    candidates += [a for a in assessments[:4] if a is not focus]
    for assessment in candidates:
        if not assessment:
            continue
        scheme = assessment.scheme
        if scheme.id in seen:
            continue
        seen.add(scheme.id)
        sources.append(
            {
                "scheme_id": scheme.id,
                "name": scheme.name,
                "slug": scheme.slug,
                "url": scheme.official_url,
                "source_name": scheme.source_name,
                "source_url": scheme.source_url,
                "data_status": scheme.data_status,
                "verified": scheme.is_verified,
                "verdict": assessment.verdict,
            }
        )

    state["sources"] = sources
    _sum(
        state,
        "synthesize",
        f"Answer composed in {language_name} using {'the configured LLM' if provider != 'offline' else 'grounded offline reasoning'}"
        + (f". LLM error: {llm_error}" if llm_error else "."),
    )
    return {
        "answer": answer[:6000],
        "suggestions": suggestion_list[:4],
        "sources": sources,
        "provider": provider,
        "llm_error": llm_error,
    }
