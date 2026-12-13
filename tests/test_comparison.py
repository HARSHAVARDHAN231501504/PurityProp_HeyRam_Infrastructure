"""Tests for value normalization and cross-document comparison engine."""

from __future__ import annotations

import config
from modules import normalizer
from modules.comparison import run_cross_document_comparison
from modules.schemas import make_field_entry


def test_normalization_survey_area_and_names():
    sv1 = normalizer.normalize_survey_number("S.No. 123 - 4A")
    sv2 = normalizer.normalize_survey_number("123/4a")
    assert sv1["canonical"] == "123/4A"
    assert sv2["canonical"] == "123/4A"

    # 2400 Sq.Ft vs 0-02.23 Hectares (~2400.35 Sq.Ft) vs 5.51 Cents (~2400.16 Sq.Ft)
    a1 = normalizer.normalize_area("2400 Sq.Ft")
    a2 = normalizer.normalize_area("0-02.23 Hectares")
    a3 = normalizer.normalize_area("5.51 Cents")
    assert a1["sq_ft"] == 2400.0
    assert abs(a2["sq_ft"] - 2400.35) < 5.0
    assert abs(a3["sq_ft"] - 2400.16) < 5.0

    # Tamil & English name equivalence + honorific removal
    cmp_ok = normalizer.compare_name_lists(["Thiru. R. Ramesh"], ["R. Ramesh"])
    assert cmp_ok["status"] == config.COMP_MATCH

    cmp_sri = normalizer.compare_name_lists(["Sri. K. RAMACHANDRAN"], ["K. Ramachandran"])
    assert cmp_sri["status"] == config.COMP_MATCH

    d_deed = normalizer.normalize_date("19th day of\nJuly monthof 1996 year")
    assert d_deed["iso"] == "1996-07-19"
    assert d_deed["is_valid"] is True

    loc_rev = normalizer.normalize_location("KARUNGUZHI REVENUE VILLAGE")
    assert loc_rev == "karunguzhi"

    cmp_tamil = normalizer.compare_name_lists(["முருகன்"], ["Murugan"])
    assert cmp_tamil["status"] == config.COMP_MATCH

    # Partial / initial ambiguity should be conservative -> Needs manual or professional review
    cmp_partial = normalizer.compare_name_lists(["R. Kumar"], ["Rajesh Kumar"])
    assert cmp_partial["status"] == config.COMP_NEEDS_REVIEW


def _doc(filename: str, doc_type: str, field_vals: dict[str, str], derived: dict | None = None):
    fields = {
        k: make_field_entry(
            field_key=k,
            field_name=k.replace("_", " ").title(),
            value=v,
            normalized_value=v,
            source_document=filename,
            page=1,
            extraction_method="Test",
            confidence=0.95,
            status=config.STATUS_EXTRACTED,
        )
        for k, v in field_vals.items()
    }
    return {
        "filename": filename,
        "document_type": doc_type,
        "fields": fields,
        "derived_attributes": {
            k: {"value": v, "normalized_value": v, "page": 1}
            for k, v in (derived or {}).items()
        },
    }


def test_comparison_detects_area_and_survey_conflict():
    patta = _doc(
        "patta.pdf",
        config.DOC_TYPE_PATTA,
        {
            "patta_number": "111",
            "survey_number": "129",
            "subdivision_number": "2B",
            "owner_name": "Vijay Kumar",
            "land_area": "3600 Sq.Ft",
            "village": "Tambaram",
            "taluk": "Tambaram",
            "district": "Chengalpattu",
        },
    )
    sale = _doc(
        "sale.pdf",
        config.DOC_TYPE_SALE_DEED,
        {
            "document_number": "100/2023",
            "registration_date": "12/03/2023",
            "seller_name": "Karthik",
            "buyer_name": "Anitha Raj",
            "property_description": "Plot 5, Tambaram Village, Tambaram Taluk, Chengalpattu District",
            "survey_number": "123/4A",
            "sale_amount": "Rs. 30,00,000",
        },
        derived={"land_area": "2400 Sq.Ft", "village": "Tambaram", "taluk": "Tambaram", "district": "Chengalpattu"},
    )
    results = run_cross_document_comparison([patta, sale])
    by_field = {r["field_name"]: r for r in results}
    assert by_field["Survey Number"]["status"] == config.COMP_CONFLICT
    assert by_field["Land Area / Extent"]["status"] == config.COMP_CONFLICT
    assert by_field["Owner Name (Patta vs Sale Deed)"]["status"] == config.COMP_CONFLICT
    assert by_field["Village"]["status"] == config.COMP_MATCH
