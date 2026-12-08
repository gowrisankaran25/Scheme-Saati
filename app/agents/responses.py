"""Grounded, offline response composition for the assistant.

Every sentence here is built from database facts and rule-engine output.  No
scheme, amount, link or eligibility claim is invented.  Tamil and Hindi get
translated framing; official scheme names and rule text stay in English.
"""
from __future__ import annotations

from app.agents.language import field_label

TEXTS = {
    "en": {
        "welcome": "Hello! I am Scheme Saathi. I can help you find government schemes, understand eligibility, prepare documents and follow the application process.",
        "can_help": "I can help you:",
        "cap1": "find central and state schemes that match your profile",
        "cap2": "explain eligibility condition by condition",
        "cap3": "build a document checklist",
        "cap4": "walk through the official application steps",
        "found": "Based on your profile, these schemes are worth reviewing:",
        "no_match": "I could not find a strong match in the library. Try adding more profile details or rephrasing your question.",
        "eligible": "Eligible",
        "potential": "Potentially eligible - information needed",
        "ineligible": "Not eligible on the stored conditions",
        "why": "Why",
        "missing": "Information still needed",
        "docs": "Documents to prepare",
        "steps": "How to apply",
        "official": "Official portal",
        "disclaimer": "This is guidance, not an official decision. The department makes the final decision after verifying your documents.",
        "profile_note": "Add these details for a more accurate answer: {fields}.",
        "profile_cta": "You can update them from your profile page.",
        "application_summary": "You are tracking {n} application(s).",
        "no_apps": "You are not tracking any application yet. You can start from the Applications page after applying on the official portal.",
        "saved": "Saved schemes: {n}",
        "uploaded": "already uploaded",
        "needed": "still needed",
        "matched": "{passed} of {total} checked conditions met",
        "conditions_failed": "Conditions not met:",
        "conditions_missing": "We need these facts:",
        "scheme_docs_intro": "For {name}, keep these documents ready:",
        "scheme_steps_intro": "Official application path for {name}:",
        "submit_note": "Scheme Saathi never submits an application or claims government approval on your behalf.",
        "source_note": "Source: {source} ({status}).",
        "sample": "sample data - verify on the official portal",
        "verified": "verified by an administrator",
        "check_official": "Open the official portal for the latest rules, fees and deadlines.",
        "voice_note": "You can use the microphone and have this answer read aloud.",
        "track_intro": "Here is your current tracking summary.",
        "no_scheme_focus": "I need a scheme name to give a precise answer. Tell me the scheme, or ask which schemes match your profile.",
        "documents_note": "OCR and file checks are advisory only. No document is officially verified by this platform.",
        "mandatory_note": "Items marked * are usually mandatory. Optional documents strengthen the file.",
    },
    "ta": {
        "welcome": "வணக்கம்! நான் ஸ்கீம் சாதி. அரசு நலத்திட்டங்களைக் கண்டறிய, தகுதியைப் புரிந்துகொள்ள, ஆவணங்களைத் தயார் செய்ய மற்றும் விண்ணப்பிக்க உதவுகிறேன்.",
        "can_help": "நான் இவற்றில் உதவ முடியும்:",
        "cap1": "உங்கள் சுயவிவரத்திற்கு ஏற்ற மத்திய, மாநில திட்டங்களைக் கண்டறிதல்",
        "cap2": "ஒவ்வொரு நிபந்தனையாக தகுதியை விளக்குதல்",
        "cap3": "ஆவணப் பட்டியலை உருவாக்குதல்",
        "cap4": "அதிகாரப்பூர்வ விண்ணப்ப படிகளை விளக்குதல்",
        "found": "உங்கள் சுயவிவரத்தின் அடிப்படையில் இந்தத் திட்டங்களைப் பரிசீலிக்கலாம்:",
        "no_match": "பொருத்தமான திட்டம் கிடைக்கவில்லை. சுயவிவர விவரங்களைச் சேர்த்து மீண்டும் கேட்கவும்.",
        "eligible": "தகுதி உள்ளது",
        "potential": "தகுதி வாய்ப்புள்ளது - கூடுதல் தகவல் தேவை",
        "ineligible": "தற்போதைய தகவலின்படி தகுதி இல்லை",
        "why": "காரணம்",
        "missing": "இன்னும் தேவையான தகவல்",
        "docs": "தயார் செய்ய வேண்டிய ஆவணங்கள்",
        "steps": "விண்ணப்பிப்பது எப்படி",
        "official": "அதிகாரப்பூர்வ இணையதளம்",
        "disclaimer": "இது வழிகாட்டுதல் மட்டுமே, அதிகாரப்பூர்வ முடிவு அல்ல. ஆவணங்களைச் சரிபார்த்த பிறகு இறுதி முடிவை அரசு துறை எடுக்கும்.",
        "profile_note": "மேலும் துல்லியமான பதிலுக்கு இவற்றைச் சேர்க்கவும்: {fields}.",
        "profile_cta": "சுயவிவரப் பக்கத்தில் புதுப்பிக்கலாம்.",
        "application_summary": "நீங்கள் {n} விண்ணப்பங்களைக் கண்காணிக்கிறீர்கள்.",
        "no_apps": "நீங்கள் இன்னும் எந்த விண்ணப்பத்தையும் கண்காணிக்கவில்லை. அதிகாரப்பூர்வ இணையதளத்தில் விண்ணப்பித்த பிறகு 'விண்ணப்பங்கள்' பக்கத்தில் தொடங்கலாம்.",
        "saved": "சேமித்த திட்டங்கள்: {n}",
        "uploaded": "ஏற்கனவே பதிவேற்றப்பட்டது",
        "needed": "இன்னும் தேவை",
        "matched": "{total} நிபந்தனைகளில் {passed} பொருந்துகின்றன",
        "conditions_failed": "பொருந்தாத நிபந்தனைகள்:",
        "conditions_missing": "இந்தத் தகவல்கள் தேவை:",
        "scheme_docs_intro": "{name} திட்டத்திற்கு இந்த ஆவணங்களைத் தயார் செய்யுங்கள்:",
        "scheme_steps_intro": "{name} திட்டத்திற்கான அதிகாரப்பூர்வ விண்ணப்ப படிகள்:",
        "submit_note": "ஸ்கீம் சாதி உங்கள் சார்பாக விண்ணப்பத்தைச் சமர்ப்பிக்காது; அரசு ஒப்புதலை உறுதி செய்யாது.",
        "source_note": "ஆதாரம்: {source} ({status}).",
        "sample": "மாதிரி தரவு - அதிகாரப்பூர்வ இணையதளத்தில் சரிபார்க்கவும்",
        "verified": "நிர்வாகியால் சரிபார்க்கப்பட்டது",
        "check_official": "சமீபத்திய விதிகள், கட்டணங்கள் மற்றும் காலக்கெடுவுக்கு அதிகாரப்பூர்வ இணையதளத்தைப் பார்க்கவும்.",
        "voice_note": "ஒலிவாங்கியைப் பயன்படுத்தி இந்த பதிலைக் குரலில் கேட்கலாம்.",
        "track_intro": "உங்கள் தற்போதைய கண்காணிப்பு சுருக்கம்.",
        "no_scheme_focus": "துல்லியமான பதிலுக்கு திட்டத்தின் பெயர் தேவை. திட்டத்தைச் சொல்லுங்கள் அல்லது உங்களுக்கான திட்டங்களைக் கேளுங்கள்.",
        "documents_note": "OCR மற்றும் கோப்பு சரிபார்ப்பு உதவி மட்டுமே. இந்த தளம் எந்த ஆவணத்தையும் அதிகாரப்பூர்வமாக சரிபார்க்காது.",
        "mandatory_note": "* குறியிட்டவை பொதுவாக கட்டாயம். விருப்ப ஆவணங்கள் விண்ணப்பத்தை வலுப்படுத்தும்.",
    },
    "hi": {
        "welcome": "नमस्ते! मैं स्कीम साथी हूँ। मैं सरकारी योजनाएँ खोजने, पात्रता समझने, दस्तावेज़ तैयार करने और आवेदन प्रक्रिया में मदद करता हूँ।",
        "can_help": "मैं इनमें मदद कर सकता हूँ:",
        "cap1": "आपकी प्रोफ़ाइल से मेल खाने वाली केंद्रीय और राज्य योजनाएँ खोजना",
        "cap2": "हर शर्त के आधार पर पात्रता समझाना",
        "cap3": "दस्तावेज़ों की सूची बनाना",
        "cap4": "आधिकारिक आवेदन चरण बताना",
        "found": "आपकी प्रोफ़ाइल के आधार पर ये योजनाएँ देखने योग्य हैं:",
        "no_match": "कोई मजबूत मिलान नहीं मिला। प्रोफ़ाइल विवरण जोड़ें या प्रश्न दोबारा पूछें।",
        "eligible": "पात्र",
        "potential": "संभावित पात्र - जानकारी चाहिए",
        "ineligible": "मौजूदा शर्तों पर अपात्र",
        "why": "कारण",
        "missing": "अभी और जानकारी चाहिए",
        "docs": "तैयार करने वाले दस्तावेज़",
        "steps": "आवेदन कैसे करें",
        "official": "आधिकारिक पोर्टल",
        "disclaimer": "यह मार्गदर्शन है, आधिकारिक निर्णय नहीं। दस्तावेज़ सत्यापित करने के बाद अंतिम निर्णय विभाग करता है।",
        "profile_note": "अधिक सटीक उत्तर के लिए ये विवरण जोड़ें: {fields}.",
        "profile_cta": "इन्हें प्रोफ़ाइल पृष्ठ से अपडेट कर सकते हैं।",
        "application_summary": "आप {n} आवेदन ट्रैक कर रहे हैं।",
        "no_apps": "अभी कोई आवेदन ट्रैक नहीं हो रहा। आधिकारिक पोर्टल पर आवेदन के बाद 'आवेदन' पृष्ठ से शुरू कर सकते हैं।",
        "saved": "सहेजी योजनाएँ: {n}",
        "uploaded": "पहले से अपलोड",
        "needed": "अभी चाहिए",
        "matched": "{total} जाँची गई शर्तों में से {passed} पूरी होती हैं",
        "conditions_failed": "पूरी न होने वाली शर्तें:",
        "conditions_missing": "ये जानकारी चाहिए:",
        "scheme_docs_intro": "{name} के लिए ये दस्तावेज़ तैयार रखें:",
        "scheme_steps_intro": "{name} के लिए आधिकारिक आवेदन चरण:",
        "submit_note": "स्कीम साथी आपकी ओर से आवेदन जमा नहीं करता और सरकारी स्वीकृति का दावा नहीं करता।",
        "source_note": "स्रोत: {source} ({status}).",
        "sample": "नमूना डेटा - आधिकारिक पोर्टल पर सत्यापित करें",
        "verified": "प्रशासक द्वारा सत्यापित",
        "check_official": "नवीनतम नियम, शुल्क और समय-सीमा के लिए आधिकारिक पोर्टल देखें।",
        "voice_note": "माइक्रोफ़ोन से बोलें और यह उत्तर सुनें।",
        "track_intro": "आपका वर्तमान ट्रैकिंग सारांश।",
        "no_scheme_focus": "सटीक उत्तर के लिए योजना का नाम चाहिए। योजना बताएँ या पूछें कि आपके लिए कौन-सी योजनाएँ हैं।",
        "documents_note": "OCR और फ़ाइल जाँच केवल सहायक हैं। यह प्लेटफ़ॉर्म किसी दस्तावेज़ को आधिकारिक रूप से सत्यापित नहीं करता।",
        "mandatory_note": "* चिह्नित दस्तावेज़ सामान्यतः आवश्यक होते हैं। वैकल्पिक दस्तावेज़ फ़ाइल को मजबूत करते हैं।",
    },
}


def _tx(lang: str, key: str, **kwargs) -> str:
    text = TEXTS.get(lang, {}).get(key) or TEXTS["en"].get(key) or key
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text


def scheme_name(scheme, lang: str) -> str:
    if lang == "ta" and getattr(scheme, "name_ta", None):
        return scheme.name_ta
    if lang == "hi" and getattr(scheme, "name_hi", None):
        return scheme.name_hi
    return scheme.name


def verdict_label(assessment, lang: str) -> str:
    return {
        "eligible": _tx(lang, "eligible"),
        "potentially_eligible": _tx(lang, "potential"),
        "ineligible": _tx(lang, "ineligible"),
    }[assessment.verdict]


def _official_line(scheme, lang: str) -> str:
    return f"{_tx(lang, 'official')}: {scheme.official_url}"


def _disclaimer(lang: str) -> str:
    return _tx(lang, "disclaimer")


def _profile_note(state: dict, lang: str) -> str:
    missing = state.get("profile_missing") or []
    if not missing:
        return ""
    labels = ", ".join(field_label(f, lang) for f in missing[:3])
    return _tx(lang, "profile_note", fields=labels) + " " + _tx(lang, "profile_cta")


def _assessments(state: dict) -> list:
    return state.get("assessments") or []


def _focus(state: dict):
    assessments = _assessments(state)
    focus_id = state.get("focus_scheme_id")
    for assessment in assessments:
        if assessment.scheme.id == focus_id:
            return assessment
    return assessments[0] if assessments else None


def _doc_lines(state: dict, lang: str) -> list[str]:
    checklist = state.get("checklist") or []
    lines = []
    for item in checklist:
        marker = "✅" if item.get("matched_document") else "⬜"
        status = _tx(lang, "uploaded") if item.get("matched_document") else _tx(lang, "needed")
        mandatory = " *" if item.get("mandatory") else ""
        lines.append(f"{marker} {item['name']}{mandatory} — {status}")
    if lines:
        lines.append(f"_{_tx(lang, 'documents_note')}_")
    return lines


def _compose_greeting(state: dict, lang: str) -> str:
    lines = [
        _tx(lang, "welcome"),
        "",
        _tx(lang, "can_help"),
        f"• {_tx(lang, 'cap1')}",
        f"• {_tx(lang, 'cap2')}",
        f"• {_tx(lang, 'cap3')}",
        f"• {_tx(lang, 'cap4')}",
    ]
    note = _profile_note(state, lang)
    if note:
        lines += ["", note]
    return "\n".join(lines)


def _compose_discovery(state: dict, lang: str) -> str:
    assessments = _assessments(state)
    if not assessments:
        return _tx(lang, "no_match") + "\n\n" + _tx(lang, "disclaimer")
    lines = [_tx(lang, "found"), ""]
    shown = 0
    for assessment in assessments:
        if not assessment.is_actionable:
            continue
        scheme = assessment.scheme
        lines.append(
            f"**{scheme_name(scheme, lang)}** — {verdict_label(assessment, lang)}"
            f" · {_tx(lang, 'matched', passed=len(assessment.passed_rules), total=len(assessment.rules))}"
        )
        lines.append(scheme.short_description)
        if assessment.missing:
            labels = ", ".join(field_label(m['field'], lang) for m in assessment.missing[:2])
            lines.append(f"{_tx(lang, 'missing')}: {labels}")
        lines.append("")
        shown += 1
        if shown >= 3:
            break
    if shown == 0:
        lines.append(_tx(lang, "no_match"))
    note = _profile_note(state, lang)
    if note:
        lines += [note, ""]
    lines.append(_tx(lang, "check_official"))
    lines.append("")
    lines.append(_disclaimer(lang))
    return "\n".join(lines).strip()


def _compose_eligibility(state: dict, lang: str) -> str:
    assessment = _focus(state)
    if not assessment:
        return _tx(lang, "no_match") + "\n\n" + _disclaimer(lang)
    scheme = assessment.scheme
    lines = [
        f"**{scheme_name(scheme, lang)}**",
        f"{verdict_label(assessment, lang)} · {_tx(lang, 'matched', passed=len(assessment.passed_rules), total=len(assessment.rules))}",
        "",
        assessment.summary if lang == "en" else "",
        "",
    ]
    failed = assessment.failed_rules
    if failed:
        lines.append(f"**{_tx(lang, 'conditions_failed')}**")
        for rule in failed[:4]:
            prefix = "" if rule.is_hard else "*"
            lines.append(f"• {prefix}{rule.label} ({rule.actual})")
        lines.append("")
    if assessment.missing:
        lines.append(f"**{_tx(lang, 'conditions_missing')}**")
        for item in assessment.missing[:4]:
            lines.append(f"• {field_label(item['field'], lang)}")
        lines.append("")
    docs = _doc_lines(state, lang)
    if docs:
        lines.append(f"**{_tx(lang, 'docs')}**")
        lines.extend(docs[:6])
        lines.append("")
    if assessment.next_steps:
        lines.append(f"**{_tx(lang, 'steps')}**")
        for index, step in enumerate(assessment.next_steps[:3], start=1):
            lines.append(f"{index}. {step}")
        lines.append("")
    note = _profile_note(state, lang)
    if note:
        lines += [note, ""]
    lines.append(_official_line(scheme, lang))
    lines.append("")
    lines.append(_disclaimer(lang))
    return "\n".join([line for line in lines if line is not None]).strip()


def _compose_documents(state: dict, lang: str) -> str:
    assessment = _focus(state)
    if not assessment:
        return _tx(lang, "no_scheme_focus") + "\n\n" + _disclaimer(lang)
    scheme = assessment.scheme
    lines = [_tx(lang, "scheme_docs_intro", name=scheme_name(scheme, lang)), ""]
    docs = _doc_lines(state, lang)
    lines.extend(docs or ["—"])
    lines += [
        "",
        f"_{_tx(lang, 'mandatory_note')}_",
        "",
        _official_line(scheme, lang),
        "",
        _disclaimer(lang),
    ]
    return "\n".join(lines).strip()


def _compose_application(state: dict, lang: str) -> str:
    assessment = _focus(state)
    if not assessment:
        return _tx(lang, "no_scheme_focus") + "\n\n" + _disclaimer(lang)
    scheme = assessment.scheme
    guidance = state.get("guidance") or {}
    lines = [_tx(lang, "scheme_steps_intro", name=scheme_name(scheme, lang)), ""]
    steps = guidance.get("steps") or []
    for index, step in enumerate(steps, start=1):
        title = step.get("step") if isinstance(step, dict) else str(step)
        detail = step.get("detail") if isinstance(step, dict) else ""
        lines.append(f"{index}. **{title}**" + (f" — {detail}" if detail else ""))
    if not steps:
        lines.append(_tx(lang, "check_official"))
    lines += [
        "",
        _tx(lang, "submit_note"),
        "",
        _official_line(scheme, lang),
        "",
        _disclaimer(lang),
    ]
    return "\n".join(lines)


def _compose_tracking(state: dict, lang: str) -> str:
    followup = state.get("followup") or {}
    lines = [_tx(lang, "track_intro"), ""]
    applications = followup.get("applications") or []
    if applications:
        lines.append(_tx(lang, "application_summary", n=len(applications)))
        for item in applications[:5]:
            lines.append(
                f"• {item['scheme']} — {item['status']} ({item['progress']}%)"
            )
    else:
        lines.append(_tx(lang, "no_apps"))
    lines.append("")
    lines.append(_tx(lang, "saved", n=followup.get("saved_count", 0)))
    reminders = followup.get("reminders") or []
    if reminders:
        lines.append("")
        for reminder in reminders[:3]:
            lines.append(f"• {reminder}")
    lines += ["", _disclaimer(lang)]
    return "\n".join(lines)


def compose(state: dict) -> str:
    lang = state.get("language", "en")
    intent = state.get("intent", "general")
    if intent == "greeting":
        return _compose_greeting(state, lang)
    if intent == "tracking":
        return _compose_tracking(state, lang)
    if intent == "documents":
        return _compose_documents(state, lang)
    if intent == "application":
        return _compose_application(state, lang)
    if intent == "eligibility":
        return _compose_eligibility(state, lang)
    if intent == "discovery":
        return _compose_discovery(state, lang)
    return _compose_greeting(state, lang)


def suggestions(state: dict) -> list[str]:
    lang = state.get("language", "en")
    assessment = _focus(state)
    name = scheme_name(assessment.scheme, lang) if assessment else ""
    if lang == "ta":
        items = [
            f"{name} திட்டத்திற்கு என்ன ஆவணங்கள் தேவை?" if name else "எனக்கு என்ன திட்டங்கள் கிடைக்கும்?",
            f"{name} திட்டத்திற்கு எப்படி விண்ணப்பிப்பது?" if name else "ஆவணப் பட்டியலைக் காட்டு",
            "மாணவர்களுக்கான திட்டங்கள் எவை?",
            "என் விண்ணப்ப நிலையைக் காட்டு",
        ]
    elif lang == "hi":
        items = [
            f"{name} के लिए कौन-से दस्तावेज़ चाहिए?" if name else "मेरे लिए कौन-सी योजनाएँ हैं?",
            f"{name} के लिए आवेदन कैसे करें?" if name else "दस्तावेज़ सूची दिखाएँ",
            "छात्रों के लिए कौन-सी योजनाएँ हैं?",
            "मेरे आवेदन की स्थिति दिखाएँ",
        ]
    else:
        items = [
            f"What documents do I need for {name}?" if name else "Which schemes are available for me?",
            f"How do I apply for {name}?" if name else "Show my document checklist",
            "Which schemes are available for students?",
            "Show my application status",
        ]
    seen = set()
    unique = []
    for item in items:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique[:3]
