# PurityProp — Testing & Verification Report

**Organization:** Heyram Infrastructure  
**System:** PurityProp (AI-Powered Property Document Analysis & Preliminary Verification)  
**Test Date:** 2026-12-10  
**Environment:** Windows, Python 3.12.10, `pytest 9.1.1`, Streamlit `1.64.0`, Playwright `1.63.0`

---

## 1. Automated Test Suite (`pytest -v`)

Executed `pytest -v` after all final code edits.

**Result:** **18 passed, 0 failed** in 11.82s.

| Test File | Test Case | Status | Scope Verified |
| :--- | :--- | :--- | :--- |
| `tests/test_classifier.py` | `test_classify_all_five_mandatory_types` | PASSED | EC, Patta/Chitta, Sale Deed, Parent Document, DTCP/CMDA Approval |
| `tests/test_classifier.py` | `test_classify_optional_document_types` | PASSED | Property Tax Receipt & Building Plan Approval |
| `tests/test_classifier.py` | `test_unsupported_and_unreadable_not_forced` | PASSED | GST Invoice -> Unsupported; Empty/Unreadable -> Unreadable |
| `tests/test_comparison.py` | `test_normalization_survey_area_and_names` | PASSED | `123-4A` == `123/4A`, `2400 Sq.Ft` ~= `0-02.23 Ha` ~= `5.51 Cents`, Tamil/English names, conservative initials |
| `tests/test_comparison.py` | `test_comparison_detects_area_and_survey_conflict` | PASSED | Survey, land area, and owner conflicts; village match |
| `tests/test_discrepancy.py` | `test_expected_documents_never_say_does_not_exist` | PASSED | Reports `Uploaded` / `Not uploaded` + clarification when `Unknown / Not specified` |
| `tests/test_discrepancy.py` | `test_discrepancy_output_avoids_fraud_labels` | PASSED | Neutral review wording without legal/fraud verdicts |
| `tests/test_extraction.py` | `test_extract_sale_deed_fields_and_statuses` | PASSED | Multi-page page numbers, `Extracted` vs `Not Found` |
| `tests/test_extraction.py` | `test_unreadable_document_marks_fields_unreadable` | PASSED | Blank/unreadable OCR propagates `Unreadable` field status |
| `tests/test_extraction.py` | `test_corrupted_upload_and_scanned_pdf_ocr` | PASSED | Corrupted PDF rejection & scanned PDF OCR extraction (`4418`) |
| `tests/test_extraction.py` | `test_gemini_error_handling_missing_key_timeout_and_bad_json` | PASSED | Missing key, HTTP 429 quota, timeout, and invalid JSON handling |
| `tests/test_reports.py` | `test_generate_all_four_report_formats` | PASSED | PDF (`Page 1 of Y`, disclaimer), Word `.docx`, CSV, JSON |
| `tests/test_workflow_scenarios.py` | `test_scenario_a_five_matching_documents_and_multipage_pdf` | PASSED | Scenario A & J (multi-page PDF, 5 matching docs) |
| `tests/test_workflow_scenarios.py` | `test_scenario_b_conflicting_survey_area_and_chronology` | PASSED | Scenario B (conflicting survey, area, chronology) |
| `tests/test_workflow_scenarios.py` | `test_scenario_c_missing_documents` | PASSED | Scenario C (missing Parent, Patta, DTCP reported `Not uploaded`) |
| `tests/test_workflow_scenarios.py` | `test_scenario_d_e_f_scanned_ocr_unsupported_and_unreadable` | PASSED | Scenarios D, E, F (scanned OCR, unsupported GST invoice, blank scan) |
| `tests/test_workflow_scenarios.py` | `test_scenario_g_h_i_manual_correction_rerun_and_report_update` | PASSED | Scenarios G, H, I (manual edit preserving original, comparison re-run, PDF update) |
| `tests/test_workflow_scenarios.py` | `test_scenario_j_png_image_upload_plus_pdf_combination` | PASSED | Scenario J (PNG scan via OpenCV+OCR combined with PDF Sale Deed) |

---

## 2. Live Streamlit Application & Sample Document Verification

Verified via headless Chromium (Playwright) against the running `streamlit run app.py` server:
- Uploaded all 5 synthetic PDF documents from `sample_documents/scenario_matching/` through the **Upload Documents** file uploader and executed **Analyze Documents**.
- Verified Dashboard metrics (`Total Uploaded: 5`, `Classified Docs: 5`, `Extracted Docs: 5`, `Missing Expected Docs: 0`, `Docs Needing Review: 3`), Comparison Results (`Survey Number: Match`, `Subdivision Number: Match`, `Land Area: Match`, `Chronological Order: Match`), Manual Review field editing view, and Report export controls.
- Zero Streamlit UI exceptions (`[data-testid="stException"] == 0`).
- Saved generated sample reports in `output/`:
  - `output/sample_matching_report.pdf`
  - `output/sample_matching_report.docx`
  - `output/sample_matching_extracted.csv`
  - `output/sample_matching_analysis.json`
- Saved UI screenshots in `screenshots/`:
  - `screenshots/01_dashboard_initial.png`
  - `screenshots/02_upload_analyzed.png`
  - `screenshots/03_dashboard_populated.png`
  - `screenshots/04_comparison_results.png`
  - `screenshots/05_manual_review.png`
  - `screenshots/06_reports.png`

---

## 3. Issues Discovered & Fixed During Testing

1. **Trailing `/-` stripped from Indian Rupee sale amounts (`modules/extraction.py`):** `_clean_captured_value` previously stripped trailing `-` even when preceded by `/`, turning `Rs. 48,00,000/-` into `Rs. 48,00,000/`. Updated to preserve `/-`.
2. **Multi-line property descriptions & EC transaction types (`modules/extraction.py`):** Updated regex lookaheads (`\Z` and `Survey Number`) and `transaction_type` character allowance so `property_description` and `transaction_type` extract cleanly across multi-line blocks.
3. **EC party role annotations (`modules/normalizer.py`):** Added stripping for `(Executant)`, `(Claimant)`, `(Vendor)`, `(Vendee)` inside `normalize_name` so EC party names match Sale Deed party names accurately.
4. **`EC/` prefix stripped in `normalize_doc_number` (`modules/normalizer.py`):** Fixed prefix stripping so `EC/CHN/2025/88412` retains `EC/CHN/2025/88412` rather than becoming `/CHN/2025/88412`.
5. **Dashboard "Documents Requiring Review" count exceeded total uploaded documents (`modules/manual_correction.py`):** Comparison rows tagged documents as `"filename (DocType)"`, causing `compute_dashboard_metrics` to count both `"filename"` and `"filename (DocType)"`. Normalized to base `filename`.
6. **Sidebar navigation single-click reliability & card borders (`app.py`):** Bound `st.radio` directly via `key="nav_section"` and replaced raw HTML card divs with `st.container(border=True)`.

---

## 4. Environment Observations & Limitations

- **Tesseract OCR Binary:** `tesseract.exe` is not installed in this Windows environment; PurityProp automatically used its `RapidOCR` (`rapidocr-onnxruntime`) fallback after OpenCV preprocessing and explicitly reports `RapidOCR (Fallback)` in the UI. On a workstation with Tesseract installed, `pytesseract` is used automatically.
- **Gemini API:** `GEMINI_API_KEY` was not configured during offline verification; all tests verified local rule-based extraction plus mocked Gemini error-handling paths (`missing_api_key`, `quota_exceeded`, `timeout`, `invalid_json`).
- **Official Portals:** Automated querying of TNREGINET, Tamil Nilam, and DTCP/CMDA was intentionally not implemented to avoid bypassing CAPTCHA/login controls; a transparent manual verification guide is included instead.
