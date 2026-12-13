"""Tests for document classification engine."""

from __future__ import annotations

import config
from modules.classifier import classify_document


def test_classify_all_five_mandatory_types():
    samples = [
        (
            "ec.pdf",
            "CERTIFICATE OF ENCUMBRANCE\nForm No. 15\nEC Ref No: EC/2025/100\nExecutant: A\nClaimant: B",
            config.DOC_TYPE_EC,
        ),
        (
            "patta.pdf",
            "TAMIL NILAM E-SERVICES OF LAND RECORDS\nPATTA / CHITTA\nPatta No: 441\nSub-Division: 2A\nRevenue Village: Velachery\nTaluk: Velachery\nHectare: 0-02.00",
            config.DOC_TYPE_PATTA,
        ),
        (
            "sale.pdf",
            "DEED OF SALE\nVendor: Mr. A\nVendee: Ms. B\nSale Consideration: Rs. 50,00,000\nWitnesseth",
            config.DOC_TYPE_SALE_DEED,
        ),
        (
            "parent.pdf",
            "PARENT DOCUMENT - PREVIOUS TITLE DEED\nDocument Number: 100/2010\nSettlement Deed\nPrevious Owner Name: Mr. A",
            config.DOC_TYPE_PARENT,
        ),
        (
            "dtcp.pdf",
            "DIRECTORATE OF TOWN AND COUNTRY PLANNING (DTCP)\nLayout Approval Order\nApproval No: DTCP/2020/12\nOSR Area Reserved",
            config.DOC_TYPE_DTCP,
        ),
    ]
    for fname, text, expected in samples:
        res = classify_document(text, filename=fname, extraction_status="Success")
        assert res["document_type"] == expected
        assert res["status"] == "Classified"
        assert res["confidence"] >= 0.65


def test_classify_optional_document_types():
    tax_res = classify_document(
        "PROPERTY TAX RECEIPT\nCorporation of Chennai\nAssessment No: 09-123-44\nHalf-Year: 2025-26\nTax Paid: Rs. 3200",
        filename="tax_receipt.pdf",
    )
    assert tax_res["document_type"] == config.DOC_TYPE_TAX

    bld_res = classify_document(
        "BUILDING PLAN APPROVAL\nSanctioned Plan Permit No: BP/2024/11\nBuilt-up Area: 1800 Sq.Ft\nFSI: 1.5",
        filename="building_permit.pdf",
    )
    assert bld_res["document_type"] == config.DOC_TYPE_BUILDING

    gpa_res = classify_document(
        'GENERAL POWER OF ATTORNEY\nBY Smt. ALAMELU hereinafter called the "PRINCIPAL"\nTO AND IN FAVOUR OF Sri. K. RAMACHANDRAN hereinafter called the "ATTORNEY"\nBook 4',
        filename="gpa_scan.jpg",
    )
    assert gpa_res["document_type"] == config.DOC_TYPE_GPA
    assert gpa_res["status"] == "Classified"


def test_sale_deed_with_aadhaar_mention_not_rejected():
    sd = classify_document(
        'ABSOLUTE SALE DEED\nTHIS DEED OF SALE is made on this 19th day of July 1996\nBY Smt. ALAMELU (Aadhaar No. 3849 1029 4756) hereinafter called the "SELLER"\nIN FAVOUR OF Sri. K. RAMACHANDRAN of ONE PART',
        filename="sale_deed_scan.png",
    )
    assert sd["document_type"] == config.DOC_TYPE_SALE_DEED
    assert sd["status"] == "Classified"


def test_unsupported_and_unreadable_not_forced():
    invoice = classify_document(
        "TAX INVOICE\nGSTIN: 33ABCDE1234F1Z5\nInvoice No: 889\nTotal Amount: Rs. 5000",
        filename="gst_invoice.pdf",
    )
    assert invoice["document_type"] == config.DOC_TYPE_UNKNOWN
    assert invoice["status"] == "Unsupported"

    unreadable = classify_document("", filename="blank.pdf", extraction_status="Unreadable")
    assert unreadable["document_type"] == config.DOC_TYPE_UNKNOWN
    assert unreadable["status"] == "Unreadable"
