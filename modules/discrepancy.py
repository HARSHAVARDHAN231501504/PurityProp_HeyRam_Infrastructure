"""Discrepancy detection module for PurityProp.

Identifies potential mismatches, missing expected documents, missing/unreadable fields,
unusual dates, and unsupported/failed uploads using neutral preliminary-review wording.
Never labels issues as fraud or legal defects.
"""

from __future__ import annotations

from typing import Any

import config
from modules import normalizer


def detect_discrepancies(
    *,
    upload_records: list[dict[str, Any]],
    text_results: list[dict[str, Any]],
    classified_docs: list[dict[str, Any]],
    extracted_docs: list[dict[str, Any]],
    comparison_results: list[dict[str, Any]],
    expected_assessment: dict[str, Any],
) -> list[dict[str, Any]]:
    """Aggregate all document-level and cross-document discrepancies."""
    discrepancies: list[dict[str, Any]] = []

    # 1. Invalid or failed uploaded files
    for rec in upload_records:
        if not rec.get("is_valid", False):
            discrepancies.append(
                {
                    "issue": f"Invalid or unreadable upload: {rec['filename']}",
                    "attention_level": "High Attention",
                    "involved_documents": [rec["filename"]],
                    "conflicting_values": rec.get("validation_error") or "Validation failed",
                    "why_attention_needed": (
                        "The uploaded file could not be validated or opened and was excluded from extraction."
                    ),
                    "recommended_action": (
                        "Possible discrepancy identified – professional review recommended. "
                        "Re-upload a valid, uncorrupted PDF, JPG, or PNG copy."
                    ),
                    "professional_review_recommended": True,
                }
            )

    # 2. OCR / Text extraction failures or unreadable pages
    for tr in text_results:
        if tr.get("status") in {"Unreadable", "Error"}:
            discrepancies.append(
                {
                    "issue": f"Unreadable document text: {tr['filename']}",
                    "attention_level": "High Attention",
                    "involved_documents": [tr["filename"]],
                    "conflicting_values": tr.get("error") or "Text extraction failed / unreadable.",
                    "why_attention_needed": (
                        "No reliable embedded text or OCR text could be read from this document."
                    ),
                    "recommended_action": (
                        "Possible discrepancy identified – professional review recommended. "
                        "Provide a clearer high-resolution scan or inspect the physical original."
                    ),
                    "professional_review_recommended": True,
                }
            )
        elif tr.get("status") == "Partial":
            discrepancies.append(
                {
                    "issue": f"Partially readable document: {tr['filename']}",
                    "attention_level": "Medium Attention",
                    "involved_documents": [tr["filename"]],
                    "conflicting_values": "; ".join(tr.get("warnings") or ["Some pages were unreadable."]),
                    "why_attention_needed": (
                        "One or more pages could not be read reliably by PDF extraction or OCR."
                    ),
                    "recommended_action": (
                        "Manual review recommended against the unreadable page(s) of the original document."
                    ),
                    "professional_review_recommended": True,
                }
            )

    # 3. Unsupported or uncertain document classifications
    for cls in classified_docs:
        if cls.get("status") == "Unsupported" and not cls.get("manual_override"):
            discrepancies.append(
                {
                    "issue": f"Unsupported or unrecognized document: {cls['filename']}",
                    "attention_level": "Medium Attention",
                    "involved_documents": [cls["filename"]],
                    "conflicting_values": cls.get("reason") or "Unknown / Unsupported",
                    "why_attention_needed": (
                        "Document could not be matched to a supported Tamil Nadu property document type."
                    ),
                    "recommended_action": (
                        "Verify whether this file belongs to the property packet or assign the correct "
                        "document type in Manual Review if misclassified."
                    ),
                    "professional_review_recommended": True,
                }
            )
        elif cls.get("status") == "Uncertain" and not cls.get("manual_override"):
            discrepancies.append(
                {
                    "issue": f"Uncertain document classification: {cls['filename']}",
                    "attention_level": "Review Needed",
                    "involved_documents": [cls["filename"]],
                    "conflicting_values": (
                        f"Detected as {cls['document_type']} (confidence {cls.get('confidence', 0):.2f})"
                    ),
                    "why_attention_needed": (
                        "Classification confidence is moderate/low; extracting fields under the wrong "
                        "type may skew comparisons."
                    ),
                    "recommended_action": (
                        "Confirm or adjust the document type in Document Processing / Manual Review."
                    ),
                    "professional_review_recommended": True,
                }
            )

    # 4. Cross-document comparison Conflicts and Review-needed findings
    for cmp_row in comparison_results:
        status = cmp_row.get("status")
        if status == config.COMP_CONFLICT:
            val_summary = " | ".join(
                f"{k}: {v}" for k, v in cmp_row.get("values_by_document", {}).items()
            )
            discrepancies.append(
                {
                    "issue": f"{cmp_row['field_name']} mismatch",
                    "attention_level": "High Attention",
                    "involved_documents": cmp_row.get("documents_compared", []),
                    "conflicting_values": val_summary or "Conflicting values found",
                    "why_attention_needed": cmp_row.get("explanation", ""),
                    "recommended_action": (
                        "Possible discrepancy identified – professional review recommended. "
                        "Verify against certified copies and check for typographical errors in OCR/deeds."
                    ),
                    "professional_review_recommended": True,
                }
            )
        elif status == config.COMP_NEEDS_REVIEW:
            val_summary = " | ".join(
                f"{k}: {v}" for k, v in cmp_row.get("values_by_document", {}).items()
            )
            discrepancies.append(
                {
                    "issue": f"{cmp_row['field_name']} requires review",
                    "attention_level": "Review Needed",
                    "involved_documents": cmp_row.get("documents_compared", []),
                    "conflicting_values": val_summary or "Needs manual verification",
                    "why_attention_needed": cmp_row.get("explanation", ""),
                    "recommended_action": (
                        "Possible discrepancy identified – professional review recommended. "
                        "Confirm values manually or update via Manual Review."
                    ),
                    "professional_review_recommended": True,
                }
            )

    # 5. Missing expected documents
    for exp in expected_assessment.get("items", []):
        if exp["status"] == "Not uploaded":
            is_expected = exp["requirement_level"] == "Expected"
            discrepancies.append(
                {
                    "issue": f"Expected document not uploaded: {exp['document_type']}",
                    "attention_level": "High Attention" if is_expected else "Review Needed",
                    "involved_documents": ["Property Packet"],
                    "conflicting_values": "Not uploaded",
                    "why_attention_needed": (
                        f"{exp['rationale']} ({exp['requirement_level']} for "
                        f"'{expected_assessment.get('property_type')}')."
                    ),
                    "recommended_action": (
                        "Obtain and upload this document for complete preliminary verification, "
                        "or confirm applicability with a qualified professional."
                    ),
                    "professional_review_recommended": True,
                }
            )

    if expected_assessment.get("needs_clarification"):
        discrepancies.append(
            {
                "issue": "Property type not specified for expected-document check",
                "attention_level": "Review Needed",
                "involved_documents": ["Session Configuration"],
                "conflicting_values": config.PROP_UNKNOWN,
                "why_attention_needed": expected_assessment.get("clarification_message", ""),
                "recommended_action": (
                    "Select the appropriate property type (e.g., Vacant plot in a layout or "
                    "House / Building) to refine expected document checks."
                ),
                "professional_review_recommended": True,
            }
        )

    # 6. Missing, Unreadable, Uncertain, or Unusual-Date fields per extracted document
    for doc in extracted_docs:
        if doc.get("document_type") == config.DOC_TYPE_UNKNOWN:
            continue
        fields = doc.get("fields", {})
        missing_fields = [
            f["field_name"]
            for f in fields.values()
            if f.get("status") == config.STATUS_NOT_FOUND
        ]
        unreadable_fields = [
            f["field_name"]
            for f in fields.values()
            if f.get("status") == config.STATUS_UNREADABLE
        ]
        uncertain_fields = [
            f["field_name"]
            for f in fields.values()
            if f.get("status") == config.STATUS_UNCERTAIN
        ]

        if missing_fields:
            discrepancies.append(
                {
                    "issue": f"Missing information in {doc['filename']}",
                    "attention_level": "Medium Attention",
                    "involved_documents": [doc["filename"]],
                    "conflicting_values": f"Not Found: {', '.join(missing_fields)}",
                    "why_attention_needed": (
                        "Required schema fields could not be located in the extracted text."
                    ),
                    "recommended_action": (
                        "Inspect the original document and fill missing values in Manual Review if present."
                    ),
                    "professional_review_recommended": True,
                }
            )

        if unreadable_fields:
            discrepancies.append(
                {
                    "issue": f"Unreadable fields in {doc['filename']}",
                    "attention_level": "High Attention",
                    "involved_documents": [doc["filename"]],
                    "conflicting_values": f"Unreadable: {', '.join(unreadable_fields)}",
                    "why_attention_needed": (
                        "One or more fields appeared garbled or illegible during OCR/extraction."
                    ),
                    "recommended_action": (
                        "Possible discrepancy identified – professional review recommended. "
                        "Check physical copy and enter verified text in Manual Review."
                    ),
                    "professional_review_recommended": True,
                }
            )

        if uncertain_fields:
            discrepancies.append(
                {
                    "issue": f"Uncertain field extraction in {doc['filename']}",
                    "attention_level": "Review Needed",
                    "involved_documents": [doc["filename"]],
                    "conflicting_values": f"Uncertain: {', '.join(uncertain_fields)}",
                    "why_attention_needed": (
                        "Low OCR confidence or multiple candidate values were encountered."
                    ),
                    "recommended_action": (
                        "Verify the highlighted field(s) against the document image/PDF in Manual Review."
                    ),
                    "professional_review_recommended": True,
                }
            )

        # Check individual date fields for unusual dates even if single document
        for key, f in fields.items():
            if "date" in key and f.get("status") in {config.STATUS_EXTRACTED, config.STATUS_UNCERTAIN}:
                val = f.get("corrected_value") if f.get("is_manually_corrected") else f.get("value")
                if val and key != "transaction_date":
                    d_norm = normalizer.normalize_date(val)
                    if d_norm.get("is_unusual"):
                        discrepancies.append(
                            {
                                "issue": f"Unusual date in {doc['filename']} ({f['field_name']})",
                                "attention_level": "High Attention",
                                "involved_documents": [doc["filename"]],
                                "conflicting_values": str(val),
                                "why_attention_needed": d_norm.get("unusual_reason") or "Unusual date.",
                                "recommended_action": (
                                    "Possible discrepancy identified – professional review recommended. "
                                    "Verify the registration/approval date on the original record."
                                ),
                                "professional_review_recommended": True,
                            }
                        )

    return discrepancies
