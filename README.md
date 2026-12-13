# PurityProp — AI-Powered Property Document Analysis & Preliminary Verification

**Organization:** Heyram Infrastructure  
**Domain:** Tamil Nadu Real Estate Preliminary Document Analysis  

> **Mandatory Disclaimer:**  
> *These are preliminary findings. Please have them reviewed by a qualified professional before making any property decision.*

---

## 1. Project Overview

**PurityProp** is a Python and Streamlit application built to assist buyers, analysts, and property reviewers in performing structured preliminary checks on Tamil Nadu property document packets. Users can upload multiple documents belonging to a single property (PDFs, scanned PDFs, JPGs, PNGs), inspect OCR/PDF text extraction, classify document types, extract structured fields, compare values across documents, review discrepancies, apply manual corrections, re-run comparisons, and export comprehensive PDF, Word, CSV, and JSON reports.

PurityProp is a **preliminary document analysis system**, **not** a legal verification platform. It never declares legal title, ownership validity, or clear title.

---

## 2. Problem Statement

Evaluating a property packet in Tamil Nadu typically involves cross-checking multiple heterogeneous records—Encumbrance Certificates (EC), Patta/Chitta extracts, Sale Deeds, Parent/Link Documents, and DTCP/CMDA approvals—across embedded PDFs and scanned images. Manual review is error-prone when survey numbers (`123/4A` vs `123-4A`), land area units (`Sq.Ft`, `Cents`, `Hectares-Ares`), owner/party names, and registration timelines vary in formatting across documents. PurityProp automates preliminary extraction, normalization, cross-document comparison, and discrepancy reporting while keeping human review and professional sign-off at the center.

---

## 3. Key Features

- **Multi-Document Upload & Validation:** Accepts multiple PDF, JPG, and PNG files in one property session; validates extensions, file sizes, PDF headers, encryption, and image integrity without silently skipping invalid files.
- **Dual-Path Text Extraction & OCR:**
  - *Path 1 (Normal PDFs):* Embedded text extraction via PyMuPDF (`pymupdf`).
  - *Path 2 (Scanned PDFs & Images):* Page rendering + OpenCV preprocessing (grayscale, upscaling, denoising, CLAHE contrast enhancement, unsharp masking, Otsu thresholding) + Tesseract OCR (`pytesseract`) with automatic `RapidOCR` fallback when Tesseract binary is unavailable.
- **Document Classification Engine:** Rule-based weighted keyword/pattern scoring (plus optional Gemini AI refinement) for:
  - Encumbrance Certificate (EC)
  - Patta / Chitta
  - Sale Deed
  - Parent Document
  - DTCP / CMDA Approval
  - Property Tax Receipt (optional)
  - Building Plan Approval (optional)
  - Unknown / Unsupported (never forced into a known category)
- **Structured Information Extraction:** Document-specific schemas with exact statuses (`Extracted`, `Not Found`, `Unreadable`, `Uncertain`), page numbers, confidence scores, and optional grounded Gemini JSON extraction.
- **Independent Python Comparison Engine:** Value normalization (survey numbers, subdivisions, TN Hectare-Are/Cent/Sq.Ft/Sq.M/Ground area conversion, Indian dates, Tamil-English name variants, location synonyms) and conservative matching (`Match`, `Conflict`, `Missing`, `Cannot compare`, `Needs manual or professional review`).
- **Expected Document & Discrepancy Detection:** Property-type-aware expectations (`Unknown / Not specified`, `Vacant plot in a layout`, `House / Building`, `Other`) reporting `Uploaded` vs `Not uploaded` and neutral preliminary discrepancy explanations.
- **Manual Review & Re-run:** Editable field values preserving original OCR/AI extractions, document reclassification, and instant comparison/discrepancy recalculation.
- **Professional Reports & Exports:** Downloadable **PDF** (ReportLab with page numbers), **Word `.docx`** (python-docx), **CSV** (Pandas), and structured **JSON**.

---

## 4. Technology Stack

- **Frontend:** Streamlit + Custom CSS (Navy Blue & White theme)
- **Backend:** Python 3.12+
- **PDF Processing:** PyMuPDF (`pymupdf`)
- **OCR & Image Processing:** Tesseract OCR (`pytesseract`), OpenCV (`opencv-python`), Pillow, RapidOCR (`rapidocr-onnxruntime` fallback)
- **AI Extraction (Optional):** Google Gemini REST API (`GEMINI_API_KEY` via `.env`)
- **Data & Comparison:** Pandas, Python `re`, `difflib`, custom normalizers
- **Report Generation:** ReportLab (PDF), `python-docx` (Word), Pandas (CSV), `json`
- **Testing:** `pytest`, Playwright (UI smoke verification)

---

## 5. Architecture & Folder Structure

Business logic in `modules/` and `services/` is decoupled from the Streamlit UI (`app.py`) and orchestrated via `modules/pipeline.py` so the processing backend can also be integrated directly into a chatbot or API service.

```text
HeyRam-Project/
├── .streamlit/
│   └── config.toml
├── app.py                          # Streamlit dashboard UI
├── config.py                       # Central constants, schemas, disclaimer, env config
├── requirements.txt
├── .env.example
├── README.md
├── testing_report.md
├── modules/
│   ├── __init__.py
│   ├── upload.py                   # Upload validation & batch staging
│   ├── pdf_extractor.py            # PyMuPDF text extraction + OCR routing
│   ├── ocr.py                      # OpenCV preprocessing + Tesseract / RapidOCR
│   ├── classifier.py               # Document classification engine
│   ├── schemas.py                  # Mandatory & optional document field schemas
│   ├── extraction.py               # Rule-based + optional Gemini structured extraction
│   ├── normalizer.py               # Survey, area, date, name, location normalizers
│   ├── comparison.py               # Independent cross-document comparison engine
│   ├── expected_documents.py       # Property-type expected document rules
│   ├── discrepancy.py              # Preliminary discrepancy & review detector
│   ├── manual_correction.py        # Manual edits, reclassification & comparison re-run
│   ├── official_checks.py          # Official TN portal verification guide (non-bypass)
│   ├── pipeline.py                 # Reusable end-to-end orchestration pipeline
│   └── report.py                   # PDF, Word (.docx), CSV, and JSON generators
├── services/
│   ├── __init__.py
│   └── gemini_service.py           # Optional Gemini JSON API client
├── utils/
│   ├── __init__.py
│   └── validators.py               # File extension, size, header & integrity checks
├── scripts/
│   └── generate_sample_docs.py     # Synthetic TN test document generator
├── tests/
│   ├── conftest.py
│   ├── test_classifier.py
│   ├── test_extraction.py
│   ├── test_comparison.py
│   ├── test_discrepancy.py
│   ├── test_reports.py
│   └── test_workflow_scenarios.py
├── sample_documents/               # Generated synthetic PDFs for testing
├── output/                         # Sample generated report outputs
└── screenshots/                    # UI verification screenshots
```

---

## 6. Installation Instructions (Windows)

### Step 1: Python Environment Setup

Open PowerShell in the project root (`HeyRam-Project`):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 2: Tesseract OCR Installation (Windows)

1. Download the official Windows installer from the UB Mannheim Tesseract repository:  
   `https://github.com/UB-Mannheim/tesseract/wiki`
2. Run the installer and install to the default path:  
   `C:\Program Files\Tesseract-OCR\tesseract.exe`
3. Verify installation in PowerShell:
   ```powershell
   "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
   ```
4. Either add `C:\Program Files\Tesseract-OCR` to your Windows `PATH`, or set `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe` in `.env`.

> **Note:** If Tesseract OCR is not installed on the machine, PurityProp automatically falls back to `rapidocr-onnxruntime` and clearly reports the active OCR engine in the UI.

### Step 3: Optional Gemini API Configuration

PurityProp works **completely offline without an API key**. To enable optional Gemini-assisted classification and extraction:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set your key:

```ini
GEMINI_API_KEY=your_actual_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

Never commit `.env` or real API keys to source control.

---

## 7. Running the Application

```powershell
streamlit run app.py
```

Then open the local URL printed by Streamlit (typically `http://localhost:8501`).

### How to Upload & Analyze Documents

1. Navigate to **Upload Documents** in the left sidebar.
2. Select the **Property Type** (`Vacant plot in a layout`, `House / Building`, `Other`, or `Unknown / Not specified`).
3. Choose one or more PDF, JPG, or PNG files belonging to the same property.
4. Click **Upload Documents** to stage and validate files (or remove unwanted files).
5. Click **Analyze Documents** to run text extraction/OCR, classification, extraction, comparison, and discrepancy detection.
6. Review results across **Dashboard**, **Document Processing**, **Extracted Information**, **Comparison Results**, **Discrepancy Report**, and **Missing Documents**.
7. Edit any misread fields in **Manual Review** and click **Re-run Comparison**.
8. Download PDF, Word, CSV, or JSON deliverables from **Reports**.

---

## 8. Running Automated Tests & Sample Documents

Regenerate synthetic sample documents if needed:

```powershell
python scripts/generate_sample_docs.py
```

Run the full automated test suite:

```powershell
pytest -v
```

Synthetic test packets are located in `sample_documents/`:
- `sample_documents/scenario_matching/` — 5 matching documents (EC, Patta/Chitta, multi-page Sale Deed, Parent Document, DTCP Approval) with varied formatting (`123/4A` vs `123-4A`, `2400 Sq.Ft` vs `0-02.23 Hectares` vs `5.51 Cents`).
- `sample_documents/scenario_conflict/` — 5 documents with intentional survey number, land area, owner, and chronological date conflicts.
- `sample_documents/scenario_edge_cases/` — Scanned image-only PDF (`scanned_patta_ocr.pdf`), unsupported document (`unsupported_gst_invoice.pdf`), and unreadable blank scan (`unreadable_blank_scan.pdf`).

---

## 9. Limitations

- Extraction accuracy depends on scan resolution, skew, handwriting/stamp overlap, and document template variations.
- PurityProp does not automatically query TNREGINET, Tamil Nilam, or DTCP/CMDA portals due to interactive CAPTCHA and login controls; a manual verification guide with extracted identifiers is provided instead.
- Preliminary consistency checks cannot verify document authenticity, encumbrances outside the uploaded EC period, or legal title validity.

---

## 10. Mandatory Disclaimer

> **These are preliminary findings. Please have them reviewed by a qualified professional before making any property decision.**
