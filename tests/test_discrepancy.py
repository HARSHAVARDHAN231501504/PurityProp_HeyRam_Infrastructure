"""Tests for expected document rules and discrepancy detection."""

from __future__ import annotations

import config
from modules.discrepancy import detect_discrepancies
from modules.expected_documents import assess_expected_documents


def test_expected_documents_never_say_does_not_exist():
    classified = [
        {"filename": "sale.pdf", "document_type": config.DOC_TYPE_SALE_DEED, "status": "Classified"}
    ]
    res = assess_expected_documents(config.PROP_VACANT_PLOT, classified)
    statuses = {i["document_type"]: i["status"] for i in res["items"]}
    assert statuses[config.DOC_TYPE_SALE_DEED] == "Uploaded"
    assert statuses[config.DOC_TYPE_EC] == "Not uploaded"
    assert statuses[config.DOC_TYPE_DTCP] == "Not uploaded"
    assert all("does not exist" not in s.lower() for s in statuses.values())

    unk = assess_expected_documents(config.PROP_UNKNOWN, classified)
    assert unk["needs_clarification"] is True
    assert "clarification" in unk["clarification_message"].lower()


def test_discrepancy_output_avoids_fraud_labels():
    exp = assess_expected_documents(config.PROP_VACANT_PLOT, [])
    discs = detect_discrepancies(
        upload_records=[{"filename": "bad.exe", "is_valid": False, "validation_error": "Bad ext"}],
        text_results=[],
        classified_docs=[],
        extracted_docs=[],
        comparison_results=[
            {
                "field_name": "Survey Number",
                "documents_compared": ["a.pdf", "b.pdf"],
                "values_by_document": {"a.pdf": "123/4A", "b.pdf": "129/2B"},
                "status": config.COMP_CONFLICT,
                "explanation": "Survey numbers differ.",
            }
        ],
        expected_assessment=exp,
    )
    assert len(discs) >= 2
    combined_text = " ".join(
        f"{d['issue']} {d['why_attention_needed']} {d['recommended_action']}" for d in discs
    ).lower()
    assert "fraud" not in combined_text
    assert "clear title" not in combined_text
    assert "professional review recommended" in combined_text
