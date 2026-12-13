"""Tests for PDF, Word, CSV, and JSON report generation."""

from __future__ import annotations

import json
from io import BytesIO

import pandas as pd
import pymupdf
from docx import Document

import config
from modules.pipeline import analyze_property_documents
from modules.report import (
    generate_extracted_csv,
    generate_json_export,
    generate_pdf_report,
    generate_word_report,
)


def _sample_state():
    sample_dir = config.SAMPLE_DOCS_DIR / "scenario_matching"
    files = [(p.name, p.read_bytes()) for p in sorted(sample_dir.glob("*.pdf"))]
    return analyze_property_documents(files, property_type=config.PROP_VACANT_PLOT)


def test_generate_all_four_report_formats():
    state = _sample_state()

    # 1. PDF
    pdf_bytes = generate_pdf_report(state)
    assert pdf_bytes.startswith(b"%PDF-")
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    full_pdf_text = " ".join(
        (doc[i].get_text() for i in range(doc.page_count))
    )
    full_pdf_text = " ".join(full_pdf_text.split())
    doc.close()
    assert config.MANDATORY_DISCLAIMER in full_pdf_text
    assert "Page 1 of" in full_pdf_text
    assert "4512/2023" in full_pdf_text

    # 2. Word (.docx)
    docx_bytes = generate_word_report(state)
    wdoc = Document(BytesIO(docx_bytes))
    word_text = "\n".join(p.text for p in wdoc.paragraphs)
    assert config.MANDATORY_DISCLAIMER in word_text
    assert len(wdoc.tables) >= 6

    # 3. CSV
    csv_bytes = generate_extracted_csv(state)
    df = pd.read_csv(BytesIO(csv_bytes))
    assert not df.empty
    assert {"Document", "Field Name", "Active Value", "Status"}.issubset(df.columns)

    # 4. JSON
    json_bytes = generate_json_export(state)
    parsed = json.loads(json_bytes.decode("utf-8"))
    assert parsed["disclaimer"] == config.MANDATORY_DISCLAIMER
    assert len(parsed["documents"]) == 5
