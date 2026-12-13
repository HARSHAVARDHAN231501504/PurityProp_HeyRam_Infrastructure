"""End-to-end reusable property document analysis pipeline for UI, tests, and chatbot integration."""

from __future__ import annotations

import datetime as dt
from typing import Any, Callable, Iterable

import config
from modules.classifier import classify_document
from modules.comparison import run_cross_document_comparison
from modules.discrepancy import detect_discrepancies
from modules.expected_documents import assess_expected_documents
from modules.extraction import extract_structured_information
from modules.manual_correction import compute_dashboard_metrics
from modules.official_checks import build_official_verification_log
from modules.pdf_extractor import extract_document_text
from modules.upload import prepare_upload_batch


def analyze_property_documents(
    files: Iterable[tuple[str, bytes]],
    *,
    property_type: str = config.PROP_UNKNOWN,
    use_ai: bool = False,
    api_key_override: str | None = None,
    progress_callback: Callable[[int, int, str], None] | None = None,
) -> dict[str, Any]:
    """Execute the full PurityProp pipeline on a batch of (filename, bytes) documents.

    Designed to be stateless and JSON-friendly so it can be called from Streamlit,
    pytest, or an external chatbot backend.
    """
    upload_records = prepare_upload_batch(files)
    total = max(1, len(upload_records))

    text_results: list[dict[str, Any]] = []
    classified_docs: list[dict[str, Any]] = []
    extracted_docs: list[dict[str, Any]] = []

    for idx, rec in enumerate(upload_records, start=1):
        fname = rec["filename"]
        if progress_callback:
            progress_callback(idx, total, f"Extracting text & OCR: {fname}")

        t_res = extract_document_text(rec)
        text_results.append(t_res)

        if progress_callback:
            progress_callback(idx, total, f"Classifying document: {fname}")

        c_res = classify_document(
            t_res.get("full_text", ""),
            filename=fname,
            extraction_status=t_res.get("status", "Error"),
            use_ai=use_ai,
            api_key_override=api_key_override,
        )
        classified_docs.append(c_res)

        if progress_callback:
            progress_callback(idx, total, f"Extracting structured fields: {fname}")

        e_res = extract_structured_information(
            t_res,
            c_res,
            use_ai=use_ai,
            api_key_override=api_key_override,
        )
        extracted_docs.append(e_res)

    raw_texts = {t["filename"]: t.get("full_text", "") for t in text_results}
    comparison_results = run_cross_document_comparison(
        extracted_docs, raw_texts_by_filename=raw_texts
    )
    expected_assessment = assess_expected_documents(property_type, classified_docs)
    discrepancies = detect_discrepancies(
        upload_records=upload_records,
        text_results=text_results,
        classified_docs=classified_docs,
        extracted_docs=extracted_docs,
        comparison_results=comparison_results,
        expected_assessment=expected_assessment,
    )
    official_checks = build_official_verification_log(extracted_docs)

    state: dict[str, Any] = {
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "last_updated": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "property_type": property_type,
        "upload_records": [
            {k: v for k, v in r.items() if k != "file_bytes"} for r in upload_records
        ],
        "text_results": text_results,
        "classified_docs": classified_docs,
        "extracted_docs": extracted_docs,
        "comparison_results": comparison_results,
        "expected_assessment": expected_assessment,
        "discrepancies": discrepancies,
        "official_checks": official_checks,
        "disclaimer": config.MANDATORY_DISCLAIMER,
    }
    state["metrics"] = compute_dashboard_metrics(state)
    return state
