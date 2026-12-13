"""Official Tamil Nadu source verification guide and check log (non-bypass, transparent)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import config
from modules.schemas import get_effective_field_value


OFFICIAL_PORTALS: list[dict[str, str]] = [
    {
        "source_name": "TNREGINET (Tamil Nadu Registration Department)",
        "url": "https://tnreginet.gov.in/portal/",
        "purpose": "Verify Encumbrance Certificate (EC), Document Number, SRO, and Registration Date.",
        "limitations": (
            "Protected by interactive CAPTCHA and session login; automated scraping is not "
            "performed by PurityProp."
        ),
    },
    {
        "source_name": "Tamil Nilam / TN e-Services of Land Records",
        "url": "https://eservices.tn.gov.in/eservicesnew/home.html",
        "purpose": "Verify Patta / Chitta, A-Register extract, Survey & Subdivision details.",
        "limitations": (
            "Requires district/taluk/village selection and CAPTCHA verification on the official portal."
        ),
    },
    {
        "source_name": "DTCP (Directorate of Town and Country Planning)",
        "url": "https://www.tn.gov.in/tcp/",
        "purpose": "Verify DTCP layout approval numbers and approved layout lists.",
        "limitations": "Manual lookup required against published district/regional approval registers.",
    },
    {
        "source_name": "CMDA (Chennai Metropolitan Development Authority)",
        "url": "https://www.cmdachennai.gov.in/",
        "purpose": "Verify CMDA layout / planning permission numbers within Chennai Metropolitan Area.",
        "limitations": "Manual verification required on the official CMDA portal.",
    },
]


def build_official_verification_log(extracted_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build honest, structured check-guidance records referencing extracted property identifiers."""
    now_str = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    records: list[dict[str, Any]] = []

    ec_docs = [d for d in extracted_docs if d.get("document_type") == config.DOC_TYPE_EC]
    patta_docs = [d for d in extracted_docs if d.get("document_type") == config.DOC_TYPE_PATTA]
    dtcp_docs = [d for d in extracted_docs if d.get("document_type") == config.DOC_TYPE_DTCP]

    ec_detail = "EC Reference & Survey Number"
    if ec_docs:
        f = ec_docs[0].get("fields", {})
        ec_ref = get_effective_field_value(f.get("ec_reference_number", {})) or "Not Found"
        sv = get_effective_field_value(f.get("survey_number", {})) or "Not Found"
        ec_detail = f"EC Ref: {ec_ref} | Survey: {sv}"

    records.append(
        {
            "source_name": "TNREGINET (tnreginet.gov.in)",
            "date_of_checking": now_str,
            "detail_checked": ec_detail,
            "result": "Not Automated – Manual Check Required",
            "limitations": "Portal requires interactive CAPTCHA/login; PurityProp does not bypass access controls.",
        }
    )

    patta_detail = "Patta Number, District, Taluk, Village, Survey & Subdivision"
    if patta_docs:
        f = patta_docs[0].get("fields", {})
        pno = get_effective_field_value(f.get("patta_number", {})) or "Not Found"
        sv = get_effective_field_value(f.get("survey_number", {})) or "Not Found"
        dist = get_effective_field_value(f.get("district", {})) or "Not Found"
        patta_detail = f"Patta No: {pno} | Survey: {sv} | District: {dist}"

    records.append(
        {
            "source_name": "Tamil Nilam / TN e-Services (eservices.tn.gov.in)",
            "date_of_checking": now_str,
            "detail_checked": patta_detail,
            "result": "Not Automated – Manual Check Required",
            "limitations": "Portal requires CAPTCHA verification; automated lookup not performed.",
        }
    )

    dtcp_detail = "DTCP / CMDA Approval Number & Authority"
    if dtcp_docs:
        f = dtcp_docs[0].get("fields", {})
        ano = get_effective_field_value(f.get("approval_number", {})) or "Not Found"
        auth = get_effective_field_value(f.get("approving_authority", {})) or "Not Found"
        dtcp_detail = f"Approval No: {ano} | Authority: {auth}"

    records.append(
        {
            "source_name": "DTCP / CMDA Public Approval Portals",
            "date_of_checking": now_str,
            "detail_checked": dtcp_detail,
            "result": "Not Automated – Manual Check Required",
            "limitations": "Verify approval number directly against official DTCP/CMDA layout lists.",
        }
    )

    return records
