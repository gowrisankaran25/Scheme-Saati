"""Document text extraction with graceful degradation.

Backends:
* PDF  -> native text layer through PyMuPDF (no external binary needed)
* Image/PDF scans -> Tesseract through pytesseract (optional install)

When Tesseract is missing the upload still succeeds and is explicitly marked
`ocr_unavailable` so the citizen can review the file manually.  OCR output is
advisory and never treated as official verification.
"""
from __future__ import annotations

import io
import re
import shutil
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

try:  # optional dependency
    import pytesseract
    from pytesseract import Output
except Exception:  # pragma: no cover - depends on the environment
    pytesseract = None
    Output = None

try:  # PyMuPDF is a hard dependency but keep the app bootable without it.
    import fitz
except Exception:  # pragma: no cover
    fitz = None

Image.MAX_IMAGE_PIXELS = 60_000_000

MAX_TEXT_CHARS = 20_000

FIELD_PATTERNS = {
    "date_of_birth": [
        r"(?:date\s*of\s*birth|dob|பிறந்த\s*தேதி|जन्म\s*तिथि)\s*[:\-]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})",
        r"\b(\d{2}[/-]\d{2}[/-]\d{4})\b",
    ],
    "gender": [r"\b(male|female|transgender)\b", r"\b(ஆண்|பெண்)\b"],
    "name": [
        r"(?:^|\n)\s*(?:name|नाम|பெயர்)\s*[:\-]\s*([A-Za-z\u0B80-\u0BFF\u0900-\u097F .]{3,60})",
    ],
    "annual_income": [
        r"(?:annual\s*income|income|வருமானம்|आय)\s*[:\-]?\s*(?:rs\.?|₹|inr)?\s*([\d,]{3,12})",
    ],
    "father_name": [
        r"(?:father'?s?\s*name|पिता\s*का\s*नाम)\s*[:\-]\s*([A-Za-z .]{3,60})",
    ],
}

DOC_TYPE_HINTS = {
    "aadhaar": ["aadhaar", "aadhar", "unique identification", "ஆதார்", "आधार"],
    "income_certificate": ["income certificate", "வருமான சான்று", "आय प्रमाण"],
    "caste_certificate": ["community certificate", "caste certificate", "சாதி சான்று", "जाति प्रमाण"],
    "ration_card": ["ration card", "family card", "குடும்ப அட்டை", "राशन कार्ड"],
    "bank_passbook": ["passbook", "account number", "ifsc", "பாஸ்புக்", "पासबुक"],
    "land_record": ["patta", "chitta", "land record", "பட்டா", "भूमि"],
    "birth_certificate": ["birth certificate", "பிறப்பு சான்று", "जन्म प्रमाण"],
    "marksheet": ["marksheet", "mark sheet", "consolidated mark", "மதிப்பெண்", "अंकतालिका"],
    "disability_certificate": ["disability", "divyang", "மாற்றுத்திறன்", "विकलांग"],
    "domicile": ["domicile", "residence certificate", "இருப்பிடச் சான்று", "निवास प्रमाण"],
}

AADHAAR_RE = re.compile(r"\b(\d{4}\s?\d{4}\s?\d{4})\b")


def _tesseract_binary() -> str | None:
    try:
        from flask import current_app

        configured = current_app.config.get("TESSERACT_CMD", "")
    except RuntimeError:
        configured = ""
    if configured and Path(configured).exists():
        return configured
    return shutil.which("tesseract")


def configure_tesseract() -> bool:
    if pytesseract is None:
        return False
    binary = _tesseract_binary()
    if not binary:
        return False
    pytesseract.pytesseract.tesseract_cmd = binary
    return True


def ocr_status() -> dict:
    binary = _tesseract_binary()
    available = bool(pytesseract is not None and binary)
    return {
        "available": available,
        "backend": "tesseract" if available else "pdf-text-only",
        "tesseract_path": binary,
        "pytesseract_installed": pytesseract is not None,
        "message": (
            "Tesseract OCR is available for images and scanned PDFs."
            if available
            else "Tesseract is not installed. PDFs with a text layer are still read; "
            "images and scanned PDFs are marked for manual review."
        ),
    }


def preprocess_image(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    image = image.convert("L")
    if image.width < 1400:
        ratio = 1400 / max(image.width, 1)
        image = image.resize((int(image.width * ratio), int(image.height * ratio)), Image.LANCZOS)
    return ImageOps.autocontrast(image)


def _ocr_image(image: Image.Image, language: str) -> tuple[str, float | None]:
    if not configure_tesseract():
        return "", None
    processed = preprocess_image(image)
    text = pytesseract.image_to_string(processed, lang=language or "eng")
    confidence = None
    try:
        data = pytesseract.image_to_data(
            processed, lang=language or "eng", output_type=Output.DICT
        )
        scores = []
        for raw in data.get("conf", []):
            try:
                value = float(raw)
            except (TypeError, ValueError):
                continue
            if value >= 0:
                scores.append(value)
        if scores:
            confidence = round(sum(scores) / len(scores) / 100, 3)
    except Exception:  # confidence is best-effort only
        confidence = None
    return text, confidence


def _extract_pdf_text(path: Path) -> str:
    if fitz is None:
        return ""
    chunks: list[str] = []
    try:
        with fitz.open(path) as pdf:
            for page in list(pdf)[:8]:
                chunks.append(page.get_text() or "")
    except Exception:
        return ""
    return "\n".join(chunks).strip()


def _ocr_pdf(path: Path, language: str) -> tuple[str, float | None]:
    if fitz is None or not configure_tesseract():
        return "", None
    texts, confidences = [], []
    try:
        with fitz.open(path) as pdf:
            for page in list(pdf)[:4]:
                pix = page.get_pixmap(dpi=200)
                image = Image.open(io.BytesIO(pix.tobytes("png")))
                text, confidence = _ocr_image(image, language)
                texts.append(text)
                if confidence is not None:
                    confidences.append(confidence)
    except Exception:
        return "", None
    return "\n".join(texts).strip(), (round(sum(confidences) / len(confidences), 3) if confidences else None)


def guess_doc_type(text: str) -> str | None:
    lowered = (text or "").lower()
    best = None
    best_hits = 0
    for doc_type, hints in DOC_TYPE_HINTS.items():
        hits = sum(1 for hint in hints if hint in lowered)
        if hits > best_hits:
            best, best_hits = doc_type, hits
    return best


def _parse_income(value: str) -> int | None:
    digits = re.sub(r"[^\d]", "", value or "")
    if not digits:
        return None
    try:
        return int(digits)
    except ValueError:
        return None


def extract_fields(text: str) -> dict:
    """Extract a few safe fields. Aadhaar is always reduced to last 4 digits."""
    fields: dict = {}
    warnings: list[str] = []
    normalized = (text or "").replace("\u00a0", " ")

    aadhaar_matches = AADHAAR_RE.findall(normalized)
    if aadhaar_matches:
        last4 = re.sub(r"\D", "", aadhaar_matches[0])[-4:]
        fields["aadhaar_last4"] = last4
        fields["aadhaar_masked"] = f"XXXX XXXX {last4}"
        warnings.append("An Aadhaar number was detected and masked. Only the last four digits are stored.")

    for field, patterns in FIELD_PATTERNS.items():
        for pattern in patterns:
            match = re.search(pattern, normalized, flags=re.IGNORECASE)
            if not match:
                continue
            value = (match.group(1) or "").strip()
            if not value:
                continue
            if field == "annual_income":
                parsed = _parse_income(value)
                if parsed is not None:
                    fields[field] = parsed
            elif field == "gender":
                fields[field] = value.lower()
            else:
                fields[field] = value[:80]
            break

    doc_type = guess_doc_type(normalized)
    if doc_type:
        fields["detected_doc_type"] = doc_type
    return {"fields": fields, "warnings": warnings}


def process_document(path: Path, language: str = "eng") -> dict:
    """Run the best available extraction pipeline for an uploaded file."""
    result = {
        "status": "needs_review",
        "ocr_backend": None,
        "text": "",
        "fields": {},
        "confidence": None,
        "warnings": [],
        "message": "",
    }
    if not path.exists():
        result["status"] = "rejected"
        result["message"] = "The stored file could not be found."
        return result

    suffix = path.suffix.lower().lstrip(".")
    text = ""
    confidence = None
    backend = None

    if suffix == "pdf":
        text = _extract_pdf_text(path)
        if len(re.sub(r"\s+", "", text)) >= 40:
            backend = "pymupdf"
        else:
            text, confidence = _ocr_pdf(path, language)
            backend = "tesseract-pdf" if text else None
    else:
        try:
            with Image.open(path) as image:
                text, confidence = _ocr_image(image, language)
                backend = "tesseract" if text else None
        except (UnidentifiedImageError, OSError):
            result["status"] = "rejected"
            result["message"] = "The image format could not be read."
            return result

    text = (text or "").strip()[:MAX_TEXT_CHARS]
    if not text:
        status = ocr_status()
        result.update(
            {
                "status": "ocr_unavailable",
                "ocr_backend": backend or "none",
                "message": status["message"],
            }
        )
        return result

    extracted = extract_fields(text)
    result.update(
        {
            "status": "extracted",
            "ocr_backend": backend,
            "text": text,
            "fields": extracted["fields"],
            "warnings": extracted["warnings"]
            + ["Extracted text is advisory. Compare it with the original document."],
            "confidence": confidence,
            "message": "Text extracted. Please review the details before relying on them.",
        }
    )
    if confidence is not None and confidence < 0.55:
        result["status"] = "needs_review"
        result["warnings"].append("Low OCR confidence. Please review this document manually.")
    return result
