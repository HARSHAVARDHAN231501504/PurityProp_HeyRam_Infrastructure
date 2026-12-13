"""Document schemas and structured field definitions for PurityProp."""

from __future__ import annotations

from typing import Any

import config

# Exact mandatory and optional fields per document type (Section 4)
DOCUMENT_SCHEMAS: dict[str, list[dict[str, str]]] = {
    config.DOC_TYPE_EC: [
        {"key": "ec_reference_number", "label": "EC Reference Number", "kind": "identifier"},
        {"key": "property_details", "label": "Property Details", "kind": "text"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
        {"key": "transaction_date", "label": "Transaction Date", "kind": "date"},
        {"key": "transaction_type", "label": "Transaction Type", "kind": "text"},
        {"key": "parties_names", "label": "Names of Parties", "kind": "names"},
    ],
    config.DOC_TYPE_PATTA: [
        {"key": "patta_number", "label": "Patta Number", "kind": "identifier"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
        {"key": "subdivision_number", "label": "Subdivision Number", "kind": "subdivision"},
        {"key": "owner_name", "label": "Owner Name", "kind": "name"},
        {"key": "land_area", "label": "Land Area", "kind": "area"},
        {"key": "village", "label": "Village", "kind": "location"},
        {"key": "taluk", "label": "Taluk", "kind": "location"},
        {"key": "district", "label": "District", "kind": "location"},
    ],
    config.DOC_TYPE_SALE_DEED: [
        {"key": "document_number", "label": "Document Number", "kind": "identifier"},
        {"key": "registration_date", "label": "Registration Date", "kind": "date"},
        {"key": "seller_name", "label": "Seller Name", "kind": "name"},
        {"key": "buyer_name", "label": "Buyer Name", "kind": "name"},
        {"key": "property_description", "label": "Property Address / Description", "kind": "text"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
        {"key": "sale_amount", "label": "Sale Amount", "kind": "amount"},
    ],
    config.DOC_TYPE_PARENT: [
        {"key": "document_number", "label": "Document Number", "kind": "identifier"},
        {"key": "registration_date", "label": "Registration Date", "kind": "date"},
        {"key": "previous_owner_name", "label": "Previous Owner Name", "kind": "name"},
        {"key": "property_description", "label": "Property Description", "kind": "text"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
    ],
    config.DOC_TYPE_DTCP: [
        {"key": "approval_number", "label": "Approval Number", "kind": "identifier"},
        {"key": "approving_authority", "label": "Approving Authority", "kind": "text"},
        {"key": "approval_date", "label": "Approval Date", "kind": "date"},
        {"key": "layout_project_name", "label": "Layout / Project Name", "kind": "text"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
        {"key": "location", "label": "Location", "kind": "location"},
    ],
    config.DOC_TYPE_TAX: [
        {"key": "receipt_number", "label": "Receipt Number", "kind": "identifier"},
        {"key": "assessment_number", "label": "Assessment Number", "kind": "identifier"},
        {"key": "owner_name", "label": "Owner / Assessee Name", "kind": "name"},
        {"key": "property_address", "label": "Property Address", "kind": "text"},
        {"key": "tax_period", "label": "Assessment Period", "kind": "text"},
        {"key": "tax_amount", "label": "Tax Amount", "kind": "amount"},
        {"key": "payment_date", "label": "Payment Date", "kind": "date"},
    ],
    config.DOC_TYPE_BUILDING: [
        {"key": "approval_number", "label": "Approval / Permit Number", "kind": "identifier"},
        {"key": "approving_authority", "label": "Approving Authority", "kind": "text"},
        {"key": "approval_date", "label": "Approval Date", "kind": "date"},
        {"key": "owner_name", "label": "Applicant / Owner Name", "kind": "name"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
        {"key": "location", "label": "Site Address / Location", "kind": "location"},
        {"key": "built_up_area", "label": "Sanctioned Built-up Area", "kind": "area"},
    ],
    config.DOC_TYPE_GPA: [
        {"key": "document_number", "label": "Document Number", "kind": "identifier"},
        {"key": "registration_date", "label": "Execution / Registration Date", "kind": "date"},
        {"key": "principal_name", "label": "Principal Name", "kind": "name"},
        {"key": "attorney_name", "label": "Attorney / Agent Name", "kind": "name"},
        {"key": "property_description", "label": "Address / Property Details", "kind": "text"},
        {"key": "survey_number", "label": "Survey Number", "kind": "survey"},
    ],
}


def get_schema_for_document_type(doc_type: str) -> list[dict[str, str]]:
    """Return the field definitions for a supported document type."""
    return DOCUMENT_SCHEMAS.get(doc_type, [])


def make_field_entry(
    *,
    field_key: str,
    field_name: str,
    value: str | None,
    normalized_value: Any,
    source_document: str,
    page: int | None,
    extraction_method: str,
    confidence: float | None,
    status: str,
    notes: str | None = None,
) -> dict[str, Any]:
    """Create a standardized structured field dictionary."""
    if status not in config.VALID_EXTRACTION_STATUSES:
        raise ValueError(f"Invalid extraction status: {status}")
    return {
        "field_key": field_key,
        "field_name": field_name,
        "value": value,
        "normalized_value": normalized_value,
        "original_value": value,
        "original_status": status,
        "corrected_value": None,
        "is_manually_corrected": False,
        "source_document": source_document,
        "page": page,
        "extraction_method": extraction_method,
        "confidence": confidence,
        "status": status,
        "notes": notes,
    }


def get_effective_field_value(field_entry: dict[str, Any]) -> str | None:
    """Return manually corrected value if present, otherwise extracted value."""
    if field_entry.get("is_manually_corrected"):
        return field_entry.get("corrected_value")
    return field_entry.get("value")
