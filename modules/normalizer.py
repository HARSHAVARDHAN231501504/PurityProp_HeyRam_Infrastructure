"""Value normalization and conservative similarity helpers for Tamil Nadu property data."""

from __future__ import annotations

import datetime as dt
import re
from difflib import SequenceMatcher
from typing import Any

# Common Tamil Nadu district/place spelling variants -> canonical lowercase key
_PLACE_SYNONYMS: dict[str, str] = {
    "kancheepuram": "kanchipuram",
    "kanchipuram": "kanchipuram",
    "tiruvallur": "thiruvallur",
    "thiruvallur": "thiruvallur",
    "chingleput": "chengalpattu",
    "chengalpattu": "chengalpattu",
    "chengalpet": "chengalpattu",
    "viluppuram": "villupuram",
    "villupuram": "villupuram",
    "thoothukudi": "thoothukudi",
    "tuticorin": "thoothukudi",
    "trichy": "tiruchirappalli",
    "trichinopoly": "tiruchirappalli",
    "tiruchirappalli": "tiruchirappalli",
    "thiruchirapalli": "tiruchirappalli",
    "pudukottai": "pudukkottai",
    "pudukkottai": "pudukkottai",
    "tirunelveli": "tirunelveli",
    "tinnevelly": "tirunelveli",
    "tambaram": "tambaram",
    "sholinganallur": "sholinganallur",
    "sholinganalloor": "sholinganallur",
    "madras": "chennai",
    "chennai": "chennai",
    "kovai": "coimbatore",
    "coimbatore": "coimbatore",
}

# Common Tamil-English phonetic spelling equivalents for names
_NAME_SPELLING_EQUIV: list[tuple[str, str]] = [
    ("ramaswamy", "ramasamy"),
    ("subramaniyan", "subramanian"),
    ("subramaniam", "subramanian"),
    ("krishnamoorthy", "krishnamurthy"),
    ("moorthy", "murthy"),
    ("laxmi", "lakshmi"),
    ("narayanaswamy", "narayanasamy"),
    ("kuppuswamy", "kuppusamy"),
    ("kandaswamy", "kandasamy"),
    ("shanmugham", "shanmugam"),
    ("srinivasan", "seenivasan"),
    ("venkatesan", "venkatesh"),
    ("meenakshi", "meenatchi"),
    ("ayyappan", "iyyappan"),
    ("karthikeyan", "kartikeyan"),
    ("mohammed", "muhammad"),
    ("mohamed", "muhammad"),
]

# Basic Tamil Unicode -> Latin transliteration map (conservative, readable fallback)
_TAMIL_VOWELS = {
    "அ": "a", "ஆ": "aa", "இ": "i", "ஈ": "ee", "உ": "u", "ஊ": "oo",
    "எ": "e", "ஏ": "e", "ஐ": "ai", "ஒ": "o", "ஓ": "o", "ஔ": "au",
}
_TAMIL_VOWEL_SIGNS = {
    "ா": "aa", "ி": "i", "ீ": "ee", "ு": "u", "ூ": "oo",
    "ெ": "e", "ே": "e", "ை": "ai", "ொ": "o", "ோ": "o", "ௌ": "au", "்": "",
}
_TAMIL_CONSONANTS = {
    "க": "k", "ங": "ng", "ச": "ch", "ஞ": "nj", "ட": "t", "ண": "n",
    "த": "th", "ந": "n", "ன": "n", "ப": "p", "ம": "m", "ய": "y",
    "ர": "r", "ற": "r", "ல": "l", "ள": "l", "ழ": "zh", "வ": "v",
    "ஜ": "j", "ஷ": "sh", "ஸ": "s", "ஹ": "h",
}

_COMMON_TAMIL_TERMS: dict[str, str] = {
    "சென்னை": "chennai",
    "காஞ்சிபுரம்": "kanchipuram",
    "திருவள்ளூர்": "thiruvallur",
    "செங்கல்பட்டு": "chengalpattu",
    "கோயம்புத்தூர்": "coimbatore",
    "மதுரை": "madurai",
    "திருச்சி": "tiruchirappalli",
    "சேலம்": "salem",
    "முருகன்": "murugan",
    "ராமசாமி": "ramasamy",
    "சுப்பிரமணியன்": "subramanian",
    "லட்சுமி": "lakshmi",
    "குமார்": "kumar",
    "கார்த்திக்": "karthik",
    "ராஜேஷ்": "rajesh",
    "செல்வம்": "selvam",
    "அருண்": "arun",
    "பிரியா": "priya",
    "விஜய்": "vijay",
    "ஆனந்த்": "anand",
    "சரவணன்": "saravanan",
    "வெங்கடேசன்": "venkatesan",
    "பாலாஜி": "balaji",
    "மீனாட்சி": "meenakshi",
    "திரு": "thiru",
    "திருமதி": "tmt",
}


def transliterate_tamil_to_latin(text: str) -> tuple[str, bool]:
    """Transliterate Tamil Unicode text to Latin approximation; returns (text, had_tamil)."""
    if not any("\u0B80" <= ch <= "\u0BFF" for ch in text):
        return text, False

    # Replace exact known Tamil tokens first for clean canonical forms
    working = text
    for ta_word, en_word in _COMMON_TAMIL_TERMS.items():
        working = working.replace(ta_word, en_word)

    if not any("\u0B80" <= ch <= "\u0BFF" for ch in working):
        return working, True

    out: list[str] = []
    i = 0
    n = len(working)
    while i < n:
        ch = working[i]
        if ch in _TAMIL_VOWELS:
            out.append(_TAMIL_VOWELS[ch])
        elif ch in _TAMIL_CONSONANTS:
            base = _TAMIL_CONSONANTS[ch]
            next_ch = working[i + 1] if i + 1 < n else ""
            if next_ch in _TAMIL_VOWEL_SIGNS:
                out.append(base + _TAMIL_VOWEL_SIGNS[next_ch])
                i += 1
            else:
                out.append(base + "a")
        elif ch in _TAMIL_VOWEL_SIGNS:
            out.append(_TAMIL_VOWEL_SIGNS[ch])
        else:
            out.append(ch)
        i += 1
    return "".join(out), True


def normalize_survey_number(raw: str | None) -> dict[str, Any]:
    """Normalize Tamil Nadu survey numbers (e.g., 123/4A, 123-4A, S.No. 123/4A)."""
    if not raw or not str(raw).strip():
        return {
            "canonical": None,
            "canonical_list": [],
            "base_numbers": [],
            "subdivisions": [],
        }

    text = str(raw).upper().strip()
    # Strip prefixes like S.No., Sy.No., R.S.No., T.S.No., Survey No.
    text = re.sub(
        r"\b(?:O\.?S\.?|R\.?S\.?|T\.?S\.?|S\.?F\.?|SY\.?|SURVEY|S)\.?\s*NO\.?S?\.?:?\s*",
        " ",
        text,
    )
    # Collapse spaces around slash or hyphen
    text = re.sub(r"\s*([/\-])\s*", r"\1", text)
    # Match tokens like 123/4A, 123-4A, 123/4A1, 123
    tokens = re.findall(r"\b\d{1,5}(?:[/\-][0-9A-Z]{1,6})*\b", text)

    canonical_list: list[str] = []
    base_numbers: list[str] = []
    subdivisions: list[str] = []

    for tok in tokens:
        norm = tok.replace("-", "/")
        # Avoid interpreting 4-digit years like 2023 as survey numbers when alone
        # unless no other token exists and string isn't clearly a date
        parts = norm.split("/")
        base = parts[0].lstrip("0") or "0"
        if len(parts) > 1:
            sub = "/".join(p.strip() for p in parts[1:] if p.strip())
            full = f"{base}/{sub}" if sub else base
            if sub and sub not in subdivisions:
                subdivisions.append(sub)
        else:
            full = base

        if full not in canonical_list:
            canonical_list.append(full)
        if base not in base_numbers:
            base_numbers.append(base)

    return {
        "canonical": ", ".join(canonical_list) if canonical_list else None,
        "canonical_list": canonical_list,
        "base_numbers": base_numbers,
        "subdivisions": subdivisions,
    }


def normalize_subdivision(raw: str | None) -> str | None:
    """Normalize subdivision token such as '4 A', '-4a', '/4A' -> '4A'."""
    if not raw or not str(raw).strip():
        return None
    cleaned = re.sub(r"^[\s/\-]+", "", str(raw).upper().strip())
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned or None


def combine_survey_and_subdivision(
    survey_raw: str | None, subdiv_raw: str | None
) -> dict[str, Any]:
    """Combine separate survey and subdivision fields when applicable."""
    parsed = normalize_survey_number(survey_raw)
    sub = normalize_subdivision(subdiv_raw)
    if sub and parsed["canonical_list"]:
        combined: list[str] = []
        for item in parsed["canonical_list"]:
            if "/" not in item:
                combined.append(f"{item}/{sub}")
            else:
                combined.append(item)
        parsed["canonical_list"] = combined
        parsed["canonical"] = ", ".join(combined)
        if sub not in parsed["subdivisions"]:
            parsed["subdivisions"].append(sub)
    return parsed


def normalize_area(raw: str | None) -> dict[str, Any]:
    """Parse and convert land/built-up area units into Sq.Ft and Sq.M."""
    if not raw or not str(raw).strip():
        return {"sq_ft": None, "sq_m": None, "canonical": None, "raw": raw}

    text = str(raw).strip()
    total_sqft = 0.0
    matched_any = False

    # 1. Special TN Patta notation: "0-05.50 Hectares", "3-65.0 Hec-Ares", or "0.35.0 Hec"
    patta_hec_pattern = re.compile(
        r"(\d+)\s*[-.]\s*(\d{1,2}(?:\.\d+)?)\s*(?:hectares?|hec[\-\s]*ares?|hec|ha)\b",
        flags=re.IGNORECASE,
    )
    consumed_spans: list[tuple[int, int]] = []
    for m in patta_hec_pattern.finditer(text):
        hec = float(m.group(1))
        ares = float(m.group(2))
        sq_m = hec * 10000.0 + ares * 100.0
        total_sqft += sq_m * 10.7639104
        matched_any = True
        consumed_spans.append(m.span())

    # Remove consumed spans so standard patterns don't double-count
    remaining = text
    if consumed_spans:
        chars = list(text)
        for start, end in consumed_spans:
            for idx in range(start, end):
                chars[idx] = " "
        remaining = "".join(chars)

    unit_factors_sqft: list[tuple[str, float]] = [
        (r"sq\.?\s*ft\.?|sq\.?\s*feet|square\s+feet|sft\b", 1.0),
        (r"sq\.?\s*m(?:tr|eter|etre)?s?\.?|square\s+met(?:er|re)s?|m2\b", 10.7639104),
        (r"sq\.?\s*y(?:ar)?ds?\.?|square\s+yards?", 9.0),
        (r"hectares?|hec\b|ha\b", 107639.104),
        (r"ares?\b", 1076.39104),
        (r"acres?\b", 43560.0),
        (r"cents?\b", 435.6),
        (r"grounds?\b", 2400.0),
        (r"kuzhis?\b", 144.0),
    ]

    for unit_pat, factor in unit_factors_sqft:
        regex = re.compile(
            rf"(\d[\d,]*(?:\.\d+)?)\s*(?:{unit_pat})", flags=re.IGNORECASE
        )
        for m in regex.finditer(remaining):
            num_str = m.group(1).replace(",", "")
            try:
                val = float(num_str)
                total_sqft += val * factor
                matched_any = True
            except ValueError:
                pass

    if not matched_any or total_sqft <= 0:
        return {"sq_ft": None, "sq_m": None, "canonical": None, "raw": raw}

    sq_ft = round(total_sqft, 2)
    sq_m = round(total_sqft / 10.7639104, 2)
    return {
        "sq_ft": sq_ft,
        "sq_m": sq_m,
        "canonical": f"{sq_ft:,.2f} Sq.Ft ({sq_m:,.2f} Sq.M)",
        "raw": raw,
    }


def normalize_date(raw: str | None) -> dict[str, Any]:
    """Parse dates in Indian/ISO formats and detect invalid or unusual dates."""
    if not raw or not str(raw).strip():
        return {
            "iso": None,
            "display": None,
            "is_valid": False,
            "is_unusual": False,
            "unusual_reason": None,
        }

    cleaned = str(raw).strip()
    # Remove ordinal suffixes like 1st, 2nd, 3rd, 15th
    cleaned_no_ord = re.sub(r"\b(\d{1,2})(?:st|nd|rd|th)\b", r"\1", cleaned, flags=re.I)
    # Handle deed phrasing: "19 day of July month of 1996 year" or "19 day of July 1996"
    cleaned_no_ord = re.sub(
        r"\b(\d{1,2})\s*day\s*of\s*([A-Za-z]+)\s*(?:month\s*of\s+)?(\d{4})(?:\s*year)?\b",
        r"\1 \2 \3",
        cleaned_no_ord,
        flags=re.I,
    )
    cleaned_no_ord = re.sub(r"\s+", " ", cleaned_no_ord).strip(" ,.")

    formats = [
        "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y",
        "%Y-%m-%d", "%Y/%m/%d",
        "%d %B %Y", "%d %b %Y",
        "%d-%b-%Y", "%d-%B-%Y",
        "%B %d, %Y", "%b %d, %Y",
        "%B %d %Y", "%b %d %Y",
        "%d/%m/%y", "%d-%m-%y",
    ]
    parsed_date: dt.date | None = None
    for fmt in formats:
        try:
            parsed_date = dt.datetime.strptime(cleaned_no_ord, fmt).date()
            break
        except ValueError:
            continue

    if parsed_date is None:
        return {
            "iso": None,
            "display": cleaned,
            "is_valid": False,
            "is_unusual": True,
            "unusual_reason": f"Unrecognized or invalid calendar date format: '{cleaned}'.",
        }

    today = dt.date.today()
    is_unusual = False
    unusual_reason = None
    if parsed_date > today:
        is_unusual = True
        unusual_reason = f"Date {parsed_date.isoformat()} is in the future."
    elif parsed_date.year < 1900:
        is_unusual = True
        unusual_reason = f"Date {parsed_date.isoformat()} is unusually old (before 1900)."

    return {
        "iso": parsed_date.isoformat(),
        "display": parsed_date.strftime("%d-%m-%Y"),
        "is_valid": True,
        "is_unusual": is_unusual,
        "unusual_reason": unusual_reason,
    }


def normalize_doc_number(raw: str | None) -> str | None:
    """Normalize document, Patta, EC, or approval reference numbers."""
    if not raw or not str(raw).strip():
        return None
    val = str(raw).upper().strip()
    val = re.sub(
        r"^(?:(?:DOC(?:UMENT)?|PATTA|EC|REF(?:ERENCE)?|APPROVAL|PERMIT|RECEIPT)\s+(?:NO\.?|NUMBER)?\s*[:\-]?\s*|(?:DOC(?:UMENT)?|PATTA|EC|REF(?:ERENCE)?|APPROVAL|PERMIT|RECEIPT)\s*(?:NO\.?|NUMBER)\s*[:\-]?\s*)",
        "",
        val,
    )
    val = re.sub(r"\s*([/\-])\s*", r"\1", val)
    val = val.replace("-", "/")
    val = re.sub(r"\s+", " ", val).strip()
    return val or None


def normalize_amount(raw: str | None) -> dict[str, Any]:
    """Parse INR sale or tax amounts including lakhs/crores notation."""
    if not raw or not str(raw).strip():
        return {"amount_inr": None, "canonical": None}

    text = str(raw).strip()
    multiplier = 1.0
    if re.search(r"\bcrores?\b|\bcr\b", text, flags=re.IGNORECASE):
        multiplier = 10_000_000.0
    elif re.search(r"\blakhs?\b|\blacs?\b", text, flags=re.IGNORECASE):
        multiplier = 100_000.0

    m = re.search(r"(\d[\d,]*(?:\.\d+)?)", text)
    if not m:
        return {"amount_inr": None, "canonical": None}

    try:
        num = float(m.group(1).replace(",", "")) * multiplier
        return {"amount_inr": round(num, 2), "canonical": f"INR {num:,.2f}"}
    except ValueError:
        return {"amount_inr": None, "canonical": None}


def normalize_location(raw: str | None) -> str | None:
    """Normalize Tamil Nadu village, taluk, district, or location strings."""
    if not raw or not str(raw).strip():
        return None
    translit, _ = transliterate_tamil_to_latin(str(raw))
    cleaned = translit.lower().strip()
    cleaned = re.sub(
        r"\b(?:revenue|village|taluk|tk|district|dist|dt|post|po|chennai\s+district)\b\.?",
        " ",
        cleaned,
    )
    cleaned = re.sub(r"[^\w\s]", " ", cleaned)
    tokens = [
        _PLACE_SYNONYMS.get(tok, tok)
        for tok in cleaned.split()
        if tok
    ]
    return " ".join(tokens) if tokens else None


def normalize_name(raw: str | None) -> dict[str, Any]:
    """Normalize person/entity name, stripping honorifics and relation clauses."""
    if not raw or not str(raw).strip():
        return {"canonical": None, "tokens": [], "had_tamil": False}

    translit, had_tamil = transliterate_tamil_to_latin(str(raw))
    text = translit.lower().strip()

    # Strip trailing parent/spouse relation suffixes (even if W/o or S/o glued to end of name)
    text = re.split(
        r"(?:\b|\s*)(?:s/o|d/o|w/o|c/o)\b|\b(?:son\s+of|daughter\s+of|wife\s+of|care\s+of)\b",
        text,
        maxsplit=1,
    )[0]
    # Strip role annotations like (Executant), (Claimant), (Vendor), (Vendee)
    text = re.sub(
        r"\(\s*(?:executant|claimant|vendor|vendee|seller|buyer|purchaser|donee|donor)\s*\)",
        " ",
        text,
    )
    # Remove honorifics
    text = re.sub(
        r"\b(?:mr|mrs|ms|miss|shri|sri|smt|thiru|tmt|selvi|dr|late|m/s|messrs)\.?\b",
        " ",
        text,
    )
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # Apply common Tamil-English phonetic canonicalizations
    for variant, canon in _NAME_SPELLING_EQUIV:
        text = re.sub(rf"\b{re.escape(variant)}\b", canon, text)

    tokens = [t for t in text.split() if t]
    # Sort tokens carefully only as a secondary token-set representation;
    # keep ordered canonical for primary display
    return {
        "canonical": " ".join(tokens) if tokens else None,
        "tokens": tokens,
        "had_tamil": had_tamil,
    }


def _name_pair_similarity(norm_a: dict[str, Any], norm_b: dict[str, Any]) -> tuple[float, str]:
    """Compute conservative similarity between two normalized name dicts."""
    canon_a = norm_a.get("canonical") or ""
    canon_b = norm_b.get("canonical") or ""
    if not canon_a or not canon_b:
        return 0.0, "empty"

    if canon_a == canon_b:
        return 1.0, "exact"

    tokens_a = norm_a.get("tokens", [])
    tokens_b = norm_b.get("tokens", [])

    # Check initial + surname / given name reordering: "R Kumar" vs "Kumar R" or "Rajesh Kumar"
    set_a = set(tokens_a)
    set_b = set(tokens_b)
    if set_a == set_b and set_a:
        return 0.96, "token_reordered"

    # Check single-letter initial match against full first/last token, e.g., "R Kumar" vs "Ramesh Kumar"
    long_a = [t for t in tokens_a if len(t) > 1]
    long_b = [t for t in tokens_b if len(t) > 1]
    init_a = [t for t in tokens_a if len(t) == 1]
    init_b = [t for t in tokens_b if len(t) == 1]

    if long_a and long_b and set(long_a) == set(long_b):
        if init_a and init_b and set(init_a) == set(init_b):
            return 0.96, "initial_match"
        # One has an initial, the other omits it -> uncertain/needs review
        return 0.78, "initial_omitted"

    if long_a and long_b and (set(long_a) & set(long_b)):
        # Shared main name plus initial expansion like "R Kumar" vs "Rajesh Kumar"
        if init_a and not init_b:
            extra_b = [t for t in long_b if t not in set(long_a)]
            if any(eb.startswith(ia) for ia in init_a for eb in extra_b):
                return 0.80, "possible_initial_expansion"
        if init_b and not init_a:
            extra_a = [t for t in long_a if t not in set(long_b)]
            if any(ea.startswith(ib) for ib in init_b for ea in extra_a):
                return 0.80, "possible_initial_expansion"

    seq_ratio = SequenceMatcher(None, canon_a, canon_b).ratio()
    if norm_a.get("had_tamil") or norm_b.get("had_tamil"):
        # Be slightly conservative with cross-script transliterations
        if seq_ratio >= 0.86:
            return seq_ratio, "transliteration_match"
        if seq_ratio >= 0.65:
            return seq_ratio, "transliteration_uncertain"

    return seq_ratio, "fuzzy"


def compare_name_lists(
    names_a: list[str],
    names_b: list[str],
) -> dict[str, Any]:
    """Compare two lists of names conservatively.

    Returns status in {'Match', 'Needs manual or professional review', 'Conflict'}.
    """
    norm_list_a = [normalize_name(n) for n in names_a if normalize_name(n)["canonical"]]
    norm_list_b = [normalize_name(n) for n in names_b if normalize_name(n)["canonical"]]

    if not norm_list_a or not norm_list_b:
        return {"status": "Cannot compare", "score": 0.0, "reason": "Insufficient name data."}

    best_score = 0.0
    best_kind = ""
    for na in norm_list_a:
        for nb in norm_list_b:
            score, kind = _name_pair_similarity(na, nb)
            if score > best_score:
                best_score = score
                best_kind = kind

    if best_score >= 0.90:
        return {
            "status": "Match",
            "score": round(best_score, 2),
            "reason": f"Names match after normalization ({best_kind}).",
        }
    if best_score >= 0.68:
        return {
            "status": "Needs manual or professional review",
            "score": round(best_score, 2),
            "reason": (
                f"Partial or phonetic name similarity ({best_kind}, score {best_score:.2f}); "
                "requires manual confirmation."
            ),
        }
    return {
        "status": "Conflict",
        "score": round(best_score, 2),
        "reason": f"Names do not match (similarity score {best_score:.2f}).",
    }


def split_party_names(raw: str | None) -> list[str]:
    """Split multi-party strings (e.g. 'A, B and C' or 'A / B') into individual names."""
    if not raw or not str(raw).strip():
        return []
    parts = re.split(r"\s*(?:,|;|/|\band\b|\b&\b|\bto\b|\bin\s+favour\s+of\b)\s*", str(raw), flags=re.I)
    cleaned = []
    for p in parts:
        p = p.strip(" .:-")
        if len(p) >= 2:
            cleaned.append(p)
    return cleaned
