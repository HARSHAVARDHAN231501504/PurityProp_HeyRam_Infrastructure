"""Optional Google Gemini API service for structured classification and extraction.

Reads API key strictly from environment variables. Never hardcodes credentials.
Returns structured errors when key is missing, quota is exceeded, or JSON is invalid.
"""

from __future__ import annotations

import json
import os
from typing import Any

import requests

import config


def is_gemini_configured(api_key_override: str | None = None) -> bool:
    """Return True if a non-empty Gemini API key is available."""
    key = (api_key_override if api_key_override is not None else os.getenv("GEMINI_API_KEY", "")).strip()
    return bool(key)


def _call_gemini_json(
    prompt: str,
    api_key_override: str | None = None,
    model_override: str | None = None,
    timeout: int | None = None,
) -> dict[str, Any]:
    """Call Gemini generateContent endpoint requesting strict JSON output."""
    api_key = (
        api_key_override
        if api_key_override is not None
        else os.getenv("GEMINI_API_KEY", config.GEMINI_API_KEY)
    ).strip()
    if not api_key:
        return {
            "ok": False,
            "error_type": "missing_api_key",
            "error": "GEMINI_API_KEY is not configured; using local rule-based processing.",
            "data": None,
        }

    model = (model_override or os.getenv("GEMINI_MODEL", config.GEMINI_MODEL)).strip()
    req_timeout = timeout or config.GEMINI_TIMEOUT_SECONDS
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    try:
        resp = requests.post(url, json=payload, timeout=req_timeout)
    except requests.Timeout:
        return {
            "ok": False,
            "error_type": "timeout",
            "error": f"Gemini API request timed out after {req_timeout}s.",
            "data": None,
        }
    except requests.RequestException as exc:
        return {
            "ok": False,
            "error_type": "network_error",
            "error": f"Gemini API connection error: {exc}",
            "data": None,
        }

    if resp.status_code == 429:
        return {
            "ok": False,
            "error_type": "quota_exceeded",
            "error": "Gemini API quota exceeded (HTTP 429). Falling back to local rules.",
            "data": None,
        }

    if resp.status_code in {401, 403}:
        return {
            "ok": False,
            "error_type": "auth_error",
            "error": f"Gemini API authentication failed (HTTP {resp.status_code}).",
            "data": None,
        }

    if resp.status_code >= 400:
        return {
            "ok": False,
            "error_type": "api_error",
            "error": f"Gemini API returned HTTP {resp.status_code}.",
            "data": None,
        }

    try:
        body = resp.json()
        candidates = body.get("candidates") or []
        if not candidates:
            return {
                "ok": False,
                "error_type": "empty_response",
                "error": "Gemini API returned no candidates.",
                "data": None,
            }
        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "".join(p.get("text", "") for p in parts).strip()
        # Strip accidental markdown code fences if present
        if raw_text.startswith("```"):
            raw_text = raw_text.strip("`").lstrip("json").strip()
        parsed = json.loads(raw_text)
        if not isinstance(parsed, dict):
            raise ValueError("Expected JSON object from Gemini.")
        return {"ok": True, "error_type": None, "error": None, "data": parsed}
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "error_type": "invalid_json",
            "error": f"Gemini returned invalid or unparseable JSON: {exc}",
            "data": None,
        }


def classify_document_with_gemini(
    text: str,
    filename: str = "",
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """Use Gemini to classify a Tamil Nadu property document into supported labels."""
    allowed_labels = config.ALL_CLASSIFICATION_LABELS
    snippet = text[:8000]
    prompt = (
        "You are classifying a Tamil Nadu real estate document based strictly on the "
        "extracted text below. Never invent facts.\n"
        f"Allowed document_type values: {json.dumps(allowed_labels)}\n"
        "Return ONLY a JSON object with keys:\n"
        '- "document_type": one exact string from the allowed list\n'
        '- "confidence": float between 0.0 and 1.0\n'
        '- "reason": brief explanation citing observed phrases\n\n'
        f"Filename: {filename}\n"
        f"Document text:\n{snippet}"
    )
    res = _call_gemini_json(prompt, api_key_override=api_key_override)
    if not res["ok"]:
        return res

    data = res["data"]
    doc_type = data.get("document_type", config.DOC_TYPE_UNKNOWN)
    if doc_type not in allowed_labels:
        doc_type = config.DOC_TYPE_UNKNOWN
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
    except (TypeError, ValueError):
        conf = 0.5
    return {
        "ok": True,
        "document_type": doc_type,
        "confidence": round(conf, 2),
        "reason": str(data.get("reason", "Classified by Gemini AI.")),
    }


def extract_fields_with_gemini(
    text: str,
    document_type: str,
    schema_fields: list[dict[str, str]],
    filename: str = "",
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """Use Gemini structured JSON output to extract document-specific fields."""
    if not schema_fields:
        return {
            "ok": False,
            "error_type": "no_schema",
            "error": f"No extraction schema defined for {document_type}.",
            "data": None,
        }

    field_list = [f["key"] for f in schema_fields]
    snippet = text[:14000]
    prompt = (
        f"Extract structured information from this Tamil Nadu '{document_type}' document.\n"
        "Strict rules:\n"
        "1. Never guess or invent names, numbers, dates, or amounts.\n"
        "2. If a field is not present in the text, set value to null and status to 'Not Found'.\n"
        "3. If text for a field is garbled/illegible, set value to null and status to 'Unreadable'.\n"
        "4. If a field is ambiguous, set status to 'Uncertain'.\n"
        "5. Allowed statuses: ['Extracted', 'Not Found', 'Unreadable', 'Uncertain'].\n"
        f"Required field keys: {json.dumps(field_list)}\n"
        "Also optionally include 'supplemental' object with any explicitly stated "
        "'village', 'taluk', 'district', 'subdivision_number', 'land_area' found in the property description.\n"
        "Return ONLY a JSON object with structure:\n"
        "{\n"
        '  "fields": {\n'
        '    "<field_key>": {"value": "<exact string or null>", "status": "<status>", "page": <int or null>, "confidence": <0.0-1.0>}\n'
        "  },\n"
        '  "supplemental": {"village": null, "taluk": null, "district": null, "subdivision_number": null, "land_area": null}\n'
        "}\n\n"
        f"Filename: {filename}\n"
        f"Text:\n{snippet}"
    )
    return _call_gemini_json(prompt, api_key_override=api_key_override)
