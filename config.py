"""Central configuration and constants for PurityProp."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = BASE_DIR / "output"
SAMPLE_DOCS_DIR = BASE_DIR / "sample_documents"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"

APP_NAME = "PurityProp"
APP_SUBTITLE = "AI-Powered Property Document Analysis & Preliminary Verification"
ORGANIZATION = "Heyram Infrastructure"

MANDATORY_DISCLAIMER = (
    "These are preliminary findings. Please have them reviewed by a qualified "
    "professional before making any property decision."
)

ALLOWED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_FILE_SIZE_MB = int(os.getenv("PURITYPROP_MAX_FILE_SIZE_MB", "25"))
MAX_FILE_SIZE_BYTES = MAX_FILE_SIZE_MB * 1024 * 1024

# Document Types
DOC_TYPE_EC = "Encumbrance Certificate (EC)"
DOC_TYPE_PATTA = "Patta / Chitta"
DOC_TYPE_SALE_DEED = "Sale Deed"
DOC_TYPE_PARENT = "Parent Document"
DOC_TYPE_DTCP = "DTCP / CMDA Approval"
DOC_TYPE_TAX = "Property Tax Receipt"
DOC_TYPE_BUILDING = "Building Plan Approval"
DOC_TYPE_GPA = "General Power of Attorney (GPA)"
DOC_TYPE_UNKNOWN = "Unknown / Unsupported"

MANDATORY_DOC_TYPES = [
    DOC_TYPE_EC,
    DOC_TYPE_PATTA,
    DOC_TYPE_SALE_DEED,
    DOC_TYPE_PARENT,
    DOC_TYPE_DTCP,
]

OPTIONAL_DOC_TYPES = [
    DOC_TYPE_TAX,
    DOC_TYPE_BUILDING,
    DOC_TYPE_GPA,
]

ALL_SUPPORTED_DOC_TYPES = MANDATORY_DOC_TYPES + OPTIONAL_DOC_TYPES
ALL_CLASSIFICATION_LABELS = ALL_SUPPORTED_DOC_TYPES + [DOC_TYPE_UNKNOWN]

# Extraction Statuses (strictly per specification)
STATUS_EXTRACTED = "Extracted"
STATUS_NOT_FOUND = "Not Found"
STATUS_UNREADABLE = "Unreadable"
STATUS_UNCERTAIN = "Uncertain"

VALID_EXTRACTION_STATUSES = {
    STATUS_EXTRACTED,
    STATUS_NOT_FOUND,
    STATUS_UNREADABLE,
    STATUS_UNCERTAIN,
}

# Comparison Statuses (strictly per specification)
COMP_MATCH = "Match"
COMP_CONFLICT = "Conflict"
COMP_MISSING = "Missing"
COMP_CANNOT_COMPARE = "Cannot compare"
COMP_NEEDS_REVIEW = "Needs manual or professional review"

VALID_COMPARISON_STATUSES = {
    COMP_MATCH,
    COMP_CONFLICT,
    COMP_MISSING,
    COMP_CANNOT_COMPARE,
    COMP_NEEDS_REVIEW,
}

# Property Types (Section 11)
PROP_UNKNOWN = "Unknown / Not specified"
PROP_VACANT_PLOT = "Vacant plot in a layout"
PROP_HOUSE_BUILDING = "House / Building"
PROP_OTHER = "Other"

PROPERTY_TYPES = [
    PROP_UNKNOWN,
    PROP_VACANT_PLOT,
    PROP_HOUSE_BUILDING,
    PROP_OTHER,
]

# Gemini API Configuration (never hardcoded)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
GEMINI_TIMEOUT_SECONDS = int(os.getenv("GEMINI_TIMEOUT_SECONDS", "30"))

# OCR Configuration
TESSERACT_CMD = os.getenv("TESSERACT_CMD", "").strip()
TESSERACT_LANG = os.getenv("TESSERACT_LANG", "eng").strip()
OCR_RENDER_DPI = int(os.getenv("OCR_RENDER_DPI", "220"))
MIN_EMBEDDED_TEXT_CHARS_PER_PAGE = 40
