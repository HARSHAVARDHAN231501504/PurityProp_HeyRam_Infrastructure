"""OpenCV preprocessing and OCR engine (Tesseract primary, RapidOCR fallback)."""

from __future__ import annotations

import os
import re
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytesseract
from PIL import Image

import config

try:
    from rapidocr_onnxruntime import RapidOCR
except ImportError:  # pragma: no cover - optional runtime fallback
    RapidOCR = None  # type: ignore[assignment]


_COMMON_WINDOWS_TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
    os.path.expandvars(r"%USERPROFILE%\scoop\shims\tesseract.exe"),
    r"C:\ProgramData\chocolatey\bin\tesseract.exe",
]


def find_tesseract_executable() -> str | None:
    """Locate a working Tesseract binary on the host machine, if installed."""
    candidates: list[str] = []
    if config.TESSERACT_CMD:
        candidates.append(config.TESSERACT_CMD)
    which_path = shutil.which("tesseract")
    if which_path:
        candidates.append(which_path)
    candidates.extend(_COMMON_WINDOWS_TESSERACT_PATHS)

    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    return None


@lru_cache(maxsize=1)
def _get_rapidocr_instance() -> Any:
    """Lazily initialize RapidOCR once per process."""
    if RapidOCR is None:
        return None
    return RapidOCR()


def get_ocr_availability() -> dict[str, Any]:
    """Report which OCR engines are currently available on this machine."""
    tess_path = find_tesseract_executable()
    rapid_available = RapidOCR is not None
    return {
        "tesseract_available": tess_path is not None,
        "tesseract_path": tess_path,
        "rapidocr_available": rapid_available,
        "active_engine": (
            "Tesseract OCR"
            if tess_path
            else ("RapidOCR (Fallback)" if rapid_available else "None")
        ),
    }


def _decode_image(image_input: bytes | np.ndarray | Image.Image) -> np.ndarray:
    """Decode bytes, PIL Image, or ndarray into a BGR OpenCV ndarray."""
    if isinstance(image_input, np.ndarray):
        if image_input.ndim == 2:
            return cv2.cvtColor(image_input, cv2.COLOR_GRAY2BGR)
        if image_input.shape[2] == 4:
            return cv2.cvtColor(image_input, cv2.COLOR_RGBA2BGR)
        return image_input

    if isinstance(image_input, Image.Image):
        rgb = np.array(image_input.convert("RGB"))
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

    if isinstance(image_input, (bytes, bytearray)):
        arr = np.frombuffer(image_input, dtype=np.uint8)
        decoded = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if decoded is None:
            raise ValueError("Unable to decode image bytes with OpenCV.")
        return decoded

    raise TypeError(f"Unsupported image input type: {type(image_input)}")


def preprocess_image_for_ocr(image_bgr: np.ndarray, need_binary: bool = False) -> dict[str, Any]:
    """Apply OpenCV preprocessing: grayscale, upscale, denoise, enhance, threshold."""
    h, w = image_bgr.shape[:2]
    upscaled = image_bgr
    if max(w, h) < 1400:
        scale = min(2.0, 1600.0 / max(w, h, 1))
        upscaled = cv2.resize(
            image_bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC
        )

    gray = cv2.cvtColor(upscaled, cv2.COLOR_BGR2GRAY)

    # Check if image is essentially blank or uniform before heavy filtering
    std_dev = float(np.std(gray))
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    steps = [
        "grayscale",
        "upscale" if upscaled is not image_bgr else "native_scale",
    ]
    otsu = None
    if need_binary:
        denoised = cv2.fastNlMeansDenoising(
            gray, None, h=10, templateWindowSize=7, searchWindowSize=21
        )
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        blurred = cv2.GaussianBlur(enhanced, (0, 0), sigmaX=1.0)
        sharpened = cv2.addWeighted(enhanced, 1.35, blurred, -0.35, 0)
        _, otsu = cv2.threshold(sharpened, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        steps.extend(["fastNlMeansDenoising", "CLAHE_contrast", "unsharp_mask", "otsu_thresholding"])
    else:
        # Fast mild bilateral denoise preserves crisp edges and thin '/' punctuation
        upscaled = cv2.bilateralFilter(upscaled, d=5, sigmaColor=25, sigmaSpace=25)
        steps.append("bilateral_denoise")

    return {
        "clean_bgr": upscaled,
        "binary_otsu": otsu,
        "std_dev": std_dev,
        "sharpness_var": laplacian_var,
        "steps": steps,
    }


def _evaluate_text_readability(text: str, confidence: float | None) -> tuple[bool, str | None]:
    """Check whether OCR output contains usable, readable content."""
    cleaned = text.strip()
    if not cleaned:
        return False, "No readable text detected on page."

    alnum_chars = re.findall(r"[A-Za-z0-9\u0B80-\u0BFF]", cleaned)
    if len(alnum_chars) < 8:
        return False, "Extracted text is too sparse or contains only symbols."

    words = [w for w in re.split(r"\s+", cleaned) if len(w) >= 2]
    if len(words) < 2 and len(alnum_chars) < 12:
        return False, "Insufficient readable words extracted."

    if confidence is not None and confidence < 0.30 and len(alnum_chars) < 25:
        return False, f"Very low OCR confidence ({confidence:.2f}); text may be unreadable."

    return True, None


def _run_tesseract(binary_img: np.ndarray, tesseract_path: str) -> tuple[str, float | None]:
    """Execute Tesseract OCR and return text + normalized mean confidence."""
    pytesseract.pytesseract.tesseract_cmd = tesseract_path
    config_str = "--oem 3 --psm 6"
    text = pytesseract.image_to_string(
        binary_img, lang=config.TESSERACT_LANG, config=config_str
    )
    data = pytesseract.image_to_data(
        binary_img,
        lang=config.TESSERACT_LANG,
        config=config_str,
        output_type=pytesseract.Output.DICT,
    )
    confs = []
    for raw_c, word in zip(data.get("conf", []), data.get("text", [])):
        if str(word).strip():
            try:
                val = float(raw_c)
                if val >= 0:
                    confs.append(val / 100.0)
            except (TypeError, ValueError):
                pass
    mean_conf = round(sum(confs) / len(confs), 3) if confs else None
    return text.strip(), mean_conf


_FUSED_WORDS_MAP: list[tuple[str, str]] = [
    (r"\bABSOLUTESALEDEED\b", "ABSOLUTE SALE DEED"),
    (r"\bSALEDEED\b", "SALE DEED"),
    (r"\bDEEDOFSALE\b", "DEED OF SALE"),
    (r"\bGENERALPOWEROFATTORNEY\b", "GENERAL POWER OF ATTORNEY"),
    (r"\bPOWEROFATTORNEY\b", "POWER OF ATTORNEY"),
    (r"\bLANDSURVEYRECORD\b", "LAND SURVEY RECORD"),
    (r"\bREVENUEDEPARTMENT\b", "REVENUE DEPARTMENT"),
    (r"\bREGISTRATIONDEPARTMENT\b", "REGISTRATION DEPARTMENT"),
    (r"\bGOVERNMENTOFTAMILNADU\b", "GOVERNMENT OF TAMIL NADU"),
    (r"\bINDIANONJUDICIAL\b", "INDIA NON JUDICIAL"),
    (r"\bINFA[VY]OURO[FP]\b", "IN FAVOUR OF"),
    (r"\bTOANDINFA[VY]OURO[FP]\b", "TO AND IN FAVOUR OF"),
    (r"\bSCHEDULEOFPROPERTY\b", "SCHEDULE OF PROPERTY"),
    (r"\bREGULARISATIONOFUNAPPROVEDPLOTS\b", "REGULARISATION OF UNAPPROVED PLOTS"),
    (r"\bPAYMENTSLIP\b", "PAYMENT SLIP"),
    (r"\bTOWNANDCOUNTRYPLANNING\b", "TOWN AND COUNTRY PLANNING"),
    (r"\bHEADSURVEYOR\b", "HEAD SURVEYOR"),
    (r"\bTALUKTAHSILDAR\b", "TALUK TAHSILDAR"),
    (r"\bTotalExtentofplot\b", "Total Extent of plot"),
    (r"\bAmountpaidin\b", "Amount paid in"),
    (r"\bPIot\s+No\.", "Plot No."),
    (r"(\d{1,2}(?:st|nd|rd|th))dayof", r"\1 day of"),
    (r"\bmonthof\b", "month of"),
    (r"\bOwnersName\b", "Owners Name"),
    (r"\bPattaNo\b", "Patta No"),
    (r"\bRegistrationNo\b", "Registration No"),
    (r"\bSiteAddress\b", "Site Address"),
    (r"\bCompetentAuthority\b", "Competent Authority"),
    (r"\bPlotDetails\b", "Plot Details"),
    (r"\bSurveyNo\b", "Survey No"),
    (r"\bSurveyDetails\b", "Survey Details"),
    (r"\bSurveyNumber\b", "Survey Number"),
    (r"\bSubdivision\b", "Subdivision"),
    (r"\bSubdivision\b", "Subdivision"),
    (r"\bExtentinSq\.?ft\b", "Extent in Sq.ft"),
    (r"\bDateofRegistration\b", "Date of Registration"),
    (r"\bTotalExtent\b", "Total Extent"),
    (r"\bWetLand\b", "Wet Land"),
    (r"\bDryLand\b", "Dry Land"),
    (r"\bNameoftheApplicant\b", "Name of the Applicant"),
    (r"\bSTAMPVENDOR\b", "STAMP VENDOR"),
    (r"\bofEncumbrance\b", "of Encumbrance"),
    (r"\bonProperty\b", "on Property"),
    (r"\bCertificateof\b", "Certificate of "),
]


def _restore_ocr_spacing(text: str) -> str:
    """Restore clean spacing in OCR text where words or colons were fused."""
    if not text:
        return ""
    s = text.replace("：", ":").replace("；", ";").replace("，", ",")
    for pat, repl in _FUSED_WORDS_MAP:
        s = re.sub(pat, repl, s, flags=re.IGNORECASE)
    # Split lowercase->Uppercase transitions like KarunguzhiVillage -> Karunguzhi Village
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    # Split relation tags whether preceded or followed by glued uppercase text: ALAMELUW/o NATARAJAN -> ALAMELU W/o NATARAJAN
    s = re.sub(r"([A-Za-z]{3,})([SDWC]/o)\b", r"\1 \2", s)
    s = re.sub(r"\b([SDWC]/o)([A-Za-z])", r"\1 \2", s)
    # Split glued suffix words in uppercase/titlecase like CHEYYURTALUK or KARUNGUZHIREVENUEVILLAGE
    s = re.sub(r"([A-Za-z]{3,})(REVENUE)(?=\s*VILLAGE|\b)", r"\1 \2", s, flags=re.I)
    s = re.sub(r"([A-Za-z]{3,})(VILLAGE|TALUK|DISTRICT|DEPARTMENT|PLANNING|AUTHORITY|NUMBER)\b", r"\1 \2", s, flags=re.I)
    # Ensure space before quoted legal role labels like the"SELLER" -> the "SELLER"
    s = re.sub(r'([A-Za-z])"([A-Z]{3,})"', r'\1 "\2"', s)
    # Collapse repeated horizontal spaces while keeping line breaks
    s = re.sub(r"[ \t]{2,}", " ", s)
    return s


def _run_rapidocr(clean_img: np.ndarray) -> tuple[str, float | None]:
    """Execute RapidOCR fallback and return ordered text + mean confidence."""
    engine = _get_rapidocr_instance()
    if engine is None:
        raise RuntimeError("RapidOCR fallback engine is not installed.")
    if clean_img.ndim == 2:
        rgb_img = cv2.cvtColor(clean_img, cv2.COLOR_GRAY2RGB)
    else:
        rgb_img = cv2.cvtColor(clean_img, cv2.COLOR_BGR2RGB)
    result, _ = engine(rgb_img)
    if not result:
        return "", None

    # Sort detections top-to-bottom, left-to-right into lines
    items = []
    confs = []
    heights = []
    for det in result:
        box, line_text, score = det[0], str(det[1]).strip(), float(det[2])
        if not line_text:
            continue
        y_top = min(pt[1] for pt in box)
        y_bot = max(pt[1] for pt in box)
        x_left = min(pt[0] for pt in box)
        items.append((y_top, x_left, line_text))
        confs.append(score)
        heights.append(max(1.0, y_bot - y_top))

    if not items:
        return "", None

    heights_sorted = sorted(heights)
    med_h = heights_sorted[len(heights_sorted) // 2]
    row_tol = max(10.0, min(22.0, med_h * 0.55))

    items.sort(key=lambda item: (round(item[0] / row_tol), item[1]))
    lines: list[str] = []
    current_row_y: float | None = None
    row_tokens: list[str] = []
    for y_top, _, txt in items:
        if current_row_y is None or abs(y_top - current_row_y) <= row_tol:
            row_tokens.append(txt)
            current_row_y = y_top if current_row_y is None else (current_row_y + y_top) / 2.0
        else:
            lines.append(" ".join(row_tokens))
            row_tokens = [txt]
            current_row_y = y_top
    if row_tokens:
        lines.append(" ".join(row_tokens))

    mean_conf = round(sum(confs) / len(confs), 3) if confs else None
    raw_joined = "\n".join(lines).strip()
    return _restore_ocr_spacing(raw_joined), mean_conf


def run_ocr_on_image(
    image_input: bytes | np.ndarray | Image.Image,
    filename: str = "",
    page_num: int = 1,
) -> dict[str, Any]:
    """Run OpenCV preprocessing and OCR on an image or rendered PDF page.

    Never raises silently or fabricates success when OCR fails or the image is unreadable.
    """
    tess_path = find_tesseract_executable()
    try:
        bgr = _decode_image(image_input)
        prep = preprocess_image_for_ocr(bgr, need_binary=bool(tess_path))
    except Exception as exc:
        return {
            "page": page_num,
            "filename": filename,
            "text": "",
            "status": "Unreadable",
            "ocr_engine": "None",
            "confidence": None,
            "preprocessing": [],
            "warning": f"Image decoding/preprocessing failed: {exc}",
        }

    if prep["std_dev"] < 3.5:
        return {
            "page": page_num,
            "filename": filename,
            "text": "",
            "status": "Unreadable",
            "ocr_engine": "Precheck",
            "confidence": 0.0,
            "preprocessing": prep["steps"],
            "warning": "Page appears blank or has insufficient visual contrast for OCR.",
        }

    warnings: list[str] = []

    if prep["sharpness_var"] < 18.0:
        warnings.append("Low image sharpness detected; OCR accuracy may be reduced.")

    text = ""
    confidence: float | None = None
    engine_used = ""

    if tess_path:
        try:
            text, confidence = _run_tesseract(prep["binary_otsu"], tess_path)
            engine_used = "Tesseract OCR"
        except Exception as exc:
            warnings.append(f"Tesseract OCR failed ({exc}); trying fallback OCR.")
            tess_path = None

    if not tess_path:
        if RapidOCR is not None:
            try:
                text, confidence = _run_rapidocr(prep["clean_bgr"])
                engine_used = "RapidOCR (Tesseract unavailable fallback)"
                warnings.append(
                    "Tesseract OCR binary not found on system; used RapidOCR fallback engine."
                )
            except Exception as exc:
                return {
                    "page": page_num,
                    "filename": filename,
                    "text": "",
                    "status": "Failed",
                    "ocr_engine": "Failed",
                    "confidence": None,
                    "preprocessing": prep["steps"],
                    "warning": f"OCR execution failed: {exc}",
                }
        else:
            return {
                "page": page_num,
                "filename": filename,
                "text": "",
                "status": "Failed",
                "ocr_engine": "Unavailable",
                "confidence": None,
                "preprocessing": prep["steps"],
                "warning": (
                    "Tesseract OCR executable is not installed and no fallback OCR "
                    "engine is available."
                ),
            }

    readable, read_issue = _evaluate_text_readability(text, confidence)
    if not readable:
        warnings.append(read_issue or "Page text is unreadable.")
        return {
            "page": page_num,
            "filename": filename,
            "text": text,
            "status": "Unreadable",
            "ocr_engine": engine_used,
            "confidence": confidence,
            "preprocessing": prep["steps"],
            "warning": " ".join(warnings),
        }

    return {
        "page": page_num,
        "filename": filename,
        "text": text,
        "status": "Success",
        "ocr_engine": engine_used,
        "confidence": confidence,
        "preprocessing": prep["steps"],
        "warning": " ".join(warnings) if warnings else None,
    }
