"""Language detection and a glossary for cross-lingual scheme retrieval."""
from __future__ import annotations

import re

SUPPORTED = {"en", "ta", "hi"}

TAMIL_RANGE = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI_RANGE = re.compile(r"[\u0900-\u097F]")

# Maps common Tamil/Hindi query words to English retrieval terms.  This lets a
# Tamil question retrieve English scheme documents without an external
# translation API.  The LLM, when configured, provides higher fidelity.
GLOSSARY = {
    # Tamil
    "திட்டம்": "scheme",
    "திட்டங்கள்": "schemes",
    "அரசு": "government",
    "தகுதி": "eligibility eligible",
    "விவசாயி": "farmer agriculture",
    "விவசாயம்": "farming agriculture",
    "மாணவர்": "student education",
    "மாணவி": "student girl education",
    "கல்வி": "education",
    "உதவித்தொகை": "scholarship",
    "ஆவணம்": "document",
    "ஆவணங்கள்": "documents",
    "சான்று": "certificate",
    "விண்ணப்பம்": "application apply",
    "விண்ணப்பிக்க": "apply application",
    "எப்படி": "how",
    "என்ன": "what",
    "பெண்": "women female",
    "மகளிர்": "women",
    "மருத்துவம்": "health hospital",
    "காப்பீடு": "insurance",
    "வீடு": "housing house",
    "கடன்": "loan credit",
    "தொழில்": "business employment",
    "ஓய்வூதியம்": "pension",
    "உணவு": "food ration",
    "வேலை": "employment job",
    "பயன்": "benefit",
    "பயன்கள்": "benefits",
    "தமிழ்நாடு": "tamil nadu tamilnadu",
    "ஊரக": "rural",
    "நகர": "urban",
    "ஆதார்": "aadhaar",
    "வருமானம்": "income",
    "முதியோர்": "old age senior",
    "விதவை": "widow",
    "கைவினை": "artisan craft",
    "தெரு": "street",
    "வியாபாரி": "vendor",
    "தொடங்க": "start apply",
    "தேவை": "need required",
    # Hindi
    "योजना": "scheme",
    "योजनाएं": "schemes",
    "योजनाएँ": "schemes",
    "सरकारी": "government",
    "पात्रता": "eligibility eligible",
    "किसान": "farmer agriculture",
    "खेती": "farming agriculture",
    "छात्र": "student education",
    "छात्रा": "student girl education",
    "शिक्षा": "education",
    "छात्रवृत्ति": "scholarship",
    "दस्तावेज": "document",
    "दस्तावेज़": "document",
    "प्रमाण": "certificate",
    "आवेदन": "application apply",
    "कैसे": "how",
    "क्या": "what",
    "महिला": "women female",
    "महिलाएं": "women",
    "स्वास्थ्य": "health hospital",
    "बीमा": "insurance",
    "आवास": "housing house",
    "ऋण": "loan credit",
    "व्यवसाय": "business",
    "पेंशन": "pension",
    "भोजन": "food ration",
    "रोजगार": "employment job",
    "लाभ": "benefit",
    "तमिलनाडु": "tamil nadu tamilnadu",
    "ग्रामीण": "rural",
    "शहरी": "urban",
    "आधार": "aadhaar",
    "आय": "income",
    "वृद्ध": "old age senior",
    "विधवा": "widow",
    "शिल्पकार": "artisan craft",
    "विक्रेता": "vendor",
    "चाहिए": "need required",
}

# Translates field labels for follow-up questions in chat.
FIELD_LABELS = {
    "ta": {
        "age": "வயது",
        "gender": "பாலினம்",
        "state": "மாநிலம்",
        "district": "மாவட்டம்",
        "area_type": "பகுதி வகை",
        "occupation": "தொழில்",
        "employment_sector": "வேலைத் துறை",
        "annual_income": "ஆண்டு குடும்ப வருமானம்",
        "category": "சமூகப் பிரிவு",
        "family_size": "குடும்ப உறுப்பினர்கள்",
        "landholding_acres": "நில அளவு",
        "is_student": "மாணவர் நிலை",
        "education_level": "கல்வித் தகுதி",
        "disability_percent": "மாற்றுத்திறன் சதவீதம்",
        "has_aadhaar": "ஆதார் அட்டை",
        "has_bank_account": "வங்கிக் கணக்கு",
        "is_bpl": "வறுமைக் கோட்டுக்குக் கீழ்",
        "owns_pucca_house": "சொந்த வீடு",
        "ration_card_type": "குடும்ப அட்டை வகை",
        "is_street_vendor": "தெரு வியாபாரி",
        "is_artisan": "கைவினைஞர்",
        "has_business": "சொந்தத் தொழில்",
        "is_woman_head": "குடும்பத் தலைவி",
        "marital_status": "திருமண நிலை",
    },
    "hi": {
        "age": "आयु",
        "gender": "लिंग",
        "state": "राज्य",
        "district": "जिला",
        "area_type": "क्षेत्र",
        "occupation": "पेशा",
        "employment_sector": "रोजगार क्षेत्र",
        "annual_income": "वार्षिक पारिवारिक आय",
        "category": "सामाजिक श्रेणी",
        "family_size": "परिवार के सदस्य",
        "landholding_acres": "भूमि",
        "is_student": "छात्र स्थिति",
        "education_level": "शिक्षा",
        "disability_percent": "दिव्यांगता प्रतिशत",
        "has_aadhaar": "आधार कार्ड",
        "has_bank_account": "बैंक खाता",
        "is_bpl": "बीपीएल स्थिति",
        "owns_pucca_house": "पक्का घर",
        "ration_card_type": "राशन कार्ड",
        "is_street_vendor": "स्ट्रीट वेंडर",
        "is_artisan": "शिल्पकार",
        "has_business": "व्यवसाय",
        "is_woman_head": "परिवार की महिला मुखिया",
        "marital_status": "वैवाहिक स्थिति",
    },
}


def detect_language(text: str, fallback: str = "en") -> str:
    if not text:
        return fallback if fallback in SUPPORTED else "en"
    if TAMIL_RANGE.search(text):
        return "ta"
    if DEVANAGARI_RANGE.search(text):
        return "hi"
    return fallback if fallback in SUPPORTED else "en"


def to_english_query(text: str) -> str:
    """Replace known Tamil/Hindi words and strip remaining native script."""
    if not text:
        return ""
    output = text
    for word, replacement in GLOSSARY.items():
        if word in output:
            output = output.replace(word, f" {replacement} ")
    # Drop characters the English retriever cannot use.
    output = TAMIL_RANGE.sub(" ", output)
    output = DEVANAGARI_RANGE.sub(" ", output)
    output = re.sub(r"\s+", " ", output).strip()
    return output or text


def field_label(field: str, language: str) -> str:
    return FIELD_LABELS.get(language, {}).get(field, field.replace("_", " ").title())
