"""Document classification engine for Tamil Nadu property documents."""

from __future__ import annotations

import re
from typing import Any

import config
from services.gemini_service import classify_document_with_gemini, is_gemini_configured

# Weighted keyword/regex signals per document type
_CLASSIFICATION_RULES: dict[str, list[tuple[str, float, str]]] = {
    config.DOC_TYPE_EC: [
        (r"\bencumbrance\s+certificate\b", 4.0, "Encumbrance Certificate heading"),
        (r"\bcertificate\s+of\s*encumbrance\b", 4.0, "Certificate of Encumbrance"),
        (r"\bform\s*no\.?\s*(?:15|16)\b", 3.0, "Form No. 15/16"),
        (r"\be\.?c\.?\s*(?:ref(?:erence)?\s*)?no\.?\b", 2.8, "EC reference number"),
        (r"\bappln\s*no\b|\bbook\s*1\b", 2.2, "EC Book 1 / Application No"),
        (r"\bexecutant\b", 2.0, "Executant column"),
        (r"\bclaimant\b", 2.0, "Claimant column"),
        (r"\bconsideration\s*value\b|\bmarket\s*value\b", 1.8, "Consideration / Market Value"),
        (r"\bnature\s+of\s+document\b", 1.8, "Nature of Document column"),
        (r"\bdate\s+of\s+execution\b", 1.8, "Date of Execution"),
        (r"\bsub[\s\-]*registrar\b|\bs\.?r\.?o\.?\b", 1.2, "Sub-Registrar / SRO reference"),
        (r"\b(?:nil\s+encumbrance|no\s+encumbrance)\b", 2.5, "Nil Encumbrance statement"),
        (r"\bdocument\s+no\.?\s*&\s*year\b", 2.0, "Document No. & Year"),
    ],
    config.DOC_TYPE_PATTA: [
        (r"\bland\s*survey\s*record\s*[\-\s]*patta\b", 4.2, "Land Survey Record - Patta"),
        (r"\bpatta\b", 3.2, "Patta keyword"),
        (r"\bchitta\b", 3.2, "Chitta keyword"),
        (r"\badangal\b", 2.8, "Adangal keyword"),
        (r"\bpatta\s*(?:no|number)\.?\b", 3.0, "Patta Number"),
        (r"\btamil\s*nilam\b", 3.0, "Tamil Nilam portal record"),
        (r"\be-services\s+of\s+land\s+records\b", 3.0, "Land Records e-Services"),
        (r"\bhead\s*surveyor\b|\btaluk\s*tahsildar\b", 2.5, "Head Surveyor / Taluk Tahsildar"),
        (r"\bsub[\s\-]*division\b", 1.8, "Sub-division field"),
        (r"\b(?:wet|dry|punja|nanja)\s*(?:land)?\b", 1.4, "Land classification (Wet/Dry/Punja/Nanja)"),
        (r"\b(?:hectare|hec\.?\s*[\-\s]*ares?|ares)\b", 1.8, "Metric land extent (Hectare/Ares)"),
        (r"\brevenue\s+(?:department|village)\b|\btaluk\b", 1.2, "Revenue Village / Taluk"),
        (r"\bregister\s+of\s+holdings\b", 2.5, "Register of Holdings"),
    ],
    config.DOC_TYPE_PARENT: [
        (r"\bparent\s+(?:document|deed|title\s+deed)\b", 4.5, "Parent Document heading"),
        (r"\bmother\s+(?:document|deed)\b", 4.2, "Mother Document reference"),
        (r"\blink\s+document\b", 3.5, "Link Document heading"),
        (r"\bprevious\s+(?:title\s+deed|sale\s+deed|owner)\b", 3.2, "Previous Title / Sale Deed"),
        (r"\b(?:settlement|partition|release|gift)\s+deed\b", 3.5, "Title-chain Settlement/Partition/Gift Deed"),
        (r"\btitle\s+chain\b|\broot\s+of\s+title\b", 2.5, "Root of title reference"),
    ],
    config.DOC_TYPE_SALE_DEED: [
        (r"\b(?:absolute\s+)?(?:deed\s+of\s+sale|sale\s+deed)\b", 4.2, "Sale Deed / Absolute Sale Deed heading"),
        (r"\bvendor\b", 2.4, "Vendor party"),
        (r"\bvendee\b", 2.4, "Vendee party"),
        (r"\bhereinafter\s+called\s+the\s*[\"']?seller[\"']?\b", 3.0, "Seller clause"),
        (r"\bin\s+favour\s+of\b", 2.0, "In favour of party clause"),
        (r"\bof\s+one\s+part\b", 1.8, "Deed party clause (of one part)"),
        (r"\bseller\b.*\bbuyer\b|\bbuyer\b.*\bseller\b", 2.0, "Seller and Buyer parties"),
        (r"\bsale\s+consideration\b", 2.8, "Sale Consideration"),
        (r"\bpurchaser\b", 1.8, "Purchaser"),
        (r"\bwitnesseth\b", 2.0, "Witnesseth deed clause"),
        (r"\bschedule\s+of\s+property\b", 1.5, "Schedule of Property"),
        (r"\bregistration\s+date\b|\bdocument\s+number\b", 1.2, "Document Registration details"),
    ],
    config.DOC_TYPE_DTCP: [
        (r"\bdtcp\b|\bdtcp/", 3.8, "DTCP identifier"),
        (r"\bdirectorate\s+of\s+town\s+and\s+country\s+planning\b", 4.5, "Directorate of Town and Country Planning"),
        (r"\bregularisation\s+of\s+unapproved\s+plots\b", 4.2, "DTCP Plot Regularisation"),
        (r"\bcompetent\s+authority\b", 2.5, "Competent Authority"),
        (r"\bcmda\b", 3.8, "CMDA keyword"),
        (r"\bchennai\s+metropolitan\s+development\s+authority\b", 4.2, "Chennai Metropolitan Development Authority"),
        (r"\blayout\s+approval\b|\bapproved\s+layout\b", 3.2, "Layout Approval"),
        (r"\btechnical\s+clearance\b", 2.5, "Technical Clearance"),
        (r"\bplanning\s+permission\b", 2.0, "Planning Permission"),
        (r"\bopen\s+space\s+reservation\b|\bosr\b", 2.0, "OSR / Open Space Reservation"),
        (r"\blayout\s*/?\s*project\s+name\b|\blayout\s+name\b", 1.8, "Layout / Project Name"),
    ],
    config.DOC_TYPE_GPA: [
        (r"\bgeneral\s+power\s+of\s+attorney\b|\bpower\s+of\s+attorney\b", 4.5, "General Power of Attorney heading"),
        (r"\bhereinafter\s+called\s+the\s+[\"']?principal[\"']?\b", 3.2, "Principal clause"),
        (r"\bhereinafter\s+called\s+the\s+[\"']?attorney[\"']?\b|\battorney\s*/\s*agent\b", 3.2, "Attorney / Agent clause"),
        (r"\bbook\s*4\b|\bregistering\s+officer\b", 2.0, "Registration Book 4 / Registering Officer"),
    ],
    config.DOC_TYPE_TAX: [
        (r"\bproperty\s+tax\s+receipt\b|\bproperty\s+tax\b", 4.0, "Property Tax Receipt heading"),
        (r"\bassessment\s+(?:no|number)\b", 2.8, "Assessment Number"),
        (r"\btax\s+(?:paid|amount|receipt)\b", 2.2, "Tax Payment details"),
        (r"\b(?:corporation|municipality|town\s+panchayat)\b", 1.6, "Local Municipal Authority"),
        (r"\bhalf[\s\-]*year\b", 1.8, "Half-year tax period"),
    ],
    config.DOC_TYPE_BUILDING: [
        (r"\bbuilding\s+plan\s+approval\b|\bbuilding\s+permit\b", 4.2, "Building Plan Approval / Permit"),
        (r"\bsanctioned\s+(?:building\s+)?plan\b", 3.2, "Sanctioned Plan"),
        (r"\bbuilt[\s\-]*up\s+area\b", 2.5, "Built-up Area"),
        (r"\bfloor\s+space\s+index\b|\bfsi\b", 2.4, "FSI / Floor Space Index"),
        (r"\bplanning\s+permit\b", 2.2, "Planning Permit"),
    ],
}

# Negative / non-property indicators to prevent forcing unrelated documents
_NON_PROPERTY_PATTERNS: list[tuple[str, str]] = [
    (r"\btax\s+invoice\b|\bgstin\b|\bbill\s+of\s+supply\b", "Commercial/GST invoice"),
    (r"\bunique\s+identification\s+authority\b|\bmy\s+aadhaar\b|\buidai\b", "Identity document (Aadhaar)"),
    (r"\bincome\s+tax\s+department\b|\bpermanent\s+account\s+number\b", "PAN card"),
    (r"\bcurriculum\s+vitae\b|\bresume\b|\bwork\s+experience\b", "Resume / CV"),
    (r"\baccount\s+statement\b|\bopening\s+balance\b|\bclosing\s+balance\b", "Bank statement"),
    (r"\beb\s+bill\b|\btangedco\b|\belectricity\s+bill\b", "Electricity utility bill"),
]


def _score_rules(text: str, filename: str) -> tuple[dict[str, float], dict[str, list[str]]]:
    """Compute weighted rule scores across all supported document types."""
    scores: dict[str, float] = {dt: 0.0 for dt in config.ALL_SUPPORTED_DOC_TYPES}
    matched_reasons: dict[str, list[str]] = {dt: [] for dt in config.ALL_SUPPORTED_DOC_TYPES}

    lower_text = text.lower()
    lower_name = (filename or "").lower()

    for doc_type, rules in _CLASSIFICATION_RULES.items():
        for pattern, weight, desc in rules:
            if re.search(pattern, lower_text, flags=re.IGNORECASE):
                scores[doc_type] += weight
                matched_reasons[doc_type].append(desc)

    # Mild filename tie-breaker hints (never sufficient on their own!)
    filename_hints = {
        config.DOC_TYPE_EC: [r"\bec\b", r"encumbrance"],
        config.DOC_TYPE_PATTA: [r"patta", r"chitta"],
        config.DOC_TYPE_PARENT: [r"parent", r"mother", r"link_deed"],
        config.DOC_TYPE_SALE_DEED: [r"sale[_\s-]*deed"],
        config.DOC_TYPE_DTCP: [r"dtcp", r"cmda", r"layout"],
        config.DOC_TYPE_TAX: [r"tax"],
        config.DOC_TYPE_BUILDING: [r"building", r"plan[_\s-]*approval"],
        config.DOC_TYPE_GPA: [r"\bgpa\b", r"power[_\s-]*of[_\s-]*attorney"],
    }
    for doc_type, hints in filename_hints.items():
        if scores[doc_type] > 0:
            for hint in hints:
                if re.search(hint, lower_name):
                    scores[doc_type] += 0.6
                    matched_reasons[doc_type].append(f"Filename hint ({hint})")
                    break

    return scores, matched_reasons


def classify_document(
    text: str,
    filename: str = "",
    extraction_status: str = "Success",
    use_ai: bool = False,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """Classify extracted text into one of the supported PurityProp document types."""
    cleaned = (text or "").strip()
    if extraction_status in {"Error", "Unreadable"} or len(cleaned) < 20:
        return {
            "filename": filename,
            "document_type": config.DOC_TYPE_UNKNOWN,
            "confidence": 0.0,
            "status": "Unreadable",
            "reason": (
                "Document text could not be extracted or is unreadable; "
                "cannot classify reliably."
            ),
            "method": "Rule-Based",
            "manual_override": False,
        }

    # Check explicit non-property indicators first if property score is low
    scores, matched_reasons = _score_rules(cleaned, filename)
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top_type, top_score = ranked[0]
    second_type, second_score = ranked[1]

    # Specific check: if both Parent Document and Sale Deed match because a Parent Document
    # contains the words "Sale Deed" inside "Previous Sale Deed" or "Parent Document",
    # Parent Document strong markers should prevail.
    if (
        scores[config.DOC_TYPE_PARENT] >= 3.2
        and top_type == config.DOC_TYPE_SALE_DEED
        and scores[config.DOC_TYPE_PARENT] >= top_score - 1.5
    ):
        top_type = config.DOC_TYPE_PARENT
        top_score = scores[config.DOC_TYPE_PARENT]

    non_prop_hits = [
        label for pat, label in _NON_PROPERTY_PATTERNS if re.search(pat, cleaned, flags=re.IGNORECASE)
    ]
    if non_prop_hits and top_score < 4.5:
        return {
            "filename": filename,
            "document_type": config.DOC_TYPE_UNKNOWN,
            "confidence": 0.15,
            "status": "Unsupported",
            "reason": (
                f"Detected non-property document markers ({', '.join(non_prop_hits)}). "
                "This document cannot be processed as one of the supported Tamil Nadu "
                "property document types."
            ),
            "method": "Rule-Based",
            "manual_override": False,
        }

    # Compute normalized confidence from rule score
    if top_score < 2.2:
        rule_conf = round(min(0.45, top_score / 5.0), 2)
        rule_result = {
            "filename": filename,
            "document_type": config.DOC_TYPE_UNKNOWN,
            "confidence": rule_conf,
            "status": "Unsupported",
            "reason": (
                "Insufficient Tamil Nadu property document identifiers found. "
                "Document does not match EC, Patta/Chitta, Sale Deed, Parent Document, "
                "DTCP/CMDA Approval, or supported optional types."
            ),
            "method": "Rule-Based",
            "manual_override": False,
        }
    else:
        margin = max(0.0, top_score - second_score)
        raw_conf = 0.55 + min(0.32, (top_score - 2.2) * 0.06) + min(0.11, margin * 0.04)
        # Penalize if top two distinct types are nearly tied
        if second_score >= 3.0 and margin < 0.8 and {top_type, second_type} != {
            config.DOC_TYPE_SALE_DEED,
            config.DOC_TYPE_PARENT,
        }:
            raw_conf = min(raw_conf, 0.62)

        conf = round(max(0.0, min(0.98, raw_conf)), 2)
        status = "Classified" if conf >= 0.65 else "Uncertain"
        reasons_str = "; ".join(matched_reasons[top_type][:5])
        rule_result = {
            "filename": filename,
            "document_type": top_type,
            "confidence": conf,
            "status": status,
            "reason": f"Matched signals: {reasons_str}." if reasons_str else "Rule-based match.",
            "method": "Rule-Based",
            "manual_override": False,
        }

    # Optional Gemini AI refinement when enabled and key exists
    if use_ai and is_gemini_configured(api_key_override) and rule_result["status"] in {
        "Uncertain",
        "Unsupported",
    }:
        ai_res = classify_document_with_gemini(
            cleaned, filename=filename, api_key_override=api_key_override
        )
        if ai_res.get("ok"):
            ai_type = ai_res["document_type"]
            ai_conf = float(ai_res["confidence"])
            if ai_type == config.DOC_TYPE_UNKNOWN:
                return {
                    "filename": filename,
                    "document_type": config.DOC_TYPE_UNKNOWN,
                    "confidence": ai_conf,
                    "status": "Unsupported",
                    "reason": f"AI classification: {ai_res['reason']}",
                    "method": "Rule-Based + Gemini AI",
                    "manual_override": False,
                }
            if ai_conf >= 0.65:
                return {
                    "filename": filename,
                    "document_type": ai_type,
                    "confidence": ai_conf,
                    "status": "Classified",
                    "reason": f"Gemini AI classification: {ai_res['reason']}",
                    "method": "Rule-Based + Gemini AI",
                    "manual_override": False,
                }

    return rule_result
