"""PurityProp — AI-Powered Property Document Analysis and Preliminary Verification System."""

from __future__ import annotations

import datetime as dt
import io
from html import escape
from typing import Any

import pandas as pd
import pymupdf
import streamlit as st
from PIL import Image

import config
from modules.manual_correction import (
    apply_field_corrections,
    override_document_classification,
    rerun_comparisons_and_assessments,
)
from modules.ocr import get_ocr_availability
from modules.official_checks import OFFICIAL_PORTALS
from modules.pipeline import analyze_property_documents
from modules.report import (
    generate_extracted_csv,
    generate_json_export,
    generate_pdf_report,
    generate_word_report,
)
from modules.schemas import get_effective_field_value
from modules.upload import prepare_upload_batch
from services.gemini_service import is_gemini_configured

st.set_page_config(
    page_title=f"{config.APP_NAME} | {config.ORGANIZATION}",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

_CUSTOM_CSS = """
<style>
    .stApp {
        background: linear-gradient(180deg, #F4F7FB 0%, #F8FAFC 100%);
        color: #0F172A;
    }
    .block-container {
        padding-top: 2.8rem;
        padding-bottom: 2.5rem;
        max-width: 1360px;
    }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0B1F3A 0%, #0F294A 60%, #153561 100%);
        color: #FFFFFF;
        border-right: 1px solid rgba(255, 255, 255, 0.08);
    }
    section[data-testid="stSidebar"] * {
        color: #F1F5F9;
    }
    section[data-testid="stSidebar"] .stRadio > label {
        color: #93C5FD !important;
        font-weight: 700;
        text-transform: uppercase;
        font-size: 0.75rem;
        letter-spacing: 0.06em;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label {
        padding: 0.42rem 0.65rem;
        border-radius: 8px;
        margin-bottom: 0.15rem;
        transition: background 0.15s ease;
    }
    section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
        background: rgba(255, 255, 255, 0.09);
    }
    section[data-testid="stSidebar"] div[data-baseweb="select"] * {
        color: #0F172A !important;
    }
    .pp-hero {
        background: radial-gradient(circle at top right, #2563EB 0%, #0F294A 60%, #0A1B33 100%);
        color: #FFFFFF;
        padding: 1.35rem 1.75rem;
        border-radius: 14px;
        margin-bottom: 0.9rem;
        box-shadow: 0 8px 24px rgba(15, 41, 74, 0.14);
        border: 1px solid rgba(147, 197, 253, 0.25);
        display: flex;
        justify-content: space-between;
        align-items: center;
        flex-wrap: wrap;
        gap: 1rem;
    }
    .pp-hero h1 {
        margin: 0;
        font-size: 1.85rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        color: #FFFFFF;
    }
    .pp-hero p {
        margin: 0.25rem 0 0 0;
        color: #DBEAFE;
        font-size: 0.95rem;
    }
    .pp-hero-pills {
        display: flex;
        gap: 0.5rem;
        flex-wrap: wrap;
    }
    .pp-hero-pill {
        background: rgba(255, 255, 255, 0.14);
        border: 1px solid rgba(255, 255, 255, 0.24);
        color: #F8FAFC;
        padding: 0.35rem 0.75rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
    }
    .pp-disclaimer {
        background: linear-gradient(90deg, #FFFBEB 0%, #FEF3C7 100%);
        border: 1px solid #F59E0B;
        border-left: 5px solid #D97706;
        color: #78350F;
        padding: 0.75rem 1.1rem;
        border-radius: 8px;
        font-size: 0.9rem;
        font-weight: 600;
        margin-bottom: 1.15rem;
    }
    .pp-kpi-card {
        background-color: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-top: 4px solid var(--accent, #1E40AF);
        border-radius: 10px;
        padding: 0.95rem 1.05rem;
        box-shadow: 0 2px 6px rgba(15, 41, 74, 0.04);
    }
    .pp-kpi-label {
        font-size: 0.74rem;
        color: #64748B;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }
    .pp-kpi-value {
        font-size: 1.75rem;
        font-weight: 800;
        color: #0F294A;
        margin-top: 0.25rem;
        line-height: 1.1;
    }
    .pp-step-card {
        background: #FFFFFF;
        border: 1px solid #DBEAFE;
        border-radius: 10px;
        padding: 1rem 1.1rem;
        height: 100%;
        box-shadow: 0 1px 4px rgba(15, 41, 74, 0.04);
    }
    .pp-step-num {
        display: inline-block;
        width: 26px;
        height: 26px;
        line-height: 26px;
        text-align: center;
        border-radius: 50%;
        background: #0F294A;
        color: #FFFFFF;
        font-weight: 700;
        font-size: 0.8rem;
        margin-bottom: 0.45rem;
    }
    .pp-badge {
        display: inline-block;
        padding: 0.18rem 0.6rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 700;
        letter-spacing: 0.01em;
    }
    .pp-badge-green { background: #DCFCE7; color: #166534; border: 1px solid #BBF7D0; }
    .pp-badge-red { background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA; }
    .pp-badge-amber { background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }
    .pp-badge-blue { background: #DBEAFE; color: #1E40AF; border: 1px solid #BFDBFE; }
    .pp-badge-gray { background: #E2E8F0; color: #334155; border: 1px solid #CBD5E1; }
    .pp-snapshot-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 0.75rem;
        margin-top: 0.5rem;
    }
    .pp-snapshot-item {
        background: #F8FAFC;
        border: 1px solid #E2E8F0;
        border-radius: 8px;
        padding: 0.65rem 0.85rem;
    }
    .pp-snapshot-key {
        font-size: 0.72rem;
        color: #64748B;
        font-weight: 700;
        text-transform: uppercase;
    }
    .pp-snapshot-val {
        font-size: 0.92rem;
        color: #0F294A;
        font-weight: 600;
        margin-top: 0.15rem;
        word-break: break-word;
    }
</style>
"""
st.markdown(_CUSTOM_CSS, unsafe_allow_html=True)

NAV_SECTIONS = [
    "Dashboard",
    "Upload Documents",
    "Document Processing",
    "Extracted Information",
    "Comparison Results",
    "Discrepancy Report",
    "Missing Documents",
    "Manual Review",
    "Reports",
]

NAV_ICONS = {
    "Dashboard": "📊",
    "Upload Documents": "📤",
    "Document Processing": "⚙️",
    "Extracted Information": "📋",
    "Comparison Results": "🔍",
    "Discrepancy Report": "⚠️",
    "Missing Documents": "📁",
    "Manual Review": "✏️",
    "Reports": "📄",
}


def _init_session_state() -> None:
    if "staged_uploads" not in st.session_state:
        st.session_state["staged_uploads"] = []
    if "staged_records" not in st.session_state:
        st.session_state["staged_records"] = []
    if "analysis_state" not in st.session_state:
        st.session_state["analysis_state"] = None
    if "property_type" not in st.session_state:
        st.session_state["property_type"] = config.PROP_UNKNOWN
    if "use_ai" not in st.session_state:
        st.session_state["use_ai"] = False
    if "nav_section" not in st.session_state:
        st.session_state["nav_section"] = "Dashboard"
    if "uploader_key" not in st.session_state:
        st.session_state["uploader_key"] = 0


def _badge_html(label: str) -> str:
    cls = "pp-badge-gray"
    if label in {
        config.COMP_MATCH,
        config.STATUS_EXTRACTED,
        "Classified",
        "Uploaded",
        "Success",
        "Complete",
        "Valid",
    }:
        cls = "pp-badge-green"
    elif label in {
        config.COMP_CONFLICT,
        config.STATUS_UNREADABLE,
        "Error",
        "High Attention",
        "Unreadable",
        "Invalid",
    }:
        cls = "pp-badge-red"
    elif label in {
        config.COMP_NEEDS_REVIEW,
        config.STATUS_UNCERTAIN,
        "Uncertain",
        "Partial",
        "Review Needed",
        "Medium Attention",
        "Not uploaded",
    }:
        cls = "pp-badge-amber"
    elif label in {config.COMP_MISSING, config.STATUS_NOT_FOUND, "Unsupported"}:
        cls = "pp-badge-blue"
    return f"<span class='pp-badge {cls}'>{escape(label)}</span>"


def _get_preview_image_bytes(filename: str) -> bytes | None:
    """Return PNG/image preview bytes for an uploaded image or first page of a PDF."""
    raw = next(
        (b for name, b in st.session_state.get("staged_uploads", []) if name == filename),
        None,
    )
    if not raw:
        return None
    lower = filename.lower()
    try:
        if lower.endswith((".jpg", ".jpeg", ".png")):
            img = Image.open(io.BytesIO(raw))
            img.thumbnail((900, 900))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()
        if lower.endswith(".pdf"):
            doc = pymupdf.open(stream=raw, filetype="pdf")
            if doc.page_count > 0:
                pix = doc.load_page(0).get_pixmap(dpi=110, alpha=False)
                out = pix.tobytes("png")
                doc.close()
                return out
            doc.close()
    except Exception:
        return None
    return None


def _render_header() -> None:
    ocr_info = get_ocr_availability()
    ai_badge = "Gemini AI Ready" if is_gemini_configured() else "Offline Rule Engine"
    state = st.session_state.get("analysis_state")
    session_pill = (
        f"{state['metrics']['total_uploaded_documents']} Docs Analyzed"
        if state
        else "Ready for Upload"
    )
    st.markdown(
        f"""
        <div class="pp-hero">
            <div>
                <h1>🏛️ {escape(config.APP_NAME)}</h1>
                <p>{escape(config.APP_SUBTITLE)} &nbsp;|&nbsp; {escape(config.ORGANIZATION)}</p>
            </div>
            <div class="pp-hero-pills">
                <span class="pp-hero-pill">OCR: {escape(ocr_info['active_engine'])}</span>
                <span class="pp-hero-pill">{escape(ai_badge)}</span>
                <span class="pp-hero-pill">{escape(session_pill)}</span>
            </div>
        </div>
        <div class="pp-disclaimer">
            &#9888;&#65039; Preliminary Verification Notice: {escape(config.MANDATORY_DISCLAIMER)}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _stage_files(uploaded_files: list[Any]) -> int:
    if not uploaded_files:
        return 0
    existing_sigs = {
        (name, len(data)) for name, data in st.session_state["staged_uploads"]
    }
    added = 0
    for uf in uploaded_files:
        raw_bytes = uf.getvalue()
        sig = (uf.name, len(raw_bytes))
        if sig not in existing_sigs:
            st.session_state["staged_uploads"].append((uf.name, raw_bytes))
            existing_sigs.add(sig)
            added += 1
    st.session_state["staged_records"] = prepare_upload_batch(
        st.session_state["staged_uploads"]
    )
    return added


def _run_analysis_pipeline() -> None:
    staged = st.session_state.get("staged_uploads", [])
    if not staged:
        st.warning("Please upload at least one PDF, JPG, or PNG file before running analysis.")
        return

    prog = st.progress(0, text="Starting PurityProp document analysis...")
    status_box = st.empty()

    def _on_progress(step: int, total: int, message: str) -> None:
        pct = min(95, int((step / max(total, 1)) * 90))
        prog.progress(pct, text=message)
        status_box.caption(message)

    result = analyze_property_documents(
        staged,
        property_type=st.session_state["property_type"],
        use_ai=st.session_state["use_ai"],
        progress_callback=_on_progress,
    )
    prog.progress(100, text="Analysis complete.")
    status_box.empty()
    st.session_state["analysis_state"] = result


def _collect_snapshot(extracted_docs: list[dict[str, Any]]) -> dict[str, str]:
    keys = [
        ("Survey Number(s)", "survey_number"),
        ("Village", "village"),
        ("Taluk", "taluk"),
        ("District", "district"),
        ("Land Area", "land_area"),
        ("Owner / Parties", "owner_name"),
    ]
    out: dict[str, str] = {}
    for label, key in keys:
        vals: list[str] = []
        for doc in extracted_docs:
            fields = doc.get("fields", {})
            val = None
            if key in fields and fields[key].get("status") in {
                config.STATUS_EXTRACTED,
                config.STATUS_UNCERTAIN,
            }:
                val = get_effective_field_value(fields[key])
            elif key in doc.get("derived_attributes", {}):
                val = doc["derived_attributes"][key].get("value")
            if val and str(val).strip() and str(val).strip() not in vals:
                vals.append(str(val).strip())
        out[label] = " | ".join(vals[:2]) if vals else "Not Extracted"
    return out


def _render_dashboard(state: dict[str, Any] | None) -> None:
    st.subheader("Preliminary Analysis Dashboard")

    if state is None:
        m = {
            "total_uploaded_documents": len(st.session_state.get("staged_records", [])),
            "classified_documents": 0,
            "successfully_extracted_documents": 0,
            "possible_discrepancies": 0,
            "missing_documents": 0,
            "documents_requiring_review": 0,
        }
    else:
        m = state["metrics"]

    cols = st.columns(6)
    kpi_defs = [
        ("Total Uploaded", m["total_uploaded_documents"], "#1E40AF"),
        ("Classified Docs", m["classified_documents"], "#0284C7"),
        ("Extracted Docs", m["successfully_extracted_documents"], "#16A34A"),
        ("Discrepancies", m["possible_discrepancies"], "#DC2626"),
        ("Missing Docs", m["missing_documents"], "#D97706"),
        ("Needs Review", m["documents_requiring_review"], "#7C3AED"),
    ]
    for col, (label, val, accent) in zip(cols, kpi_defs):
        with col:
            st.markdown(
                f"""
                <div class="pp-kpi-card" style="--accent: {accent};">
                    <div class="pp-kpi-label">{escape(label)}</div>
                    <div class="pp-kpi-value">{val}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    if state is None:
        st.markdown("---")
        st.markdown("#### Quick Start Workflow")
        s1, s2, s3, s4 = st.columns(4)
        steps = [
            ("1", "Upload Property Packet", "Add EC, Patta/Chitta, Sale Deed, Parent Deed, DTCP/CMDA, or GPA scans (PDF, JPG, PNG)."),
            ("2", "OCR & Classification", "PurityProp extracts text via PyMuPDF or OpenCV+OCR and classifies each document."),
            ("3", "Compare & Flag", "Normalizes survey numbers, areas, dates, and names across documents to surface differences."),
            ("4", "Review & Export", "Correct any misread fields, re-run comparisons, and export PDF, Word, CSV, or JSON reports."),
        ]
        for col, (num, title, desc) in zip([s1, s2, s3, s4], steps):
            with col:
                st.markdown(
                    f"""
                    <div class="pp-step-card">
                        <div class="pp-step-num">{num}</div>
                        <div style="font-weight:700;color:#0F294A;margin-bottom:0.25rem;">{escape(title)}</div>
                        <div style="font-size:0.85rem;color:#475569;">{escape(desc)}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
        st.write("")
        if st.button("Start by Uploading Documents →", type="primary"):
            st.session_state["nav_section"] = "Upload Documents"
            st.rerun()
        return

    st.markdown("---")
    snap = _collect_snapshot(state["extracted_docs"])
    with st.container(border=True):
        st.markdown("#### Extracted Property Snapshot")
        items_html = "".join(
            f"<div class='pp-snapshot-item'><div class='pp-snapshot-key'>{escape(k)}</div>"
            f"<div class='pp-snapshot-val'>{escape(v)}</div></div>"
            for k, v in snap.items()
        )
        st.markdown(f"<div class='pp-snapshot-grid'>{items_html}</div>", unsafe_allow_html=True)

    st.write("")
    c1, c2 = st.columns([1.3, 1])
    with c1:
        st.markdown("#### Uploaded Packet Overview")
        rows = []
        text_map = {t["filename"]: t for t in state["text_results"]}
        for cls in state["classified_docs"]:
            tr = text_map.get(cls["filename"], {})
            rows.append(
                {
                    "Document": cls["filename"],
                    "Detected Type": cls["document_type"],
                    "Confidence": f"{cls.get('confidence', 0):.2f}",
                    "Processing Path": tr.get("extraction_path", "-"),
                    "Status": cls["status"],
                }
            )
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with c2:
        st.markdown("#### Comparison Breakdown")
        comp_counts: dict[str, int] = {}
        for row in state["comparison_results"]:
            comp_counts[row["status"]] = comp_counts.get(row["status"], 0) + 1
        total_cmp = max(1, sum(comp_counts.values()))
        for status_lbl in [
            config.COMP_MATCH,
            config.COMP_NEEDS_REVIEW,
            config.COMP_CONFLICT,
            config.COMP_MISSING,
            config.COMP_CANNOT_COMPARE,
        ]:
            cnt = comp_counts.get(status_lbl, 0)
            if cnt > 0:
                st.write(f"**{status_lbl}**: {cnt} of {total_cmp}")
                st.progress(cnt / total_cmp)
        st.caption(
            f"Property Type: **{state['property_type']}** | Updated: {state['last_updated']}"
        )


def _render_upload_section() -> None:
    st.subheader("Upload Property Documents")
    st.write(
        "Upload all documents belonging to the **same property** (PDF, JPG, PNG; multi-page PDFs supported)."
    )

    with st.container(border=True):
        c_prop, c_ai = st.columns([1.4, 1])
        with c_prop:
            prop_idx = config.PROPERTY_TYPES.index(st.session_state["property_type"])
            selected_prop = st.selectbox(
                "Property Type (used for expected-document checks)",
                options=config.PROPERTY_TYPES,
                index=prop_idx,
                help="PurityProp never assumes whether a property is in a layout or has a building.",
            )
            if selected_prop != st.session_state["property_type"]:
                st.session_state["property_type"] = selected_prop
                if st.session_state["analysis_state"] is not None:
                    st.session_state["analysis_state"] = rerun_comparisons_and_assessments(
                        st.session_state["analysis_state"], property_type=selected_prop
                    )

        with c_ai:
            gemini_ready = is_gemini_configured()
            ai_help = (
                "GEMINI_API_KEY detected in environment."
                if gemini_ready
                else "GEMINI_API_KEY not set. PurityProp runs fully offline using rule-based extraction."
            )
            st.session_state["use_ai"] = st.checkbox(
                "Enable Optional Gemini AI Assistance",
                value=st.session_state["use_ai"] and gemini_ready,
                disabled=not gemini_ready,
                help=ai_help,
            )
            if not gemini_ready:
                st.caption("Offline Rule-Based & OCR mode active (no API key required).")

        uploaded_files = st.file_uploader(
            "Select property documents (PDF, JPG, PNG)",
            type=["pdf", "jpg", "jpeg", "png"],
            accept_multiple_files=True,
            key=f"file_uploader_{st.session_state['uploader_key']}",
        )

        btn_col1, btn_col2, btn_col3 = st.columns([1, 1.2, 1])
        with btn_col1:
            if st.button("Upload Documents", type="secondary", use_container_width=True):
                if uploaded_files:
                    added = _stage_files(uploaded_files)
                    st.session_state["uploader_key"] += 1
                    st.success(f"Added {added} document(s) to the property packet.")
                    st.rerun()
                else:
                    st.warning("Select one or more files first.")

        with btn_col2:
            if st.button("Analyze Documents", type="primary", use_container_width=True):
                if uploaded_files:
                    _stage_files(uploaded_files)
                    st.session_state["uploader_key"] += 1
                _run_analysis_pipeline()

        with btn_col3:
            if st.button("Clear Staged Files", use_container_width=True):
                st.session_state["staged_uploads"] = []
                st.session_state["staged_records"] = []
                st.session_state["analysis_state"] = None
                st.session_state["uploader_key"] += 1
                st.rerun()

    records = st.session_state.get("staged_records", [])
    if records:
        st.markdown("#### Staged Property Documents")
        with st.container(border=True):
            for idx, rec in enumerate(records):
                rc1, rc2, rc3, rc4, rc5 = st.columns([3, 1.1, 1.1, 2.2, 1])
                rc1.write(f"**{rec['filename']}**")
                rc2.write(f"{rec['file_type']} ({rec.get('page_count') or '-'} pg)")
                rc3.write(rec["file_size_display"])
                if rec["is_valid"]:
                    rc4.markdown(_badge_html("Valid"), unsafe_allow_html=True)
                else:
                    rc4.markdown(
                        f"{_badge_html('Invalid')} {escape(rec['validation_error'] or '')}",
                        unsafe_allow_html=True,
                    )
                if rc5.button("Remove", key=f"remove_file_{idx}"):
                    st.session_state["staged_uploads"].pop(idx)
                    st.session_state["staged_records"] = prepare_upload_batch(
                        st.session_state["staged_uploads"]
                    )
                    st.rerun()


def _render_document_processing(state: dict[str, Any] | None) -> None:
    st.subheader("Document Processing & OCR Inspection")
    if state is None:
        st.info("Analyze uploaded documents first to view classification, preview, and OCR results.")
        return

    ocr_info = get_ocr_availability()
    if not ocr_info["tesseract_available"]:
        st.info(
            f"Active OCR engine: **{ocr_info['active_engine']}** "
            "(install Tesseract OCR if you prefer pytesseract)."
        )

    text_map = {t["filename"]: t for t in state["text_results"]}
    upload_map = {u["filename"]: u for u in state["upload_records"]}

    for cls in state["classified_docs"]:
        fname = cls["filename"]
        tr = text_map.get(fname, {})
        ur = upload_map.get(fname, {})

        with st.container(border=True):
            c1, c2, c3, c4 = st.columns([2.4, 1.8, 1.3, 1.3])
            c1.markdown(
                f"**{escape(fname)}**  \nType: `{ur.get('file_type', '-')}` | Pages: `{tr.get('page_count', 0)}`"
            )
            c2.markdown(
                f"Detected: **{escape(cls['document_type'])}**  \n"
                f"Confidence: `{cls.get('confidence', 0):.2f}` ({escape(cls.get('method', '-'))})"
            )
            c3.markdown(
                f"Classification: {_badge_html(cls.get('status', 'Unknown'))}  \n"
                f"OCR/Text: {_badge_html(tr.get('status', 'Error'))}",
                unsafe_allow_html=True,
            )
            c4.markdown(f"Path: `{tr.get('extraction_path', '-')}`")

            st.caption(f"Classification basis: {cls.get('reason', '-')}")
            if tr.get("error"):
                st.error(f"Processing Error: {tr['error']}")
            for w in tr.get("warnings", []):
                st.warning(w)

            if cls.get("status") in {"Uncertain", "Unsupported"}:
                ov_col1, ov_col2 = st.columns([2.2, 1])
                with ov_col1:
                    new_type = st.selectbox(
                        f"Manually assign document type for {fname}",
                        options=config.ALL_CLASSIFICATION_LABELS,
                        index=config.ALL_CLASSIFICATION_LABELS.index(cls["document_type"]),
                        key=f"cls_override_{fname}",
                    )
                with ov_col2:
                    st.write("")
                    st.write("")
                    if st.button("Apply Type", key=f"apply_cls_{fname}"):
                        st.session_state["analysis_state"] = override_document_classification(
                            state, fname, new_type, use_ai=st.session_state["use_ai"]
                        )
                        st.success(f"Reclassified {fname} as {new_type}.")
                        st.rerun()

            with st.expander(f"Inspect Document Preview & Extracted OCR Text — {fname}"):
                prev_col, txt_col = st.columns([1, 1.5])
                with prev_col:
                    prev_bytes = _get_preview_image_bytes(fname)
                    if prev_bytes:
                        st.image(prev_bytes, caption=f"Preview: {fname}", use_container_width=True)
                    else:
                        st.caption("Preview unavailable.")
                with txt_col:
                    full_txt = tr.get("full_text", "").strip()
                    if full_txt:
                        st.text_area(
                            "Extracted Text",
                            value=full_txt,
                            height=280,
                            key=f"raw_text_{fname}",
                            disabled=True,
                        )
                    else:
                        st.info("No readable text extracted from this file.")


def _render_extracted_information(state: dict[str, Any] | None) -> None:
    st.subheader("Extracted Information")
    if state is None:
        st.info("No extracted data available yet. Upload and analyze documents first.")
        return

    rows = []
    for doc_item in state["extracted_docs"]:
        if doc_item["document_type"] == config.DOC_TYPE_UNKNOWN:
            continue
        for f in doc_item.get("fields", {}).values():
            val = get_effective_field_value(f)
            rows.append(
                {
                    "Document": doc_item["filename"],
                    "Document Type": doc_item["document_type"],
                    "Field": f["field_name"],
                    "Extracted Value": val if val else "—",
                    "Normalized Value": str(f.get("normalized_value") or "—"),
                    "Status": f["status"],
                    "Confidence": f"{f['confidence']:.2f}" if f.get("confidence") is not None else "—",
                    "Page": f.get("page") if f.get("page") is not None else "—",
                    "Edited": "Yes" if f.get("is_manually_corrected") else "No",
                }
            )

    if not rows:
        st.warning("No structured property fields were extracted from the classified documents.")
        return

    df = pd.DataFrame(rows)
    fc1, fc2 = st.columns([2, 1.3])
    with fc1:
        doc_filter = st.multiselect(
            "Filter by Document",
            options=sorted(df["Document"].unique().tolist()),
            default=sorted(df["Document"].unique().tolist()),
        )
    with fc2:
        st_filter = st.multiselect(
            "Filter by Extraction Status",
            options=sorted(df["Status"].unique().tolist()),
            default=sorted(df["Status"].unique().tolist()),
        )
    filtered = df[df["Document"].isin(doc_filter) & df["Status"].isin(st_filter)]
    st.dataframe(filtered, use_container_width=True, hide_index=True)


def _render_comparison_results(state: dict[str, Any] | None) -> None:
    st.subheader("Cross-Document Comparison Results")
    if state is None:
        st.info("Analyze documents first to inspect cross-document comparisons.")
        return

    status_options = ["All"] + list(config.VALID_COMPARISON_STATUSES)
    chosen = st.radio(
        "Filter by Comparison Result",
        options=status_options,
        horizontal=True,
        key="cmp_filter_status",
    )

    rows = state["comparison_results"]
    if chosen != "All":
        rows = [r for r in rows if r["status"] == chosen]

    if not rows:
        st.info(f"No comparison rows with status '{chosen}'.")
        return

    for row in rows:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{escape(row['field_name'])}**")
            c2.markdown(_badge_html(row["status"]), unsafe_allow_html=True)
            st.write(row["explanation"])
            if row.get("values_by_document"):
                val_df = pd.DataFrame(
                    [
                        {"Document": k, "Value": v}
                        for k, v in row["values_by_document"].items()
                    ]
                )
                st.dataframe(val_df, use_container_width=True, hide_index=True)


def _render_discrepancy_report(state: dict[str, Any] | None) -> None:
    st.subheader("Discrepancy Report")
    st.caption(
        "Attention levels indicate verification priority and are NOT legal risk ratings."
    )
    if state is None:
        st.info("Analyze documents first to view possible discrepancies.")
        return

    discrepancies = state["discrepancies"]
    if not discrepancies:
        st.success(
            "No cross-document discrepancies or missing-field issues were flagged in the "
            "current session. Professional review is still required."
        )
        return

    attn_filter = st.radio(
        "Filter by Attention Level",
        options=["All", "High Attention", "Medium Attention", "Review Needed"],
        horizontal=True,
        key="disc_filter_attn",
    )
    filtered = (
        discrepancies
        if attn_filter == "All"
        else [d for d in discrepancies if d["attention_level"] == attn_filter]
    )

    for d in filtered:
        with st.container(border=True):
            c1, c2 = st.columns([3, 1])
            c1.markdown(f"**{escape(d['issue'])}**")
            c2.markdown(_badge_html(d["attention_level"]), unsafe_allow_html=True)
            st.write(f"**Involved Documents:** {', '.join(d.get('involved_documents', []))}")
            st.write(f"**Observed / Conflicting Values:** {d['conflicting_values']}")
            st.write(f"**Why Attention Is Needed:** {d['why_attention_needed']}")
            st.info(f"**Recommended Action:** {d['recommended_action']}")


def _render_missing_documents(state: dict[str, Any] | None) -> None:
    st.subheader("Expected & Missing Documents")
    if state is None:
        st.info("Analyze documents first to check expected documents for your property type.")
        return

    cur_prop = st.session_state["property_type"]
    new_prop = st.selectbox(
        "Property Type (adjust if needed — updates missing-document checks immediately)",
        options=config.PROPERTY_TYPES,
        index=config.PROPERTY_TYPES.index(cur_prop),
        key="missing_docs_prop_type",
    )
    if new_prop != cur_prop:
        st.session_state["property_type"] = new_prop
        st.session_state["analysis_state"] = rerun_comparisons_and_assessments(
            state, property_type=new_prop
        )
        st.rerun()

    exp = state["expected_assessment"]
    if exp.get("needs_clarification") and exp.get("clarification_message"):
        st.warning(exp["clarification_message"])

    if (
        exp["property_type"] == config.PROP_HOUSE_BUILDING
        and any(c["document_type"] == config.DOC_TYPE_DTCP for c in state["classified_docs"])
        and not any(c["document_type"] == config.DOC_TYPE_BUILDING for c in state["classified_docs"])
    ):
        st.info(
            "Tip: Your packet includes a DTCP/CMDA plot document and no Building Plan Approval or "
            "Property Tax Receipt. If this property is a plot rather than a constructed house/building, "
            "select **Vacant plot in a layout** above."
        )

    rows = [
        {
            "Expected Document Type": item["document_type"],
            "Requirement": item["requirement_level"],
            "Upload Status": item["status"],
            "Uploaded File(s)": ", ".join(item["uploaded_files"]) or "—",
            "Rationale": item["rationale"],
        }
        for item in exp["items"]
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    with st.expander("All Classified Documents in This Session"):
        cls_rows = [
            {
                "Filename": c["filename"],
                "Detected Document Type": c["document_type"],
                "Status": c["status"],
                "Confidence": f"{c.get('confidence', 0):.2f}",
            }
            for c in state["classified_docs"]
        ]
        st.dataframe(pd.DataFrame(cls_rows), use_container_width=True, hide_index=True)


def _render_manual_review(state: dict[str, Any] | None) -> None:
    st.subheader("Manual Review & Correction")
    if state is None:
        st.info("Analyze documents first to review and correct extracted values.")
        return

    supported_docs = [
        d for d in state["extracted_docs"] if d["document_type"] != config.DOC_TYPE_UNKNOWN
    ]
    all_docs = state["classified_docs"]

    with st.expander("Reclassify a Document Type (Optional)"):
        sel_cls_file = st.selectbox(
            "Select document to reclassify",
            options=[c["filename"] for c in all_docs],
            key="manual_cls_file",
        )
        cur_cls = next(c for c in all_docs if c["filename"] == sel_cls_file)
        new_cls_type = st.selectbox(
            "Document Type",
            options=config.ALL_CLASSIFICATION_LABELS,
            index=config.ALL_CLASSIFICATION_LABELS.index(cur_cls["document_type"]),
            key="manual_cls_type",
        )
        if st.button("Update Document Type & Re-extract"):
            st.session_state["analysis_state"] = override_document_classification(
                state, sel_cls_file, new_cls_type, use_ai=st.session_state["use_ai"]
            )
            st.success(f"Updated {sel_cls_file} to {new_cls_type} and refreshed comparisons.")
            st.rerun()

    if not supported_docs:
        st.warning("No classified property documents available for field editing.")
        return

    selected_file = st.selectbox(
        "Select Document to Edit",
        options=[d["filename"] for d in supported_docs],
        key="manual_edit_doc_select",
    )
    doc_idx = next(
        i for i, d in enumerate(state["extracted_docs"]) if d["filename"] == selected_file
    )
    target_doc = state["extracted_docs"][doc_idx]

    st.caption(
        f"Document Type: **{target_doc['document_type']}** — Original OCR/AI values are preserved."
    )

    prev_bytes = _get_preview_image_bytes(selected_file)
    if prev_bytes:
        with st.expander(f"View Document Image Preview — {selected_file}", expanded=False):
            st.image(prev_bytes, use_container_width=True)

    with st.form(key=f"manual_edit_form_{selected_file}"):
        edited_values: dict[str, str | None] = {}
        edited_statuses: dict[str, str] = {}

        for fkey, fentry in target_doc["fields"].items():
            c1, c2, c3 = st.columns([2.2, 1.3, 1.2])
            active_val = get_effective_field_value(fentry) or ""
            orig_val = fentry.get("original_value") or "None"
            edited_tag = " [Manually Corrected]" if fentry.get("is_manually_corrected") else ""

            with c1:
                edited_values[fkey] = st.text_input(
                    f"{fentry['field_name']}{edited_tag}",
                    value=active_val,
                    key=f"edit_{selected_file}_{fkey}",
                )
                st.caption(
                    f"Original extracted value: `{orig_val}` | Page: {fentry.get('page') or '-'}"
                )
            with c2:
                status_opts = list(config.VALID_EXTRACTION_STATUSES)
                cur_st = (
                    fentry["status"]
                    if fentry["status"] in status_opts
                    else config.STATUS_NOT_FOUND
                )
                edited_statuses[fkey] = st.selectbox(
                    "Status",
                    options=status_opts,
                    index=status_opts.index(cur_st),
                    key=f"status_{selected_file}_{fkey}",
                )
            with c3:
                st.write("Normalized:")
                st.code(str(fentry.get("normalized_value") or "—"), language=None)

        save_btn = st.form_submit_button("Save Corrections")
        if save_btn:
            updated_doc = apply_field_corrections(
                target_doc, edited_values, status_overrides=edited_statuses
            )
            state["extracted_docs"][doc_idx] = updated_doc
            st.session_state["analysis_state"] = rerun_comparisons_and_assessments(state)
            st.success(f"Saved manual corrections for {selected_file} and refreshed results.")
            st.rerun()

    if st.button("Re-run Comparison", type="primary"):
        st.session_state["analysis_state"] = rerun_comparisons_and_assessments(
            st.session_state["analysis_state"],
            property_type=st.session_state["property_type"],
        )
        st.success("All comparisons, discrepancies, and report data recalculated.")
        st.rerun()

    with st.expander("Official Record Verification Guide (TNREGINET, Tamil Nilam, DTCP / CMDA)"):
        st.write(
            "PurityProp does not bypass CAPTCHA or login protections on government portals. "
            "Use the extracted identifiers below to manually verify records on official sites:"
        )
        for p in OFFICIAL_PORTALS:
            st.markdown(
                f"- **{p['source_name']}**: [{p['url']}]({p['url']}) — {p['purpose']} *(Limitation: {p['limitations']})*"
            )
        st.dataframe(pd.DataFrame(state["official_checks"]), use_container_width=True, hide_index=True)


def _render_reports(state: dict[str, Any] | None) -> None:
    st.subheader("Preliminary Analysis Reports & Data Exports")
    if state is None:
        st.info("Analyze documents first to generate PDF, Word, CSV, and JSON reports.")
        return

    timestamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    pdf_bytes = generate_pdf_report(state)
    docx_bytes = generate_word_report(state)
    csv_bytes = generate_extracted_csv(state)
    json_bytes = generate_json_export(state)

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        with st.container(border=True):
            st.markdown("**📕 PDF Report**")
            st.caption("Formatted multi-section report with page numbers and disclaimer.")
            st.download_button(
                "Download PDF Report",
                data=pdf_bytes,
                file_name=f"PurityProp_Report_{timestamp}.pdf",
                mime="application/pdf",
                use_container_width=True,
                type="primary",
            )
    with c2:
        with st.container(border=True):
            st.markdown("**📘 Word Report (.docx)**")
            st.caption("Editable Word document for legal/professional review.")
            st.download_button(
                "Download Word Report (.docx)",
                data=docx_bytes,
                file_name=f"PurityProp_Report_{timestamp}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
    with c3:
        with st.container(border=True):
            st.markdown("**📊 CSV Export**")
            st.caption("Tabular export of all extracted and corrected fields.")
            st.download_button(
                "Download Extracted CSV",
                data=csv_bytes,
                file_name=f"PurityProp_Extracted_{timestamp}.csv",
                mime="text/csv",
                use_container_width=True,
            )
    with c4:
        with st.container(border=True):
            st.markdown("**🧾 Structured JSON**")
            st.caption("Full machine-readable JSON for integrations.")
            st.download_button(
                "Download Structured JSON",
                data=json_bytes,
                file_name=f"PurityProp_Analysis_{timestamp}.json",
                mime="application/json",
                use_container_width=True,
            )

    with st.container(border=True):
        st.markdown("#### Report Contents Included")
        st.write(
            "1. Report title & generation timestamp • 2. Extracted property summary • "
            "3. Documents received & detected types • 4. Extracted details & statuses (with manual edits) • "
            "5. Cross-document comparison results • 6. Possible discrepancies • 7. Missing documents • "
            "8. Missing/unreadable fields • 9. Items requiring professional review • "
            "10. Official source-check status • 11. Analysis limitations • 12. Mandatory disclaimer."
        )


def main() -> None:
    _init_session_state()

    with st.sidebar:
        st.markdown(f"## 🏛️ {config.APP_NAME}")
        st.caption(config.ORGANIZATION)
        st.markdown("---")
        st.radio(
            "Navigation",
            options=NAV_SECTIONS,
            key="nav_section",
            format_func=lambda name: f"{NAV_ICONS.get(name, '•')}  {name}",
        )

        st.markdown("---")
        ocr_status = get_ocr_availability()
        st.caption(f"OCR Engine: {ocr_status['active_engine']}")
        ai_status = "Configured" if is_gemini_configured() else "Offline Rule-Based"
        st.caption(f"AI Extraction: {ai_status}")
        if st.session_state["analysis_state"] is not None:
            m = st.session_state["analysis_state"]["metrics"]
            st.caption(
                f"Session: {m['total_uploaded_documents']} docs | "
                f"{m['possible_discrepancies']} discrepancy item(s)"
            )

    _render_header()
    state = st.session_state.get("analysis_state")

    section = st.session_state["nav_section"]
    if section == "Dashboard":
        _render_dashboard(state)
    elif section == "Upload Documents":
        _render_upload_section()
    elif section == "Document Processing":
        _render_document_processing(state)
    elif section == "Extracted Information":
        _render_extracted_information(state)
    elif section == "Comparison Results":
        _render_comparison_results(state)
    elif section == "Discrepancy Report":
        _render_discrepancy_report(state)
    elif section == "Missing Documents":
        _render_missing_documents(state)
    elif section == "Manual Review":
        _render_manual_review(state)
    elif section == "Reports":
        _render_reports(state)


if __name__ == "__main__":
    main()
