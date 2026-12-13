"""Tests for PDF extraction, OCR preprocessing/fallback, and structured field extraction."""

from __future__ import annotations

import config
from modules.classifier import classify_document
from modules.extraction import extract_structured_information
from modules.pdf_extractor import extract_document_text
from modules.upload import prepare_uploaded_document


def test_extract_sale_deed_fields_and_statuses():
    text_res = {
        "filename": "sale_deed.pdf",
        "page_count": 2,
        "extraction_path": "PyMuPDF Embedded Text",
        "status": "Success",
        "pages": [
            {
                "page": 1,
                "text": (
                    "DEED OF SALE\n"
                    "Document Number: 4512/2023\n"
                    "Registration Date: 15-06-2023\n"
                    "Seller Name: Thiru. R. Ramesh\n"
                    "Buyer Name: Smt. Priya Sundaram\n"
                ),
                "ocr_confidence": None,
            },
            {
                "page": 2,
                "text": (
                    "Property Description: Plot 12, Sholinganallur Village, Chengalpattu District\n"
                    "Survey Number: 123/4A\n"
                ),
                "ocr_confidence": None,
            },
        ],
    }
    text_res["full_text"] = "\n".join(p["text"] for p in text_res["pages"])
    cls = classify_document(text_res["full_text"], filename="sale_deed.pdf")
    ext = extract_structured_information(text_res, cls)

    assert ext["fields"]["document_number"]["value"] == "4512/2023"
    assert ext["fields"]["document_number"]["status"] == config.STATUS_EXTRACTED
    assert ext["fields"]["survey_number"]["page"] == 2
    assert ext["fields"]["survey_number"]["normalized_value"] == "123/4A"
    # Sale amount absent -> must be Not Found, never invented
    assert ext["fields"]["sale_amount"]["value"] is None
    assert ext["fields"]["sale_amount"]["status"] == config.STATUS_NOT_FOUND


def test_unreadable_document_marks_fields_unreadable():
    text_res = {
        "filename": "scan_bad.pdf",
        "page_count": 1,
        "extraction_path": "OCR (Unreadable / Failed)",
        "status": "Unreadable",
        "full_text": "",
        "pages": [{"page": 1, "text": "", "ocr_confidence": 0.0}],
        "error": "Blank scan",
    }
    cls = {
        "filename": "scan_bad.pdf",
        "document_type": config.DOC_TYPE_PATTA,
        "confidence": 0.8,
        "status": "Classified",
    }
    ext = extract_structured_information(text_res, cls)
    assert ext["extraction_status"] == "Unreadable"
    assert all(
        f["status"] == config.STATUS_UNREADABLE for f in ext["fields"].values()
    )


def test_corrupted_upload_and_scanned_pdf_ocr():
    bad = prepare_uploaded_document("broken.pdf", b"not-a-pdf-content")
    assert not bad["is_valid"]
    assert "PDF" in bad["validation_error"]

    scanned_pdf_path = (
        config.SAMPLE_DOCS_DIR / "scenario_edge_cases" / "scanned_patta_ocr.pdf"
    )
    rec = prepare_uploaded_document("scanned_patta_ocr.pdf", scanned_pdf_path.read_bytes())
    assert rec["is_valid"]
    text_res = extract_document_text(rec)
    assert "OCR" in text_res["extraction_path"]
    assert text_res["status"] == "Success"
    assert "4418" in text_res["full_text"]


def test_gemini_error_handling_missing_key_timeout_and_bad_json(monkeypatch):
    import requests
    from services import gemini_service

    # Missing key
    res_no_key = gemini_service.classify_document_with_gemini("Sale Deed", api_key_override="")
    assert not res_no_key["ok"]
    assert res_no_key["error_type"] == "missing_api_key"

    # Quota 429
    class _FakeResp429:
        status_code = 429

    monkeypatch.setattr(requests, "post", lambda *a, **kw: _FakeResp429())
    res_429 = gemini_service.classify_document_with_gemini("Sale Deed", api_key_override="dummy")
    assert not res_429["ok"]
    assert res_429["error_type"] == "quota_exceeded"

    # Invalid JSON
    class _FakeRespBadJson:
        status_code = 200

        @staticmethod
        def json():
            return {"candidates": [{"content": {"parts": [{"text": "not json {"}]}}]}

    monkeypatch.setattr(requests, "post", lambda *a, **kw: _FakeRespBadJson())
    res_bad = gemini_service.classify_document_with_gemini("Sale Deed", api_key_override="dummy")
    assert not res_bad["ok"]
    assert res_bad["error_type"] == "invalid_json"

    # Timeout
    def _raise_timeout(*a, **kw):
        raise requests.Timeout("timed out")

    monkeypatch.setattr(requests, "post", _raise_timeout)
    res_to = gemini_service.classify_document_with_gemini("Sale Deed", api_key_override="dummy")
    assert not res_to["ok"]
    assert res_to["error_type"] == "timeout"
