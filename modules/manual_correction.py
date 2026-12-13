"""Manual correction and comparison re-execution module for PurityProp."""

from __future__ import annotations

import datetime as dt
from copy import deepcopy
from typing import Any

import config
from modules.comparison import run_cross_document_comparison
from modules.discrepancy import detect_discrepancies
from modules.expected_documents import assess_expected_documents
from modules.extraction import extract_structured_information, normalize_field_value


def apply_field_corrections(
    extracted_doc: dict[str, Any],
    corrections: dict[str, str | None],
    status_overrides: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Update extracted fields with manual corrections while preserving original OCR/AI values."""
    updated = deepcopy(extracted_doc)
    fields = updated.get("fields", {})
    status_map = status_overrides or {}
    timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    for field_key, new_val in corrections.items():
        if field_key not in fields:
            continue
        entry = fields[field_key]
        orig_val = entry.get("original_value")
        cleaned_new = new_val.strip() if isinstance(new_val, str) else new_val
        if cleaned_new == "":
            cleaned_new = None

        requested_status = status_map.get(field_key)
        changed = cleaned_new != entry.get("value") and (
            not entry.get("is_manually_corrected") or cleaned_new != entry.get("corrected_value")
        )
        status_changed = requested_status and requested_status != entry.get("status")

        if changed or (entry.get("is_manually_corrected") and cleaned_new != orig_val):
            entry["corrected_value"] = cleaned_new
            entry["value"] = cleaned_new
            entry["is_manually_corrected"] = True
            entry["correction_timestamp"] = timestamp
            entry["normalized_value"] = normalize_field_value(field_key, cleaned_new)
            if requested_status in config.VALID_EXTRACTION_STATUSES:
                entry["status"] = requested_status
            else:
                entry["status"] = (
                    config.STATUS_EXTRACTED if cleaned_new is not None else config.STATUS_NOT_FOUND
                )
        elif status_changed and requested_status in config.VALID_EXTRACTION_STATUSES:
            entry["status"] = requested_status
            entry["is_manually_corrected"] = True
            entry["correction_timestamp"] = timestamp

    extracted_count = sum(
        1 for f in fields.values() if f.get("status") == config.STATUS_EXTRACTED
    )
    if fields:
        if extracted_count == len(fields):
            updated["extraction_status"] = "Complete"
        elif extracted_count > 0:
            updated["extraction_status"] = "Partial"
        else:
            updated["extraction_status"] = "Minimal / Missing Fields"

    return updated


def override_document_classification(
    analysis_state: dict[str, Any],
    filename: str,
    new_doc_type: str,
    use_ai: bool = False,
) -> dict[str, Any]:
    """Manually change a document's classified type, re-extract fields, and refresh comparisons."""
    if new_doc_type not in config.ALL_CLASSIFICATION_LABELS:
        raise ValueError(f"Unsupported classification label: {new_doc_type}")

    state = deepcopy(analysis_state)
    for cls in state["classified_docs"]:
        if cls["filename"] == filename:
            cls["document_type"] = new_doc_type
            cls["manual_override"] = True
            cls["status"] = (
                "Unsupported" if new_doc_type == config.DOC_TYPE_UNKNOWN else "Classified"
            )
            cls["confidence"] = 1.0 if new_doc_type != config.DOC_TYPE_UNKNOWN else 0.0
            cls["reason"] = f"Manually assigned as '{new_doc_type}' by reviewer."
            break

    text_res = next(
        (t for t in state["text_results"] if t["filename"] == filename),
        {"filename": filename, "full_text": "", "pages": [], "status": "Error"},
    )
    cls_res = next(c for c in state["classified_docs"] if c["filename"] == filename)
    new_ext = extract_structured_information(text_res, cls_res, use_ai=use_ai)

    for idx, doc in enumerate(state["extracted_docs"]):
        if doc["filename"] == filename:
            state["extracted_docs"][idx] = new_ext
            break

    return rerun_comparisons_and_assessments(state)


def compute_dashboard_metrics(state: dict[str, Any]) -> dict[str, int]:
    """Compute real-time dashboard KPIs strictly from current session results."""
    upload_records = state.get("upload_records", [])
    classified_docs = state.get("classified_docs", [])
    extracted_docs = state.get("extracted_docs", [])
    discrepancies = state.get("discrepancies", [])
    expected = state.get("expected_assessment", {})

    total_uploaded = len(upload_records)
    classified_count = sum(
        1
        for c in classified_docs
        if c.get("document_type") not in {config.DOC_TYPE_UNKNOWN, None}
    )
    successfully_extracted = sum(
        1
        for d in extracted_docs
        if d.get("document_type") not in {config.DOC_TYPE_UNKNOWN, None}
        and d.get("extraction_status") in {"Complete", "Partial"}
    )
    possible_discrepancies = len(discrepancies)
    missing_documents = int(expected.get("missing_expected_count", 0))

    docs_needing_review_set: set[str] = set()
    for c in classified_docs:
        if c.get("status") in {"Uncertain", "Unsupported", "Unreadable"} and not c.get("manual_override"):
            docs_needing_review_set.add(c["filename"])
    for d in extracted_docs:
        for f in d.get("fields", {}).values():
            if f.get("status") in {config.STATUS_UNREADABLE, config.STATUS_UNCERTAIN, config.STATUS_NOT_FOUND}:
                docs_needing_review_set.add(d["filename"])
                break
    valid_filenames = {u["filename"] for u in upload_records}
    for disc in discrepancies:
        for doc_name in disc.get("involved_documents", []):
            if doc_name in {"Property Packet", "Session Configuration"}:
                continue
            base_name = doc_name.split(" (")[0]
            if base_name in valid_filenames:
                docs_needing_review_set.add(base_name)
            elif doc_name in valid_filenames:
                docs_needing_review_set.add(doc_name)

    return {
        "total_uploaded_documents": total_uploaded,
        "classified_documents": classified_count,
        "successfully_extracted_documents": successfully_extracted,
        "possible_discrepancies": possible_discrepancies,
        "missing_documents": missing_documents,
        "documents_requiring_review": len(docs_needing_review_set),
    }


def rerun_comparisons_and_assessments(
    analysis_state: dict[str, Any],
    property_type: str | None = None,
) -> dict[str, Any]:
    """Recalculate comparisons, expected documents, discrepancies, and KPIs after edits."""
    state = deepcopy(analysis_state)
    prop_type = property_type or state.get("property_type", config.PROP_UNKNOWN)
    state["property_type"] = prop_type

    raw_texts = {
        t["filename"]: t.get("full_text", "") for t in state.get("text_results", [])
    }
    state["comparison_results"] = run_cross_document_comparison(
        state["extracted_docs"], raw_texts_by_filename=raw_texts
    )
    state["expected_assessment"] = assess_expected_documents(
        prop_type, state["classified_docs"]
    )
    state["discrepancies"] = detect_discrepancies(
        upload_records=state["upload_records"],
        text_results=state["text_results"],
        classified_docs=state["classified_docs"],
        extracted_docs=state["extracted_docs"],
        comparison_results=state["comparison_results"],
        expected_assessment=state["expected_assessment"],
    )
    state["metrics"] = compute_dashboard_metrics(state)
    state["last_updated"] = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return state
