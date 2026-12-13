"""Generate realistic synthetic Tamil Nadu property sample documents for testing PurityProp."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pymupdf
from PIL import Image, ImageDraw, ImageFont

import config


def _create_text_pdf(path: Path, pages_text: list[str]) -> None:
    doc = pymupdf.open()
    for page_txt in pages_text:
        page = doc.new_page(width=595, height=842)
        rect = pymupdf.Rect(42, 48, 553, 800)
        page.insert_textbox(rect, page_txt, fontsize=10.5, fontname="helv")
    doc.save(path)
    doc.close()


def _create_scanned_pdf(path: Path, lines: list[str], blurry: bool = False) -> None:
    """Render text onto a raster image and embed it into a PDF (no embedded text)."""
    img = Image.new("RGB", (1240, 1754), color=(248, 248, 246))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 28)
    except OSError:
        font = ImageFont.load_default()

    y = 80
    for line in lines:
        draw.text((80, y), line, fill=(20, 20, 20), font=font)
        y += 44

    if blurry:
        # Create nearly blank/unreadable smudge for unreadable test
        img = Image.new("RGB", (800, 1000), color=(240, 240, 240))

    img_path = path.with_suffix(".tmp.png")
    img.save(img_path)

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_image(pymupdf.Rect(0, 0, 595, 842), filename=str(img_path))
    doc.save(path)
    doc.close()
    img_path.unlink(missing_ok=True)


def generate_all_samples() -> None:
    base = config.SAMPLE_DOCS_DIR
    matching_dir = base / "scenario_matching"
    conflict_dir = base / "scenario_conflict"
    edge_dir = base / "scenario_edge_cases"

    for d in [matching_dir, conflict_dir, edge_dir]:
        d.mkdir(parents=True, exist_ok=True)

    # --- SCENARIO A: 5 matching documents (with realistic unit/format differences) ---
    _create_text_pdf(
        matching_dir / "01_ec_matching.pdf",
        [
            (
                "GOVERNMENT OF TAMIL NADU - REGISTRATION DEPARTMENT\n"
                "FORM NO. 15 - CERTIFICATE OF ENCUMBRANCE ON PROPERTY\n\n"
                "EC Reference Number: EC/CHN/2025/88412\n"
                "SRO: Tambaram\n"
                "Survey Number: 123/4A\n"
                "Property Details: Plot No. 12, Sholinganallur Village, Sholinganallur Taluk, "
                "Chengalpattu District, measuring 2400 Sq.Ft\n"
                "Transaction Date: 15/06/2023\n"
                "Transaction Type: Sale Deed (Doc No. 4512/2023)\n"
                "Names of Parties: Thiru. R. Ramesh (Executant), Tmt. Priya Sundaram (Claimant)\n"
            )
        ],
    )
    _create_text_pdf(
        matching_dir / "02_patta_chitta_matching.pdf",
        [
            (
                "TAMIL NILAM - E-SERVICES OF LAND RECORDS\n"
                "PATTA / CHITTA EXTRACT\n\n"
                "Patta Number: PT-9045\n"
                "District: Chengalpattu\n"
                "Taluk: Sholinganallur\n"
                "Revenue Village: Sholinganallur\n"
                "Survey Number: 123\n"
                "Sub-Division Number: 4A\n"
                "Land Classification: Dry (Punja)\n"
                "Land Area: 0-02.23 Hectares\n"
                "Owner Name: Priya Sundaram\n"
            )
        ],
    )
    _create_text_pdf(
        matching_dir / "03_sale_deed_matching.pdf",
        [
            (
                "DEED OF SALE (ABSOLUTE SALE DEED)\n\n"
                "Document Number: 4512/2023\n"
                "Registration Date: 15-06-2023\n"
                "Seller Name: Thiru. R. Ramesh\n"
                "Buyer Name: Smt. Priya Sundaram\n"
                "Sale Amount: Rs. 48,00,000/-\n\n"
                "WITNESSETH that the Vendor conveys unto the Vendee free from encumbrances.\n"
            ),
            (
                "SCHEDULE OF PROPERTY\n\n"
                "Property Description: Vacant house site Plot No. 12, Green Park Avenue, "
                "Sholinganallur Village, Sholinganallur Taluk, Chengalpattu District, Tamil Nadu. "
                "Land Area: 2400 Sq.Ft.\n"
                "Survey Number: 123-4A\n"
            ),
        ],
    )
    _create_text_pdf(
        matching_dir / "04_parent_document_matching.pdf",
        [
            (
                "PARENT DOCUMENT - PREVIOUS TITLE DEED (SETTLEMENT DEED)\n\n"
                "Parent Document Number: 1820/2015\n"
                "Registration Date: 20/08/2015\n"
                "Previous Owner Name: R. Ramesh\n"
                "Survey Number: 123/4A\n"
                "Property Description: Plot No. 12, Sholinganallur Village, Sholinganallur Taluk, "
                "Chengalpattu District, Extent: 5.51 Cents\n"
            )
        ],
    )
    _create_text_pdf(
        matching_dir / "05_dtcp_approval_matching.pdf",
        [
            (
                "DIRECTORATE OF TOWN AND COUNTRY PLANNING (DTCP)\n"
                "LAYOUT APPROVAL ORDER\n\n"
                "Approval Number: DTCP/2014/LP-318\n"
                "Approving Authority: Directorate of Town and Country Planning (DTCP)\n"
                "Approval Date: 10/04/2014\n"
                "Layout / Project Name: Green Park Avenue Layout\n"
                "Survey Number: 123/4A\n"
                "Location: Sholinganallur Village, Sholinganallur Taluk, Chengalpattu District\n"
            )
        ],
    )

    # --- SCENARIO B: Conflicting Survey Numbers & Land Areas ---
    _create_text_pdf(
        conflict_dir / "ec_conflict.pdf",
        [
            (
                "ENCUMBRANCE CERTIFICATE - FORM NO. 15\n"
                "EC Reference Number: EC/2025/77120\n"
                "Survey Number: 123/4A\n"
                "Property Details: Tambaram Village, Tambaram Taluk, Chengalpattu District, 2400 Sq.Ft\n"
                "Transaction Date: 12/03/2023\n"
                "Transaction Type: Sale Deed\n"
                "Names of Parties: Karthik Subramanian, Anitha Raj\n"
            )
        ],
    )
    _create_text_pdf(
        conflict_dir / "patta_conflict.pdf",
        [
            (
                "PATTA / CHITTA EXTRACT - TAMIL NILAM\n"
                "Patta Number: 5521\n"
                "District: Chengalpattu\n"
                "Taluk: Tambaram\n"
                "Village: Tambaram\n"
                "Survey Number: 129\n"
                "Subdivision Number: 2B\n"
                "Owner Name: Vijay Kumar\n"
                "Land Area: 3600 Sq.Ft\n"
            )
        ],
    )
    _create_text_pdf(
        conflict_dir / "sale_deed_conflict.pdf",
        [
            (
                "SALE DEED\n"
                "Document Number: 3011/2023\n"
                "Registration Date: 12/03/2023\n"
                "Seller Name: Karthik Subramanian\n"
                "Buyer Name: Anitha Raj\n"
                "Property Description: Plot 5, Tambaram Village, Tambaram Taluk, Chengalpattu District, 2400 Sq.Ft\n"
                "Survey Number: 123/4A\n"
                "Sale Amount: Rs. 32,00,000/-\n"
            )
        ],
    )
    _create_text_pdf(
        conflict_dir / "parent_conflict.pdf",
        [
            (
                "PARENT DOCUMENT (PREVIOUS TITLE DEED)\n"
                "Document Number: 910/2018\n"
                "Registration Date: 05/07/2024\n"
                "Previous Owner Name: Karthik Subramaniyan\n"
                "Property Description: Plot 5, Tambaram Village, Tambaram Taluk, Chengalpattu District, 2400 Sq.Ft\n"
                "Survey Number: 123/4A\n"
            )
        ],
    )
    _create_text_pdf(
        conflict_dir / "dtcp_conflict.pdf",
        [
            (
                "DTCP LAYOUT APPROVAL\n"
                "Approval Number: DTCP/2019/LP-99\n"
                "Approving Authority: Directorate of Town and Country Planning\n"
                "Approval Date: 01/02/2019\n"
                "Layout / Project Name: Sunrise Enclave\n"
                "Survey Number: 123/4A\n"
                "Location: Tambaram Village, Tambaram Taluk, Chengalpattu District\n"
            )
        ],
    )

    # --- EDGE CASES: Scanned OCR PDF, Unsupported Invoice PDF, Blank/Unreadable PDF ---
    _create_scanned_pdf(
        edge_dir / "scanned_patta_ocr.pdf",
        [
            "TAMIL NILAM PATTA CHITTA EXTRACT",
            "Patta Number: 4418",
            "Survey Number: 123/4A",
            "Subdivision Number: 4A",
            "Owner Name: Priya Sundaram",
            "Land Area: 2400 Sq.Ft",
            "Village: Sholinganallur",
            "Taluk: Sholinganallur",
            "District: Chengalpattu",
        ],
        blurry=False,
    )
    _create_text_pdf(
        edge_dir / "unsupported_gst_invoice.pdf",
        [
            (
                "TAX INVOICE\n"
                "GSTIN: 33AABCU9603R1ZM\n"
                "Invoice No: INV-2025-104\n"
                "Customer: ABC Traders\n"
                "Total Payable: Rs. 14,500.00\n"
                "Thank you for your business.\n"
            )
        ],
    )
    _create_scanned_pdf(
        edge_dir / "unreadable_blank_scan.pdf",
        [],
        blurry=True,
    )

    print(f"Sample documents generated under: {base}")


if __name__ == "__main__":
    generate_all_samples()
