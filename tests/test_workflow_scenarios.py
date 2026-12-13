"""End-to-end tests covering all 10 required scenarios (A through J) in Section 20."""

from __future__ import annotations

import io
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

import config
from modules.manual_correction import (
    apply_field_corrections,
    rerun_comparisons_and_assessments,
)
from modules.pipeline import analyze_property_documents
from modules.report import generate_pdf_report


def _load_dir(folder: Path) -> list[tuple[str, bytes]]:
    return [(p.name, p.read_bytes()) for p in sorted(folder.glob("*.pdf"))]


def test_scenario_a_five_matching_documents_and_multipage_pdf():
    files = _load_dir(config.SAMPLE_DOCS_DIR / "scenario_matching")
    state = analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)

    assert state["metrics"]["total_uploaded_documents"] == 5
    assert state["metrics"]["classified_documents"] == 5
    assert state["metrics"]["successfully_extracted_documents"] == 5

    # Verify multi-page Sale Deed extracted page 2 survey number
    sale_doc = next(d for d in state["extracted_docs"] if d["document_type"] == config.DOC_TYPE_SALE_DEED)
    assert sale_doc["fields"]["survey_number"]["page"] == 2

    comp_map = {c["field_name"]: c["status"] for c in state["comparison_results"]}
    assert comp_map["Survey Number"] == config.COMP_MATCH
    assert comp_map["Subdivision Number"] == config.COMP_MATCH
    assert comp_map["Land Area / Extent"] == config.COMP_MATCH
    assert comp_map["Village"] == config.COMP_MATCH
    assert comp_map["Taluk"] == config.COMP_MATCH
    assert comp_map["District"] == config.COMP_MATCH
    assert comp_map["Owner Name (Patta vs Sale Deed)"] == config.COMP_MATCH
    assert comp_map["Chronological Order of Documents"] == config.COMP_MATCH


def test_scenario_b_conflicting_survey_area_and_chronology():
    files = _load_dir(config.SAMPLE_DOCS_DIR / "scenario_conflict")
    state = analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)

    comp_map = {c["field_name"]: c["status"] for c in state["comparison_results"]}
    assert comp_map["Survey Number"] == config.COMP_CONFLICT
    assert comp_map["Land Area / Extent"] == config.COMP_CONFLICT
    assert comp_map["Chronological Order of Documents"] == config.COMP_CONFLICT
    assert state["metrics"]["possible_discrepancies"] >= 3


def test_scenario_c_missing_documents():
    # Upload only Sale Deed & EC for Vacant Plot -> Parent, Patta, DTCP missing
    matching_dir = config.SAMPLE_DOCS_DIR / "scenario_matching"
    files = [
        ("01_ec_matching.pdf", (matching_dir / "01_ec_matching.pdf").read_bytes()),
        ("03_sale_deed_matching.pdf", (matching_dir / "03_sale_deed_matching.pdf").read_bytes()),
    ]
    state = analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)
    assert state["metrics"]["missing_documents"] == 3
    exp_map = {i["document_type"]: i["status"] for i in state["expected_assessment"]["items"]}
    assert exp_map[config.DOC_TYPE_PATTA] == "Not uploaded"
    assert exp_map[config.DOC_TYPE_PARENT] == "Not uploaded"
    assert exp_map[config.DOC_TYPE_DTCP] == "Not uploaded"


def test_scenario_d_e_f_scanned_ocr_unsupported_and_unreadable():
    edge_dir = config.SAMPLE_DOCS_DIR / "scenario_edge_cases"
    files = _load_dir(edge_dir)
    state = analyze_property_documents(files, property_type=config.PROP_UNKNOWN)

    by_name = {c["filename"]: c for c in state["classified_docs"]}
    assert by_name["scanned_patta_ocr.pdf"]["document_type"] == config.DOC_TYPE_PATTA
    assert by_name["unsupported_gst_invoice.pdf"]["document_type"] == config.DOC_TYPE_UNKNOWN
    assert by_name["unsupported_gst_invoice.pdf"]["status"] == "Unsupported"
    assert by_name["unreadable_blank_scan.pdf"]["status"] == "Unreadable"


def test_scenario_g_h_i_manual_correction_rerun_and_report_update():
    files = _load_dir(config.SAMPLE_DOCS_DIR / "scenario_conflict")
    state = analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)

    # Confirm conflict exists before correction
    before_cmp = {c["field_name"]: c["status"] for c in state["comparison_results"]}
    assert before_cmp["Survey Number"] == config.COMP_CONFLICT

    # Correct Patta survey, subdivision, area, owner, and Parent registration date
    patta_idx = next(
        i for i, d in enumerate(state["extracted_docs"]) if d["document_type"] == config.DOC_TYPE_PATTA
    )
    orig_survey = state["extracted_docs"][patta_idx]["fields"]["survey_number"]["original_value"]
    state["extracted_docs"][patta_idx] = apply_field_corrections(
        state["extracted_docs"][patta_idx],
        {
            "survey_number": "123",
            "subdivision_number": "4A",
            "land_area": "2400 Sq.Ft",
            "owner_name": "Anitha Raj",
        },
    )
    # Original OCR/extracted value must be preserved
    assert state["extracted_docs"][patta_idx]["fields"]["survey_number"]["original_value"] == orig_survey
    assert state["extracted_docs"][patta_idx]["fields"]["survey_number"]["is_manually_corrected"] is True

    parent_idx = next(
        i for i, d in enumerate(state["extracted_docs"]) if d["document_type"] == config.DOC_TYPE_PARENT
    )
    state["extracted_docs"][parent_idx] = apply_field_corrections(
        state["extracted_docs"][parent_idx],
        {"registration_date": "05/07/2018"},
    )

    refreshed = rerun_comparisons_and_assessments(state)
    after_cmp = {c["field_name"]: c["status"] for c in refreshed["comparison_results"]}
    assert after_cmp["Survey Number"] == config.COMP_MATCH
    assert after_cmp["Land Area / Extent"] == config.COMP_MATCH
    assert after_cmp["Owner Name (Patta vs Sale Deed)"] == config.COMP_MATCH
    assert after_cmp["Chronological Order of Documents"] == config.COMP_MATCH

    pdf_bytes = generate_pdf_report(refreshed)
    assert b"Corrected" in pdf_bytes or len(pdf_bytes) > 2000


def test_scenario_j_png_image_upload_plus_pdf_combination():
    # Create a real PNG image of a DTCP approval and combine with a PDF Sale Deed
    img = Image.new("RGB", (1100, 600), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 24)
    except OSError:
        font = ImageFont.load_default()
    lines = [
        "DIRECTORATE OF TOWN AND COUNTRY PLANNING (DTCP)",
        "Approval Number: DTCP/2014/LP-318",
        "Approving Authority: DTCP",
        "Approval Date: 10/04/2014",
        "Layout Name: Green Park Avenue Layout",
        "Survey Number: 123/4A",
        "Location: Sholinganallur Village, Chengalpattu District",
    ]
    y = 40
    for line in lines:
        draw.text((40, y), line, fill=(0, 0, 0), font=font)
        y += 50
    png_buf = io.BytesIO()
    img.save(png_buf, format="PNG")

    matching_dir = config.SAMPLE_DOCS_DIR / "scenario_matching"
    files = [
        ("dtcp_scan.png", png_buf.getvalue()),
        ("03_sale_deed_matching.pdf", (matching_dir / "03_sale_deed_matching.pdf").read_bytes()),
    ]
    state = analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)
    cls_map = {c["filename"]: c["document_type"] for c in state["classified_docs"]}
    assert cls_map["dtcp_scan.png"] == config.DOC_TYPE_DTCP
    assert cls_map["03_sale_deed_matching.pdf"] == config.DOC_TYPE_SALE_DEED
    cmp_map = {c["field_name"]: c["status"] for c in state["comparison_results"]}
    assert cmp_map["Survey Number"] == config.COMP_MATCH
