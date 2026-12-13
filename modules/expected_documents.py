"""Expected document assessment based on property type for PurityProp."""

from __future__ import annotations

from typing import Any

import config


def assess_expected_documents(
    property_type: str,
    classified_docs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Determine expected documents for the property type and report Uploaded / Not uploaded."""
    if property_type not in config.PROPERTY_TYPES:
        property_type = config.PROP_UNKNOWN

    uploaded_by_type: dict[str, list[str]] = {}
    for doc in classified_docs:
        dtype = doc.get("document_type", config.DOC_TYPE_UNKNOWN)
        if dtype != config.DOC_TYPE_UNKNOWN:
            uploaded_by_type.setdefault(dtype, []).append(doc["filename"])

    # Baseline expected documents for any property
    expected_specs: list[tuple[str, str, bool]] = [
        (config.DOC_TYPE_SALE_DEED, "Primary current conveyance deed", True),
        (config.DOC_TYPE_PARENT, "Prior title / link deed establishing chain of title", True),
        (config.DOC_TYPE_EC, "Encumbrance Certificate showing registered transactions", True),
        (config.DOC_TYPE_PATTA, "Revenue land ownership / survey record", True),
    ]

    needs_clarification = False
    clarification_message: str | None = None

    if property_type == config.PROP_UNKNOWN:
        needs_clarification = True
        clarification_message = (
            "Property type is currently 'Unknown / Not specified'. "
            "Expected-document assessment needs clarification: please specify whether the "
            "property is a Vacant plot in a layout or a House / Building to determine whether "
            "DTCP/CMDA Approval and Building Plan Approval are expected."
        )
    elif property_type == config.PROP_VACANT_PLOT:
        expected_specs.append(
            (config.DOC_TYPE_DTCP, "Required for plots in an approved layout", True)
        )
        expected_specs.append(
            (config.DOC_TYPE_TAX, "Property / Vacant Land Tax Receipt (where assessed)", False)
        )
    elif property_type == config.PROP_HOUSE_BUILDING:
        expected_specs.append(
            (config.DOC_TYPE_BUILDING, "Sanctioned Building Plan Approval for constructed structure", True)
        )
        expected_specs.append(
            (config.DOC_TYPE_TAX, "Municipal / Corporation Property Tax Receipt", True)
        )
        expected_specs.append(
            (config.DOC_TYPE_DTCP, "Layout approval (applicable if house is in a layout)", False)
        )
    else:  # PROP_OTHER
        expected_specs.append(
            (config.DOC_TYPE_TAX, "Property Tax Receipt (applicable if assessed)", False)
        )

    items: list[dict[str, Any]] = []
    missing_mandatory_count = 0
    gpa_files = uploaded_by_type.get(config.DOC_TYPE_GPA, [])

    for doc_type, rationale, is_core_expected in expected_specs:
        files = uploaded_by_type.get(doc_type, [])
        is_uploaded = len(files) > 0

        # If a registered General Power of Attorney (GPA) was uploaded in place of a
        # Parent Document, recognize it as a link/authority document rather than flagging it absent.
        if doc_type == config.DOC_TYPE_PARENT and not is_uploaded and gpa_files:
            items.append(
                {
                    "document_type": doc_type,
                    "status": "Uploaded (GPA / Link Deed)",
                    "uploaded_files": gpa_files,
                    "requirement_level": "Expected",
                    "rationale": (
                        "General Power of Attorney (GPA) uploaded as a link/authority document. "
                        "Have a professional also verify the prior conveyance/root title deed."
                    ),
                }
            )
            continue

        status = "Uploaded" if is_uploaded else "Not uploaded"
        if not is_uploaded and is_core_expected:
            missing_mandatory_count += 1
        items.append(
            {
                "document_type": doc_type,
                "status": status,
                "uploaded_files": files,
                "requirement_level": "Expected" if is_core_expected else "Applicable / Recommended",
                "rationale": rationale,
            }
        )

    return {
        "property_type": property_type,
        "needs_clarification": needs_clarification,
        "clarification_message": clarification_message,
        "items": items,
        "missing_expected_count": missing_mandatory_count,
    }
