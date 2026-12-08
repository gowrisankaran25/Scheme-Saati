"""Document checklist logic shared by the document centre and agents."""
from __future__ import annotations

from app.models import UploadedDocument

DOC_TYPE_KEYWORDS = {
    "aadhaar": ["aadhaar", "aadhar", "uid", "identity"],
    "income_certificate": ["income", "salary", "itr"],
    "caste_certificate": ["caste", "community", "sc", "st", "obc"],
    "ration_card": ["ration", "family card", "priority", "aay"],
    "bank_passbook": ["bank", "passbook", "account", "ifsc"],
    "land_record": ["land", "patta", "chitta", "khatauni", "property", "record"],
    "birth_certificate": ["birth"],
    "marksheet": ["marksheet", "mark sheet", "certificate", "study", "admission", "school", "qualification"],
    "disability_certificate": ["disability", "divyang"],
    "domicile": ["domicile", "residence", "address"],
    "photograph": ["photo", "photograph"],
}


def expected_doc_type(required_name: str) -> str | None:
    name = (required_name or "").lower()
    best = None
    best_score = 0
    for doc_type, keywords in DOC_TYPE_KEYWORDS.items():
        score = sum(1 for keyword in keywords if keyword in name)
        if score > best_score:
            best, best_score = doc_type, score
    return best


def _matches(doc: UploadedDocument, required_name: str) -> bool:
    expected = expected_doc_type(required_name)
    if expected and doc.doc_type == expected:
        return True
    detected = (doc.extracted_fields or {}).get("detected_doc_type")
    if expected and detected == expected:
        return True
    required_tokens = {t for t in (required_name or "").lower().split() if len(t) > 3}
    haystack = f"{doc.doc_type} {doc.original_filename} {doc.doc_type_label}".lower()
    return any(token in haystack for token in required_tokens)


def build_checklist(user, scheme) -> list[dict]:
    documents = []
    if user is not None and getattr(user, "is_authenticated", False):
        documents = list(
            UploadedDocument.query.filter_by(user_id=user.id)
            .order_by(UploadedDocument.created_at.desc())
            .limit(100)
            .all()
        )
        # Prefer documents explicitly linked to this scheme.
        documents.sort(key=lambda d: 0 if d.scheme_id == scheme.id else 1)

    checklist = []
    for requirement in scheme.required_documents:
        matched = next((doc for doc in documents if _matches(doc, requirement.name)), None)
        checklist.append(
            {
                "name": requirement.name,
                "description": requirement.description,
                "mandatory": requirement.mandatory,
                "expected_doc_type": expected_doc_type(requirement.name),
                "status": "uploaded" if matched else "missing",
                "matched_document": (
                    {"id": matched.id, "filename": matched.original_filename, "status": matched.status}
                    if matched
                    else None
                ),
            }
        )
    return checklist


def checklist_progress(user, scheme) -> dict:
    checklist = build_checklist(user, scheme)
    total = len(checklist)
    done = sum(1 for item in checklist if item["matched_document"])
    mandatory = [item for item in checklist if item["mandatory"]]
    mandatory_done = sum(1 for item in mandatory if item["matched_document"])
    return {
        "items": checklist,
        "total": total,
        "done": done,
        "percent": int(round(done / total * 100)) if total else 0,
        "mandatory_total": len(mandatory),
        "mandatory_done": mandatory_done,
    }
