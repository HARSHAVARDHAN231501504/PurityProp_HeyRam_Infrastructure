"""Structured information extraction for Tamil Nadu property documents."""

from __future__ import annotations

import re
from typing import Any

import config
from modules import normalizer
from modules.schemas import (
    get_schema_for_document_type,
    make_field_entry,
)
from services.gemini_service import extract_fields_with_gemini, is_gemini_configured


def _find_page_for_snippet(pages: list[dict[str, Any]], snippet: str | None) -> int | None:
    """Locate the 1-based page number where an extracted snippet appears."""
    if not snippet or not pages:
        return 1 if pages else None
    needle = re.sub(r"\s+", " ", str(snippet)).strip().lower()
    if not needle:
        return 1
    for p in pages:
        page_text = re.sub(r"\s+", " ", p.get("text", "")).lower()
        if needle in page_text:
            return int(p["page"])
    # Fallback: check partial token match
    tokens = [t for t in needle.split() if len(t) >= 3]
    if tokens:
        for p in pages:
            page_text = p.get("text", "").lower()
            if all(t in page_text for t in tokens[:3]):
                return int(p["page"])
    return 1


def _clean_captured_value(val: str | None) -> str | None:
    """Trim extraneous punctuation and collapse internal whitespace."""
    if not val:
        return None
    cleaned = re.sub(r"[ \t]+", " ", val).strip(" \t\r\n:;|,.")
    if cleaned.endswith("-") and not cleaned.endswith("/-"):
        cleaned = cleaned.rstrip("-").strip()
    return cleaned or None


def _is_garbled_value(val: str) -> bool:
    """Detect OCR-garbled or explicitly uncertain placeholders."""
    if not val:
        return False
    if "???" in val or "###" in val or "\ufffd" in val:
        return True
    non_space = re.sub(r"\s+", "", val)
    if not non_space:
        return True
    weird = re.findall(r"[^A-Za-z0-9\u0B80-\u0BFF/.,\-()&Rs₹ ]", val)
    return len(weird) > max(3, len(non_space) * 0.35)


def normalize_field_value(field_key: str, raw_value: str | None) -> Any:
    """Normalize an extracted or manually corrected field value by field role."""
    if raw_value is None or not str(raw_value).strip():
        return None
    val = str(raw_value).strip()

    if field_key == "survey_number":
        return normalizer.normalize_survey_number(val)["canonical"]
    if field_key == "subdivision_number":
        return normalizer.normalize_subdivision(val)
    if field_key in {"land_area", "built_up_area"}:
        return normalizer.normalize_area(val)["canonical"]
    if "date" in field_key:
        return normalizer.normalize_date(val)["iso"]
    if field_key in {"sale_amount", "tax_amount"}:
        return normalizer.normalize_amount(val)["canonical"]
    if field_key in {
        "document_number",
        "patta_number",
        "ec_reference_number",
        "approval_number",
        "receipt_number",
        "assessment_number",
    }:
        return normalizer.normalize_doc_number(val)
    if field_key in {"village", "taluk", "district", "location"}:
        return normalizer.normalize_location(val)
    if field_key in {
        "owner_name",
        "seller_name",
        "buyer_name",
        "previous_owner_name",
        "principal_name",
        "attorney_name",
    }:
        return normalizer.normalize_name(val)["canonical"]
    if field_key == "parties_names":
        parts = normalizer.split_party_names(val)
        norms = [normalizer.normalize_name(p)["canonical"] for p in parts]
        norms = [n for n in norms if n]
        return ", ".join(norms) if norms else normalizer.normalize_name(val)["canonical"]
    return re.sub(r"\s+", " ", val).strip()


def _first_match(patterns: list[str], text: str, flags: int = re.IGNORECASE) -> str | None:
    """Return the first non-empty regex capture group match."""
    for pat in patterns:
        m = re.search(pat, text, flags=flags)
        if m:
            grp = m.group(1) if m.lastindex else m.group(0)
            cleaned = _clean_captured_value(grp)
            if cleaned:
                return cleaned
    return None


def _all_matches(patterns: list[str], text: str, flags: int = re.IGNORECASE) -> list[str]:
    """Collect unique non-empty regex matches in order of appearance."""
    found: list[str] = []
    for pat in patterns:
        for m in re.finditer(pat, text, flags=flags):
            grp = m.group(1) if m.lastindex else m.group(0)
            cleaned = _clean_captured_value(grp)
            if cleaned and cleaned not in found:
                found.append(cleaned)
    return found


def _extract_common_location_parts(text: str) -> dict[str, str | None]:
    """Extract village, taluk, and district labels when present in text."""
    village = _first_match(
        [
            r"(?:Revenue\s+)?Village(?:\s+Name)?(?:\s*/[^\s:]+)?\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{1,45}?)(?=\n|,|;|/|\bVillage\b|\bTaluk\b|\bDistrict\b|\bTk\b|\bDist\b|\Z)",
            r"Village[^\n]*\n\s*([A-Za-z][A-Za-z '-]{2,30}?)\s*/[^\n]*\d",
            r"\b([A-Za-z][A-Za-z'-]{2,30}(?:\s+[A-Za-z][A-Za-z'-]{2,20})?)\s+(?:REVENUE\s+)?Village\b",
        ],
        text,
    )
    if village and re.search(r"\b(?:respect|undermentioned|property|certificate|encumbrance)\b", village, re.I):
        village = None
    taluk = _first_match(
        [
            r"Taluk(?:\s+Name)?\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{1,45}?)(?=\n|,|;|/|\bVillage\b|\bTaluk\b|\bDistrict\b|\bTk\b|\bDist\b|\Z)",
            r"\b([A-Za-z][A-Za-z'-]{2,30}(?:\s+[A-Za-z][A-Za-z'-]{2,20})?)\s+Taluk\b",
        ],
        text,
    )
    district = _first_match(
        [
            r"(?:Registration\s+)?District(?:\s+Name)?\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{1,45}?)(?=\n|,|;|\bTamil\s*Nadu\b|\bVillage\b|\bTaluk\b|\bDistrict\b|\Z)",
            r"\b([A-Za-z][A-Za-z'-]{2,30}(?:\s+[A-Za-z][A-Za-z'-]{2,20})?)\s+District\b",
        ],
        text,
    )
    return {"village": village, "taluk": taluk, "district": district}


def _extract_survey_candidates(text: str) -> list[str]:
    """Extract survey number values with common TN labels."""
    matches = _all_matches(
        [
            r"(?<![A-Za-z.])(?:R\.?S\.?|T\.?S\.?|O\.?S\.?|S\.?F\.?|Survey|Sy\.?|S)\.?\s*(?:No\.?|Number|Details)s?(?:\s*/[^\s:]+)?\s*[:\-\s]*\n?\s*[\-\u2022]?\s*([0-9]+(?:\s*[/\-]\s*[0-9A-Za-z]+)*(?:\s*,\s*[0-9]+(?:\s*[/\-]\s*[0-9A-Za-z]+)*)*)",
            r"\bSurvey\s*(?:No\.?|Number)\s*[:\-]?\s*([0-9]+(?:\s*[/\-]\s*[0-9A-Za-z]+)+)",
        ],
        text,
    )
    return matches


def _extract_area_value(text: str) -> str | None:
    """Extract property extent / land area expression."""
    labeled = _first_match(
        [
            r"(?:Land\s+Area|Property\s+Extent|Extent(?:\s+of\s+(?:Land|Property))?|Total\s+Extent(?:\s+of\s+plot)?|Plot\s+Area|Area|Measuring|Built[\s\-]*up\s+Area|Sanctioned\s+Area)\s*(?:\([^)]+\))?\s*[:\-]?\s*([0-9][0-9,.\- ]{0,25}(?:Sq\.?\s*Ft\.?|Sq\.?\s*Feet|Square\s+Feet|Sft|Sq\.?\s*M(?:tr|eter|etre)?s?\.?|Square\s+Met(?:er|re)s?|Acres?|Cents?|Hectares?|Hec[\-\s]*Ares?|Hec|Ha|Ares?|Grounds?)(?:\s+[0-9,.\- ]+(?:Cents?|Ares?|Sq\.?\s*Ft\.?))?)",
        ],
        text,
    )
    if labeled:
        return labeled
    # Check "Total Extent of plot (Sq. m) : 350.00" where unit is in parentheses before the number
    paren_unit = re.search(
        r"Total\s+Extent(?:\s+of\s+plot)?\s*\((Sq\.?\s*m(?:tr)?|Sq\.?\s*ft)\)\s*[:\-]?\s*(\d[\d,.]*)",
        text,
        flags=re.IGNORECASE,
    )
    if paren_unit:
        return f"{paren_unit.group(2)} {paren_unit.group(1)}"
    return _first_match(
        [
            r"(\d[\d,.\-]*\s*(?:Sq\.?\s*Ft\.?|Sq\.?\s*Feet|Square\s+Feet|Sft|Sq\.?\s*M(?:tr|eter)?s?\.?|Acres?|Cents?|Hectares?|Hec|Ares?|Grounds?)(?:\s+\d[\d,.\-]*\s*(?:Cents?|Ares?))?)",
        ],
        text,
    )


def _extract_rule_based_raw(text: str, doc_type: str) -> tuple[dict[str, str | None], dict[str, str | None], dict[str, str]]:
    """Run deterministic regex/pattern extraction tailored to each document type.

    Returns (schema_raw_values, supplemental_values, ambiguity_notes).
    """
    raw: dict[str, str | None] = {}
    notes: dict[str, str] = {}
    loc_parts = _extract_common_location_parts(text)
    survey_candidates = _extract_survey_candidates(text)
    primary_survey = survey_candidates[0] if survey_candidates else None
    area_val = _extract_area_value(text)

    subdiv_val = _first_match(
        [
            r"Sub[\s\-]*Division(?:\s+No\.?|\s+Number)?\s*[:\-]\s*([A-Za-z0-9/\-]+)",
            r"Sub[\s\-]*Div\.?\s*[:\-]\s*([A-Za-z0-9/\-]+)",
        ],
        text,
    )

    if doc_type == config.DOC_TYPE_EC:
        raw["ec_reference_number"] = _first_match(
            [
                r"E\.?C\.?\s*(?:Ref(?:erence)?\.?\s*)?(?:No\.?|Number)(?:\s*/[^\s:]*)?\s*[:\-]\s*([A-Za-z0-9/\-]+)",
                r"Certificate\s+No\.?\s*[:\-]\s*([A-Za-z0-9/\-]+)",
                r"Application\s+(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)",
            ],
            text,
        )
        raw["property_details"] = _first_match(
            [
                r"(?:Property\s+Details|Description\s+of\s+Property|Schedule\s+of\s+Property)\s*[:\-]\s*(.+?)(?=\n(?:Transaction|Document|Executant|Claimant|Survey|S\.?\s*No)|\Z)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        # Bilingual EC fallback: assemble property details from Village + Survey Details + Extents
        ec_sub_surveys = _all_matches(
            [r"Survey\s*No\.?(?:/[^\s:]*)?\s*[:\-]\s*([0-9]+(?:\s*/\s*[0-9A-Za-z]+)+)"],
            text,
        )
        ec_details_surveys = _first_match(
            [
                r"Survey\s+Details(?:\s*/[^\n:]*)?\s*[:\-]?\s*\n?\s*(?:[A-Za-z]+/\S*\s+)?([0-9,\s/\-]+?)(?=\n|I\s+hereby|$)"
            ],
            text,
        )
        all_ec_surveys: list[str] = []
        if ec_details_surveys:
            for tok in re.findall(r"\b\d{2,5}(?:/[0-9A-Za-z]+)?\b", ec_details_surveys):
                if tok not in all_ec_surveys:
                    all_ec_surveys.append(tok)
        for s in ec_sub_surveys + survey_candidates:
            for tok in re.findall(r"\b\d{1,5}(?:/[0-9A-Za-z]+)+\b", s):
                if tok not in all_ec_surveys:
                    all_ec_surveys.append(tok)
            if "/" not in s:
                for tok in re.findall(r"\b\d{2,5}\b", s):
                    if tok not in all_ec_surveys:
                        all_ec_surveys.append(tok)
        raw["survey_number"] = ", ".join(all_ec_surveys) if all_ec_surveys else primary_survey

        if not raw["property_details"]:
            detail_bits = []
            if loc_parts["village"]:
                detail_bits.append(f"Village: {loc_parts['village']}")
            if raw["survey_number"]:
                detail_bits.append(f"Survey: {raw['survey_number']}")
            if area_val:
                detail_bits.append(f"Extent: {area_val}")
            raw["property_details"] = "; ".join(detail_bits) if detail_bits else None

        tx_dates = _all_matches(
            [
                r"(?:Transaction\s+Date|Date\s+of\s+Execution(?:\s*&\s*Regn)?|Regn\.?\s*Date|Date\s+of\s+Registration)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})",
            ],
            text,
        )
        if not tx_dates:
            body_idx = text.lower().find("sr.no")
            if body_idx == -1:
                body_idx = text.lower().find("date of execution")
            if body_idx != -1:
                table_body = text[body_idx:]
                tx_dates = _all_matches(
                    [r"\b(\d{1,2}-[A-Za-z]{3}-\d{4}|\d{1,2}/\d{1,2}/\d{4})\b"],
                    table_body,
                )
        raw["transaction_date"] = ", ".join(tx_dates[:6]) if tx_dates else None

        tx_types = _all_matches(
            [
                r"(?:Transaction\s+Type|Nature\s+of\s+Document|Nature)\s*[:\-]\s*([^\n]{2,80}?)(?=\n|Executant|Claimant|Date|$)",
            ],
            text,
        )
        if not tx_types:
            tx_section = text[text.lower().find("nature"):] if "nature" in text.lower() else ""
            raw_tx_hits = _all_matches(
                [r"(?:/|\b)(Sale|Salo|Settlement|Setlement|Mortgage|Gift|Release|Partition|Lease)\b"],
                tx_section,
            )
            tx_norm_map = {"salo": "Sale", "setlement": "Settlement"}
            for hit in raw_tx_hits:
                clean_hit = tx_norm_map.get(hit.lower(), hit.title())
                if clean_hit not in tx_types:
                    tx_types.append(clean_hit)
        raw["transaction_type"] = ", ".join(tx_types) if tx_types else None

        parties_matches = _all_matches(
            [
                r"(?:Names?\s+of\s+Parties|Parties\s+Involved|Executant(?:\(s\))?|Claimant(?:\(s\))?)\s*[:\-]\s*([^\n]{3,120})",
            ],
            text,
        )
        if not parties_matches:
            app_party = _first_match(
                [
                    r"(?:Thiru/Tmt(?:/?Selvi)?|Applicant)\s*[.:]?\s*([A-Za-z][A-Za-z .]{2,50}?)(?=,|\s+[SDWC]/[o0]|\s+having)",
                ],
                text,
            )
            if app_party:
                parties_matches.append(app_party)
            for m in re.finditer(
                r"\b1\.\s*((?:(?:Smt|Sri)\.?\s*)?[A-Z](?:\.\s*[A-Za-z]{3,30}|[A-Za-z]{3,30}(?:\s+[A-Z]\.?)?))",
                text,
            ):
                cand = _clean_captured_value(m.group(1))
                if cand and cand not in parties_matches:
                    parties_matches.append(cand)
        raw["parties_names"] = "; ".join(parties_matches) if parties_matches else None

    elif doc_type == config.DOC_TYPE_PATTA:
        raw["patta_number"] = _first_match(
            [
                r"Patta\s*(?:No\.?|Number)\s*[:\-]?\s*([A-Za-z0-9/\-]+)",
            ],
            text,
        )
        # Parse multi-row Patta survey & subdivision table lines e.g. "124/2A 0 - 17.5" or "124 2A 0-35.0"
        patta_surveys: list[str] = []
        patta_subs: list[str] = []
        patta_total_hec: str | None = None
        patta_row_hec: list[str] = []
        for line in text.splitlines():
            m_row = re.match(
                r"^\s*(\d{1,4})\s*[/\s]\s*([0-9A-Za-z]{1,4})\s+(?:(\d+\s*[- ]\s*\d+\.\d+|\d+\.\d+)\s+)?",
                line.strip(),
            )
            if m_row and int(m_row.group(1)) < 9999:
                sv_base, sub_tok = m_row.group(1), m_row.group(2).upper()
                if sub_tok not in {"OF", "PAGE", "TO", "NO"}:
                    comp = f"{sv_base}/{sub_tok}"
                    if comp not in patta_surveys:
                        patta_surveys.append(comp)
                    if sub_tok not in patta_subs:
                        patta_subs.append(sub_tok)
                if m_row.group(3) and "-" in m_row.group(3):
                    patta_row_hec.append(f"{re.sub(r'\s+', '', m_row.group(3))} Hec-Ares")
            m_tot = re.match(r"^\s*(\d+\s*-\s*\d{2}\.\d+)\s+\d+\.\d+\s*$", line.strip())
            if m_tot:
                patta_total_hec = f"{re.sub(r'\s+', '', m_tot.group(1))} Hec-Ares"

        raw["survey_number"] = (
            ", ".join(patta_surveys) if patta_surveys else primary_survey
        )
        raw["subdivision_number"] = (
            ", ".join(patta_subs) if patta_subs else subdiv_val
        )
        raw["owner_name"] = _first_match(
            [
                r"(?:Owner(?:'s)?\s+Name|Patta\s+Holder(?:\s+Name)?|Name\s+of\s+(?:the\s+)?(?:Owner|Pattadar|Holder))\s*[:\-]\s*([^\n]{2,100})",
                r"Owners?\s+Name\s*\n+\s*(?:\d+\.\s*)?([^\n]{2,100})",
            ],
            text,
        )
        if raw["owner_name"]:
            # Keep clean person name before relation metadata if comma-separated
            raw["owner_name"] = re.split(r"\s*,\s*(?:S/o|D/o|W/o)\b", raw["owner_name"], maxsplit=1, flags=re.I)[0].strip()
        raw["land_area"] = area_val or patta_total_hec or (patta_row_hec[0] if patta_row_hec else None)
        raw["village"] = loc_parts["village"]
        raw["taluk"] = loc_parts["taluk"]
        raw["district"] = loc_parts["district"]

    elif doc_type == config.DOC_TYPE_SALE_DEED:
        raw["document_number"] = _first_match(
            [
                r"(?:Document|Doc\.?)\s*(?:No\.?|Number)\s*[:\-]?\s*([0-9]+\s+of\s+[0-9]{4}|[A-Za-z0-9/\-]+)",
            ],
            text,
        )
        raw["registration_date"] = _first_match(
            [
                r"(?:Registration\s+Date|Date\s+of\s+Registration|Registered\s+on|Executed\s+on)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})",
                r"executed\s*on\s*this\s*(\d{1,2}(?:st|nd|rd|th)?\s+day\s+of\s+[A-Za-z]+\s+(?:month\s*of\s+)?\d{4}(?:\s*year)?)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        raw["seller_name"] = _first_match(
            [
                r"(?:Seller(?:\s+Name)?|Vendor(?:\s+Name)?|Name\s+of\s+(?:the\s+)?(?:Seller|Vendor))\s*[:\-]\s*([^\n]{2,100})",
                r"\bBY\s*\n+\s*([^\n(]+?)(?=\s*(?:W/o|S/o|D/o|Age|,|\n))",
            ],
            text,
        )
        raw["buyer_name"] = _first_match(
            [
                r"(?:Buyer(?:\s+Name)?|Purchaser(?:\s+Name)?|Vendee(?:\s+Name)?|Name\s+of\s+(?:the\s+)?(?:Buyer|Purchaser|Vendee))\s*[:\-]\s*([^\n]{2,100})",
                r"\bIN\s+FAVOUR\s+OF\s*\n+\s*([^\n(]+?)(?=\s*(?:S/o|W/o|D/o|Age|,|\n))",
            ],
            text,
        )
        raw["property_description"] = _first_match(
            [
                r"(?:Property\s+(?:Address\s*/?\s*Description|Description|Address)|Schedule\s+of\s+Property)\s*[:\-]\s*(.+?)(?=\n(?:Sale\s+Amount|Sale\s+Consideration|Witness|Signed|Alamelu|SELLER|Sub-Registrar)|\Z)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        raw["survey_number"] = primary_survey
        raw["sale_amount"] = _first_match(
            [
                r"(?:Sale\s+Amount|Sale\s+Consideration|Consideration\s+Amount|Total\s+Consideration)(?:\s*[:\-]|\s+of)?\s*((?:Rs\.?|INR|₹)\s*[0-9,]+(?:\.\d+)?(?:/-)?(?:\s*(?:Lakhs?|Crores?))?|[0-9,]+(?:\.\d+)?\s*(?:Lakhs?|Crores?))",
            ],
            text,
        )

    elif doc_type == config.DOC_TYPE_PARENT:
        raw["document_number"] = _first_match(
            [
                r"(?:Parent\s+)?(?:Document|Doc\.?)\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)",
            ],
            text,
        )
        raw["registration_date"] = _first_match(
            [
                r"(?:Registration\s+Date|Date\s+of\s+Registration|Registered\s+on|Executed\s+on)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})",
            ],
            text,
        )
        raw["previous_owner_name"] = _first_match(
            [
                r"(?:Previous\s+Owner(?:\s+Name)?|Owner\s+Name|Current\s+Holder|Purchaser\s*/?\s*Donee|Buyer(?:\s+Name)?|Vendee(?:\s+Name)?|Seller(?:\s+Name)?|Vendor(?:\s+Name)?)\s*[:\-]\s*([^\n]{2,100})",
            ],
            text,
        )
        raw["property_description"] = _first_match(
            [
                r"(?:Property\s+Description|Property\s+Address|Schedule\s+of\s+Property)\s*[:\-]\s*(.+?)(?=\n(?:Survey\s+Number|S\.?\s*No|Witness|Signed)|\Z)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        raw["survey_number"] = primary_survey

    elif doc_type == config.DOC_TYPE_DTCP:
        raw["approval_number"] = _first_match(
            [
                r"(?:Approval|Permit|Clearance|LP|PP)\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)",
                r"Registration\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)",
            ],
            text,
        )
        raw["approving_authority"] = _first_match(
            [
                r"(?:Approving\s+Authority|Competent\s+Authority|Issued\s+By|Authority)\s*[:\-]\s*([^\n]{2,100})",
                r"\b(Directorate\s+of\s+Town\s+and\s+Country\s+Planning(?:\s*\(DTCP\))?|Chennai\s+Metropolitan\s+Development\s+Authority(?:\s*\(CMDA\))?|DTCP|CMDA)\b",
            ],
            text,
        )
        raw["approval_date"] = _first_match(
            [
                r"(?:Approval\s+Date|Date\s+of\s+Approval|Dated|Issue\s+Date|Date)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})",
            ],
            text,
        )
        raw["layout_project_name"] = _first_match(
            [
                r"(?:Layout\s*/?\s*Project\s+Name|Layout\s+Name|Project\s+Name|Name\s+of\s+(?:the\s+)?Layout)\s*[:\-]\s*([^\n]{2,100})",
            ],
            text,
        )
        # Parse DTCP tabular plot details row across both column orders
        dtcp_table_row = re.search(
            r"\bREVENUE[\-\s]*(?:New|Old|Ne\s*W)\s+(\d{1,4})\s+([0-9A-Za-z]{1,4})\s+(?:(?:Dry|Wet|Punja|Nanja)\s+Land\s+)?(\d[\d,.]*)",
            text,
            flags=re.IGNORECASE,
        )
        dtcp_reordered_row = re.search(
            r"\b\d{1,4}\s+([0-9A-Za-z]{1,4})\s+REVENUE[\-\s]*(?:New|Old|Ne\s*W)\s+(\d{1,4})\s+(?:(?:Dry|Wet|Punja|Nanja)\s+Land\s+)?(\d[\d,.]*)",
            text,
            flags=re.IGNORECASE,
        )
        if dtcp_table_row:
            raw["survey_number"] = f"{dtcp_table_row.group(1)}/{dtcp_table_row.group(2).upper()}"
            subdiv_val = subdiv_val or dtcp_table_row.group(2).upper()
            area_val = area_val or f"{dtcp_table_row.group(3)} Sq.Ft"
        elif dtcp_reordered_row:
            raw["survey_number"] = (
                f"{dtcp_reordered_row.group(2)}/{dtcp_reordered_row.group(1).upper()}"
            )
            subdiv_val = subdiv_val or dtcp_reordered_row.group(1).upper()
            area_val = area_val or f"{dtcp_reordered_row.group(3)} Sq.Ft"
        else:
            raw["survey_number"] = primary_survey

        raw["location"] = _first_match(
            [
                r"(?:Location|Site\s+Location|Address|Situate\s+at)\s*[:\-]\s*([^\n]{2,140})",
                r"Site\s+Address\s*[:\-]?\s*(.+?)(?=\n(?:Application|Competent|Plot\s+Details)|\Z)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if raw["location"]:
            raw["location"] = re.sub(r"\s*\n\s*", ", ", raw["location"]).strip(" ,:")

    elif doc_type == config.DOC_TYPE_GPA:
        raw["document_number"] = _first_match(
            [
                r"Document\s+No\.?\s*([0-9]+\s+of\s+[0-9]{4}|[A-Za-z0-9/\-]+)",
                r"\b(\d{2,6}/\d{4})\b",
            ],
            text,
        )
        raw["registration_date"] = _first_match(
            [
                r"ON\s+THIS\s+(\d{1,2}(?:st|nd|rd|th)?\s+DAY\s+OF\s+[A-Za-z]+\s+\d{4})",
                r"(?:Registration\s+Date|Date\s+of\s+Registration|Executed\s+on)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})",
                r"\b(\d{1,2}\.\d{1,2}\.\d{4})\b",
            ],
            text,
        )
        raw["principal_name"] = _first_match(
            [
                r"\bBY\s*\n+\s*([^\n,(]+?)(?=\s*[,(]|\s+Wife|\s+Son|\s+W/o|\s+S/o|\n)",
            ],
            text,
        )
        raw["attorney_name"] = _first_match(
            [
                r"TO\s+AND\s+IN\s+FAVOUR\s+OF\s*\n+\s*([^\n,(]+?)(?=\s*[,(]|\s+Son|\s+Wife|\s+S/o|\s+W/o|\n)",
            ],
            text,
        )
        raw["property_description"] = _first_match(
            [
                r"SCHEDULE\s+OF\s+PROPERTY\s*[:\-]\s*(.+?)(?=\n(?:[A-Z]\.\s*[A-Za-z]+|ATTORNEY|PRINCIPAL|Registered|\Z))",
                r"residing\s+at\s+([^\n]+(?:\n[^\n]*?(?:District|Tamil\s*Nadu)[^\n]*?)?)(?=,?\s*hereinafter|\n)",
            ],
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )
        raw["survey_number"] = primary_survey

    elif doc_type == config.DOC_TYPE_TAX:
        raw["receipt_number"] = _first_match(
            [r"Receipt\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)"], text
        )
        raw["assessment_number"] = _first_match(
            [r"Assessment\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)"], text
        )
        raw["owner_name"] = _first_match(
            [r"(?:Owner(?:'s)?\s+Name|Assessee\s+Name|Name)\s*[:\-]\s*([^\n]{2,100})"], text
        )
        raw["property_address"] = _first_match(
            [r"(?:Property\s+Address|Address|Location)\s*[:\-]\s*([^\n]{2,140})"], text
        )
        raw["tax_period"] = _first_match(
            [r"(?:Assessment\s+(?:Year|Period)|Half[\s\-]*Year|Tax\s+Period|Financial\s+Year)\s*[:\-]\s*([^\n]{2,60})"],
            text,
        )
        raw["tax_amount"] = _first_match(
            [r"(?:Tax\s+Amount(?:\s+Paid)?|Amount\s+Paid|Total\s+Tax)\s*[:\-]?\s*((?:Rs\.?|INR|₹)\s*[0-9,]+(?:\.\d+)?(?:/-)?)"],
            text,
        )
        raw["payment_date"] = _first_match(
            [r"(?:Payment\s+Date|Date\s+of\s+Payment|Paid\s+on|Receipt\s+Date)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})"],
            text,
        )

    elif doc_type == config.DOC_TYPE_BUILDING:
        raw["approval_number"] = _first_match(
            [r"(?:Building\s+)?(?:Approval|Permit|Sanction)\s*(?:No\.?|Number)\s*[:\-]\s*([A-Za-z0-9/\-]+)"],
            text,
        )
        raw["approving_authority"] = _first_match(
            [r"(?:Approving\s+Authority|Authority|Issued\s+By)\s*[:\-]\s*([^\n]{2,100})"],
            text,
        )
        raw["approval_date"] = _first_match(
            [r"(?:Approval\s+Date|Permit\s+Date|Date\s+of\s+Approval|Dated)\s*[:\-]\s*(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4}|\d{4}-\d{2}-\d{2})"],
            text,
        )
        raw["owner_name"] = _first_match(
            [r"(?:Applicant\s*/?\s*Owner\s+Name|Owner\s+Name|Applicant\s+Name)\s*[:\-]\s*([^\n]{2,100})"],
            text,
        )
        raw["survey_number"] = primary_survey
        raw["location"] = _first_match(
            [r"(?:Site\s+Address(?:\s*/?\s*Location)?|Location|Address)\s*[:\-]\s*([^\n]{2,140})"],
            text,
        )
        raw["built_up_area"] = area_val

    # Check survey ambiguity if multiple distinct survey blocks appeared unexpectedly
    if len(survey_candidates) > 1 and doc_type != config.DOC_TYPE_EC:
        distinct = {
            normalizer.normalize_survey_number(s)["canonical"] for s in survey_candidates
        }
        distinct.discard(None)
        if len(distinct) > 1:
            notes["survey_number"] = (
                f"Multiple distinct survey references found in document: {', '.join(sorted(distinct))}"
            )

    # Supplemental cross-comparison attributes extracted from text/description
    supplemental = {
        "village": loc_parts["village"],
        "taluk": loc_parts["taluk"],
        "district": loc_parts["district"],
        "subdivision_number": subdiv_val,
        "land_area": area_val,
    }
    return raw, supplemental, notes


def _value_is_grounded(value: str, full_text: str) -> bool:
    """Verify an AI-extracted value actually appears (or its key tokens appear) in source text."""
    if not value:
        return False
    norm_val = re.sub(r"\s+", " ", value).strip().lower()
    norm_text = re.sub(r"\s+", " ", full_text).lower()
    if norm_val in norm_text:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9\u0b80-\u0bff]+", norm_val) if len(t) >= 2]
    if not tokens:
        return False
    hits = sum(1 for t in tokens if t in norm_text)
    return hits / len(tokens) >= 0.7


def extract_structured_information(
    text_result: dict[str, Any],
    classification: dict[str, Any],
    use_ai: bool = False,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """Extract schema fields for a classified document, preserving traceability & statuses."""
    filename = classification.get("filename") or text_result.get("filename", "")
    doc_type = classification.get("document_type", config.DOC_TYPE_UNKNOWN)
    pages = text_result.get("pages", [])
    full_text = text_result.get("full_text", "")
    extraction_status = text_result.get("status", "Error")

    schema = get_schema_for_document_type(doc_type)
    if doc_type == config.DOC_TYPE_UNKNOWN or not schema:
        return {
            "filename": filename,
            "document_type": doc_type,
            "classification_confidence": classification.get("confidence", 0.0),
            "classification_status": classification.get("status", "Unsupported"),
            "extraction_status": "Skipped (Unsupported / Unreadable)"
            if extraction_status in {"Error", "Unreadable"}
            else "Unsupported Document Type",
            "fields": {},
            "derived_attributes": {},
            "ai_notes": None,
        }

    # If the OCR/PDF text itself is unreadable or failed, mark all schema fields Unreadable
    if extraction_status in {"Error", "Unreadable"} or not full_text.strip():
        fields_dict = {
            f["key"]: make_field_entry(
                field_key=f["key"],
                field_name=f["label"],
                value=None,
                normalized_value=None,
                source_document=filename,
                page=1 if pages else None,
                extraction_method=text_result.get("extraction_path", "Failed"),
                confidence=0.0,
                status=config.STATUS_UNREADABLE,
                notes=text_result.get("error") or "Document text is unreadable.",
            )
            for f in schema
        }
        return {
            "filename": filename,
            "document_type": doc_type,
            "classification_confidence": classification.get("confidence", 0.0),
            "classification_status": classification.get("status", "Unreadable"),
            "extraction_status": "Unreadable",
            "fields": fields_dict,
            "derived_attributes": {},
            "ai_notes": None,
        }

    raw_values, supplemental, ambiguity_notes = _extract_rule_based_raw(full_text, doc_type)
    ai_fields: dict[str, Any] = {}
    ai_supplemental: dict[str, Any] = {}
    ai_notes: str | None = None

    if use_ai and is_gemini_configured(api_key_override):
        ai_resp = extract_fields_with_gemini(
            full_text,
            document_type=doc_type,
            schema_fields=schema,
            filename=filename,
            api_key_override=api_key_override,
        )
        if ai_resp.get("ok") and isinstance(ai_resp.get("data"), dict):
            ai_fields = ai_resp["data"].get("fields") or {}
            ai_supplemental = ai_resp["data"].get("supplemental") or {}
        elif ai_resp.get("error"):
            ai_notes = ai_resp["error"]

    base_method = (
        f"{text_result.get('extraction_path', 'Text')} + Rule-Based"
    )
    fields_out: dict[str, dict[str, Any]] = {}

    for field_def in schema:
        key = field_def["key"]
        label = field_def["label"]
        rule_val = raw_values.get(key)
        ai_entry = ai_fields.get(key) if isinstance(ai_fields.get(key), dict) else None

        chosen_val = rule_val
        method = base_method
        status = config.STATUS_NOT_FOUND
        confidence: float | None = None
        page_num: int | None = None
        note = ambiguity_notes.get(key)

        if rule_val:
            page_num = _find_page_for_snippet(pages, rule_val)
            page_info = next((p for p in pages if p["page"] == page_num), None)
            ocr_conf = page_info.get("ocr_confidence") if page_info else None

            if _is_garbled_value(rule_val):
                status = config.STATUS_UNREADABLE
                chosen_val = None
                confidence = 0.2
                note = "Extracted snippet appears garbled or illegible."
            elif note or (ocr_conf is not None and ocr_conf < 0.45):
                status = config.STATUS_UNCERTAIN
                confidence = round(ocr_conf if ocr_conf is not None else 0.55, 2)
            else:
                status = config.STATUS_EXTRACTED
                confidence = round(ocr_conf if ocr_conf is not None else 0.90, 2)

        elif ai_entry and ai_entry.get("value"):
            ai_val = _clean_captured_value(str(ai_entry["value"]))
            ai_status = ai_entry.get("status", config.STATUS_EXTRACTED)
            if ai_status not in config.VALID_EXTRACTION_STATUSES:
                ai_status = config.STATUS_UNCERTAIN
            if ai_val and _value_is_grounded(ai_val, full_text):
                chosen_val = ai_val
                status = ai_status
                method = f"{base_method} + Gemini AI"
                page_num = ai_entry.get("page") or _find_page_for_snippet(pages, ai_val)
                try:
                    confidence = round(float(ai_entry.get("confidence", 0.80)), 2)
                except (TypeError, ValueError):
                    confidence = 0.80
            else:
                # Never allow ungrounded Gemini hallucinations
                status = config.STATUS_NOT_FOUND
                chosen_val = None

        elif ai_entry and ai_entry.get("status") == config.STATUS_UNREADABLE:
            status = config.STATUS_UNREADABLE
            confidence = 0.0
            note = "Marked unreadable by AI extraction."

        # Special date validity check: if date string was extracted but isn't valid calendar date
        if chosen_val and "date" in key and key != "transaction_date":
            d_norm = normalizer.normalize_date(chosen_val)
            if not d_norm["is_valid"]:
                status = config.STATUS_UNCERTAIN
                note = d_norm["unusual_reason"]

        norm_val = normalize_field_value(key, chosen_val) if chosen_val else None
        fields_out[key] = make_field_entry(
            field_key=key,
            field_name=label,
            value=chosen_val,
            normalized_value=norm_val,
            source_document=filename,
            page=page_num,
            extraction_method=method,
            confidence=confidence,
            status=status,
            notes=note,
        )

    # Merge supplemental attributes (never invent; only store if actually found)
    derived_out: dict[str, Any] = {}
    for sup_key in ["village", "taluk", "district", "subdivision_number", "land_area"]:
        sup_val = supplemental.get(sup_key)
        if not sup_val and isinstance(ai_supplemental.get(sup_key), str):
            cand = _clean_captured_value(ai_supplemental[sup_key])
            if cand and _value_is_grounded(cand, full_text):
                sup_val = cand
        if sup_val:
            derived_out[sup_key] = {
                "value": sup_val,
                "normalized_value": normalize_field_value(sup_key, sup_val),
                "page": _find_page_for_snippet(pages, sup_val),
            }

    extracted_count = sum(
        1 for f in fields_out.values() if f["status"] == config.STATUS_EXTRACTED
    )
    if extracted_count == len(fields_out):
        doc_ext_status = "Complete"
    elif extracted_count > 0:
        doc_ext_status = "Partial"
    else:
        doc_ext_status = "Minimal / Missing Fields"

    return {
        "filename": filename,
        "document_type": doc_type,
        "classification_confidence": classification.get("confidence", 0.0),
        "classification_status": classification.get("status", "Classified"),
        "extraction_status": doc_ext_status,
        "fields": fields_out,
        "derived_attributes": derived_out,
        "ai_notes": ai_notes,
    }
