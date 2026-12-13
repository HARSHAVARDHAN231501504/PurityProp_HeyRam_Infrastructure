"""Independent rule-based cross-document comparison engine for PurityProp."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any

import config
from modules import normalizer
from modules.schemas import get_effective_field_value


def _get_field_val(doc: dict[str, Any], key: str) -> str | None:
    """Retrieve effective (corrected or extracted) value from schema fields or derived attributes."""
    fields = doc.get("fields", {})
    if key in fields:
        entry = fields[key]
        status = entry.get("status")
        val = get_effective_field_value(entry)
        if status in {config.STATUS_EXTRACTED, config.STATUS_UNCERTAIN} or entry.get(
            "is_manually_corrected"
        ):
            if val and str(val).strip():
                return str(val).strip()
        return None

    derived = doc.get("derived_attributes", {})
    if key in derived and derived[key].get("value"):
        return str(derived[key]["value"]).strip()
    return None


def _get_field_status(doc: dict[str, Any], key: str) -> str | None:
    fields = doc.get("fields", {})
    if key in fields:
        return fields[key].get("status")
    return None


def _doc_label(doc: dict[str, Any]) -> str:
    return f"{doc['filename']} ({doc['document_type']})"


def _make_comparison_row(
    *,
    field_name: str,
    documents_compared: list[str],
    values_by_document: dict[str, str],
    status: str,
    explanation: str,
) -> dict[str, Any]:
    if status not in config.VALID_COMPARISON_STATUSES:
        raise ValueError(f"Invalid comparison status: {status}")
    return {
        "field_name": field_name,
        "documents_compared": documents_compared,
        "values_by_document": values_by_document,
        "status": status,
        "explanation": explanation,
    }


def _compare_survey_numbers(docs: list[dict[str, Any]]) -> dict[str, Any]:
    applicable = [
        d for d in docs if d.get("document_type") not in {config.DOC_TYPE_UNKNOWN, config.DOC_TYPE_TAX}
    ]
    values_by_doc: dict[str, str] = {}
    parsed_sets: dict[str, set[str]] = {}
    missing_docs: list[str] = []

    for d in applicable:
        lbl = _doc_label(d)
        sv = _get_field_val(d, "survey_number")
        sub = _get_field_val(d, "subdivision_number")
        if sv:
            comb = normalizer.combine_survey_and_subdivision(sv, sub)
            disp = f"{sv} (Subdiv: {sub})" if sub else sv
            values_by_doc[lbl] = disp
            if comb["canonical_list"]:
                parsed_sets[lbl] = set(comb["canonical_list"])
        else:
            st = _get_field_status(d, "survey_number") or config.STATUS_NOT_FOUND
            values_by_doc[lbl] = f"[{st}]"
            missing_docs.append(lbl)

    if len(applicable) < 2:
        return _make_comparison_row(
            field_name="Survey Number",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_CANNOT_COMPARE,
            explanation="At least two applicable documents are needed to compare Survey Number.",
        )

    if len(parsed_sets) < 2:
        return _make_comparison_row(
            field_name="Survey Number",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MISSING,
            explanation="Survey number is missing or unreadable in too many documents to compare.",
        )

    # Check intersection / equivalence across all documents that provided survey numbers
    all_sets = list(parsed_sets.values())
    common = set.intersection(*all_sets)
    if common:
        note = (
            f"Normalized survey number(s) match across compared documents: {', '.join(sorted(common))}."
        )
        if missing_docs:
            return _make_comparison_row(
                field_name="Survey Number",
                documents_compared=list(values_by_doc.keys()),
                values_by_document=values_by_doc,
                status=config.COMP_NEEDS_REVIEW,
                explanation=f"{note} However, Survey Number was not extracted in: {', '.join(missing_docs)}.",
            )
        return _make_comparison_row(
            field_name="Survey Number",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MATCH,
            explanation=note,
        )

    # Check if base survey numbers match even when subdivision differs or is omitted
    base_sets = [{s.split("/")[0] for s in sset} for sset in all_sets]
    common_bases = set.intersection(*base_sets)
    if common_bases:
        return _make_comparison_row(
            field_name="Survey Number",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_CONFLICT,
            explanation=(
                f"Base survey number ({', '.join(sorted(common_bases))}) matches, "
                "but full survey/subdivision numbers conflict across documents."
            ),
        )

    return _make_comparison_row(
        field_name="Survey Number",
        documents_compared=list(values_by_doc.keys()),
        values_by_document=values_by_doc,
        status=config.COMP_CONFLICT,
        explanation="Survey numbers do not match across the uploaded documents.",
    )


def _compare_subdivisions(docs: list[dict[str, Any]]) -> dict[str, Any]:
    applicable = [
        d for d in docs if d.get("document_type") not in {config.DOC_TYPE_UNKNOWN, config.DOC_TYPE_TAX}
    ]
    values_by_doc: dict[str, str] = {}
    sub_sets: dict[str, set[str]] = {}

    for d in applicable:
        lbl = _doc_label(d)
        explicit_sub = normalizer.normalize_subdivision(_get_field_val(d, "subdivision_number"))
        sv_parsed = normalizer.normalize_survey_number(_get_field_val(d, "survey_number"))
        subs = set(sv_parsed["subdivisions"])
        if explicit_sub:
            subs.add(explicit_sub)
        if subs:
            values_by_doc[lbl] = ", ".join(sorted(subs))
            sub_sets[lbl] = subs

    if len(sub_sets) < 2:
        return _make_comparison_row(
            field_name="Subdivision Number",
            documents_compared=list(values_by_doc.keys()) or [_doc_label(d) for d in applicable],
            values_by_document=values_by_doc or {_doc_label(d): "[Not specified]" for d in applicable},
            status=config.COMP_CANNOT_COMPARE,
            explanation="Subdivision number is available in fewer than two documents.",
        )

    common = set.intersection(*sub_sets.values())
    if common:
        return _make_comparison_row(
            field_name="Subdivision Number",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MATCH,
            explanation=f"Subdivision number(s) align ({', '.join(sorted(common))}).",
        )
    return _make_comparison_row(
        field_name="Subdivision Number",
        documents_compared=list(values_by_doc.keys()),
        values_by_document=values_by_doc,
        status=config.COMP_CONFLICT,
        explanation="Subdivision numbers differ across documents.",
    )


def _compare_location_field(
    docs: list[dict[str, Any]],
    field_key: str,
    display_name: str,
) -> dict[str, Any]:
    applicable = [d for d in docs if d.get("document_type") != config.DOC_TYPE_UNKNOWN]
    values_by_doc: dict[str, str] = {}
    norm_vals: dict[str, str] = {}

    for d in applicable:
        lbl = _doc_label(d)
        raw = _get_field_val(d, field_key)
        # Also inspect location / property_description if specific key absent
        if not raw and field_key in {"village", "taluk", "district"}:
            for alt_key in ["location", "property_description", "property_details", "property_address"]:
                alt_val = _get_field_val(d, alt_key)
                if alt_val:
                    m = re.search(
                        rf"([A-Za-z][A-Za-z .'-]{{2,35}})\s+{field_key}\b|{field_key}\s*[:\-]\s*([A-Za-z][A-Za-z .'-]{{2,35}})",
                        alt_val,
                        flags=re.IGNORECASE,
                    )
                    if m:
                        raw = (m.group(1) or m.group(2)).strip()
                        break
        if raw:
            values_by_doc[lbl] = raw
            nv = normalizer.normalize_location(raw)
            if nv:
                norm_vals[lbl] = nv

    if len(norm_vals) < 2:
        if not values_by_doc:
            return _make_comparison_row(
                field_name=display_name,
                documents_compared=[_doc_label(d) for d in applicable],
                values_by_document={_doc_label(d): "[Not Found]" for d in applicable},
                status=config.COMP_MISSING,
                explanation=f"{display_name} was not found in the uploaded documents.",
            )
        return _make_comparison_row(
            field_name=display_name,
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_CANNOT_COMPARE,
            explanation=f"{display_name} was extracted in only one document; cannot cross-compare.",
        )

    unique_norms = set(norm_vals.values())
    if len(unique_norms) == 1:
        return _make_comparison_row(
            field_name=display_name,
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MATCH,
            explanation=f"{display_name} matches across documents after spelling normalization.",
        )

    # Check high fuzzy similarity (minor typos) vs real conflict
    vals_list = list(unique_norms)
    min_sim = min(
        SequenceMatcher(None, vals_list[i], vals_list[j]).ratio()
        for i in range(len(vals_list))
        for j in range(i + 1, len(vals_list))
    )
    if min_sim >= 0.80:
        return _make_comparison_row(
            field_name=display_name,
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_NEEDS_REVIEW,
            explanation=(
                f"Minor spelling variation observed in {display_name} "
                f"(similarity {min_sim:.2f}); manual confirmation recommended."
            ),
        )
    return _make_comparison_row(
        field_name=display_name,
        documents_compared=list(values_by_doc.keys()),
        values_by_document=values_by_doc,
        status=config.COMP_CONFLICT,
        explanation=f"{display_name} values differ across documents.",
    )


def _compare_property_description(docs: list[dict[str, Any]]) -> dict[str, Any]:
    desc_keys = ["property_description", "property_details", "location", "property_address"]
    values_by_doc: dict[str, str] = {}
    token_sets: dict[str, set[str]] = {}

    for d in docs:
        if d.get("document_type") == config.DOC_TYPE_UNKNOWN:
            continue
        lbl = _doc_label(d)
        raw = None
        for k in desc_keys:
            raw = _get_field_val(d, k)
            if raw:
                break
        if raw:
            values_by_doc[lbl] = raw[:160] + ("..." if len(raw) > 160 else "")
            norm_loc = normalizer.normalize_location(raw) or ""
            toks = {t for t in norm_loc.split() if len(t) >= 3 and not t.isdigit()}
            if toks:
                token_sets[lbl] = toks

    if len(token_sets) < 2:
        return _make_comparison_row(
            field_name="Property Location / Description",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc or {"All": "[Insufficient descriptions]"},
            status=config.COMP_CANNOT_COMPARE,
            explanation="Fewer than two documents contain a comparable property description or location.",
        )

    pairs = list(token_sets.items())
    overlaps: list[float] = []
    for i in range(len(pairs)):
        for j in range(i + 1, len(pairs)):
            s1, s2 = pairs[i][1], pairs[j][1]
            denom = min(len(s1), len(s2))
            if denom > 0:
                overlaps.append(len(s1 & s2) / denom)

    min_overlap = min(overlaps) if overlaps else 0.0
    if min_overlap >= 0.50:
        return _make_comparison_row(
            field_name="Property Location / Description",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MATCH,
            explanation="Property location and description keywords consistently align across documents.",
        )
    if min_overlap >= 0.25:
        return _make_comparison_row(
            field_name="Property Location / Description",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_NEEDS_REVIEW,
            explanation=(
                "Property descriptions only partially overlap across documents; "
                "boundaries and plot/door numbers should be manually reviewed."
            ),
        )
    return _make_comparison_row(
        field_name="Property Location / Description",
        documents_compared=list(values_by_doc.keys()),
        values_by_document=values_by_doc,
        status=config.COMP_CONFLICT,
        explanation="Property descriptions/locations show low overlap across documents.",
    )


def _compare_land_area(docs: list[dict[str, Any]]) -> dict[str, Any]:
    values_by_doc: dict[str, str] = {}
    sqft_by_doc: dict[str, float] = {}

    for d in docs:
        if d.get("document_type") == config.DOC_TYPE_UNKNOWN:
            continue
        lbl = _doc_label(d)
        raw_area = _get_field_val(d, "land_area")
        if raw_area:
            parsed = normalizer.normalize_area(raw_area)
            if parsed["sq_ft"] is not None:
                values_by_doc[lbl] = f"{raw_area} [{parsed['sq_ft']:,.2f} Sq.Ft]"
                sqft_by_doc[lbl] = parsed["sq_ft"]
            else:
                values_by_doc[lbl] = f"{raw_area} [Unparsed unit]"

    if len(sqft_by_doc) < 2:
        if not values_by_doc:
            return _make_comparison_row(
                field_name="Land Area / Extent",
                documents_compared=[],
                values_by_document={"Session": "[Not extracted in any document]"},
                status=config.COMP_MISSING,
                explanation="Land area / extent was not extracted in any document.",
            )
        return _make_comparison_row(
            field_name="Land Area / Extent",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_CANNOT_COMPARE,
            explanation="Convertible land area is present in only one document.",
        )

    vals = list(sqft_by_doc.values())
    min_val = min(vals)
    max_val = max(vals)
    rel_diff = (max_val - min_val) / max(max_val, 1e-6)

    if rel_diff <= 0.02:
        return _make_comparison_row(
            field_name="Land Area / Extent",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_MATCH,
            explanation=(
                f"Converted land areas match within 2% rounding tolerance "
                f"({min_val:,.2f} to {max_val:,.2f} Sq.Ft)."
            ),
        )
    if rel_diff <= 0.05:
        return _make_comparison_row(
            field_name="Land Area / Extent",
            documents_compared=list(values_by_doc.keys()),
            values_by_document=values_by_doc,
            status=config.COMP_NEEDS_REVIEW,
            explanation=(
                f"Minor land area variance of {rel_diff * 100:.1f}% "
                f"({min_val:,.2f} vs {max_val:,.2f} Sq.Ft); review recommended."
            ),
        )
    return _make_comparison_row(
        field_name="Land Area / Extent",
        documents_compared=list(values_by_doc.keys()),
        values_by_document=values_by_doc,
        status=config.COMP_CONFLICT,
        explanation=(
            f"Significant land area mismatch detected after unit conversion: "
            f"{min_val:,.2f} Sq.Ft vs {max_val:,.2f} Sq.Ft ({rel_diff * 100:.1f}% difference)."
        ),
    )


def _compare_owner_and_party_names(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    sale_deeds = [d for d in docs if d.get("document_type") == config.DOC_TYPE_SALE_DEED]
    pattas = [d for d in docs if d.get("document_type") == config.DOC_TYPE_PATTA]
    parents = [d for d in docs if d.get("document_type") == config.DOC_TYPE_PARENT]
    ecs = [d for d in docs if d.get("document_type") == config.DOC_TYPE_EC]

    # 1. Patta Owner vs Sale Deed Buyer / Seller
    if pattas and sale_deeds:
        p = pattas[0]
        sd = sale_deeds[0]
        p_owner = _get_field_val(p, "owner_name")
        sd_buyer = _get_field_val(sd, "buyer_name")
        sd_seller = _get_field_val(sd, "seller_name")
        vals = {
            _doc_label(p): p_owner or "[Not Found]",
            _doc_label(sd): f"Buyer: {sd_buyer or '[Not Found]'} | Seller: {sd_seller or '[Not Found]'}",
        }
        if not p_owner or (not sd_buyer and not sd_seller):
            rows.append(
                _make_comparison_row(
                    field_name="Owner Name (Patta vs Sale Deed)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_MISSING,
                    explanation="Owner or buyer/seller name is missing to compare Patta against Sale Deed.",
                )
            )
        else:
            buyer_cmp = normalizer.compare_name_lists([p_owner], [sd_buyer]) if sd_buyer else {"status": "Conflict", "score": 0.0}
            seller_cmp = normalizer.compare_name_lists([p_owner], [sd_seller]) if sd_seller else {"status": "Conflict", "score": 0.0}
            if buyer_cmp["status"] == config.COMP_MATCH:
                rows.append(
                    _make_comparison_row(
                        field_name="Owner Name (Patta vs Sale Deed)",
                        documents_compared=list(vals.keys()),
                        values_by_document=vals,
                        status=config.COMP_MATCH,
                        explanation=f"Patta owner matches Sale Deed buyer. {buyer_cmp['reason']}",
                    )
                )
            elif seller_cmp["status"] == config.COMP_MATCH:
                rows.append(
                    _make_comparison_row(
                        field_name="Owner Name (Patta vs Sale Deed)",
                        documents_compared=list(vals.keys()),
                        values_by_document=vals,
                        status=config.COMP_NEEDS_REVIEW,
                        explanation=(
                            "Patta still stands in the Sale Deed Seller's name rather than the Buyer's name "
                            "(Patta mutation/transfer may be pending)."
                        ),
                    )
                )
            elif config.COMP_NEEDS_REVIEW in {buyer_cmp["status"], seller_cmp["status"]}:
                rows.append(
                    _make_comparison_row(
                        field_name="Owner Name (Patta vs Sale Deed)",
                        documents_compared=list(vals.keys()),
                        values_by_document=vals,
                        status=config.COMP_NEEDS_REVIEW,
                        explanation="Partial name similarity between Patta owner and Sale Deed parties; manual verification needed.",
                    )
                )
            else:
                rows.append(
                    _make_comparison_row(
                        field_name="Owner Name (Patta vs Sale Deed)",
                        documents_compared=list(vals.keys()),
                        values_by_document=vals,
                        status=config.COMP_CONFLICT,
                        explanation="Patta owner name does not match either the Buyer or Seller in the Sale Deed.",
                    )
                )

    # 2. Title Chain: Sale Deed Seller vs Parent Document Previous Owner
    if sale_deeds and parents:
        sd = sale_deeds[0]
        par = parents[0]
        sd_seller = _get_field_val(sd, "seller_name")
        par_owner = _get_field_val(par, "previous_owner_name")
        vals = {
            _doc_label(sd): f"Seller: {sd_seller or '[Not Found]'}",
            _doc_label(par): f"Previous Owner: {par_owner or '[Not Found]'}",
        }
        if not sd_seller or not par_owner:
            rows.append(
                _make_comparison_row(
                    field_name="Title Chain (Seller vs Parent Owner)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_MISSING,
                    explanation="Seller or Parent Document previous owner name is missing.",
                )
            )
        else:
            cmp_res = normalizer.compare_name_lists([sd_seller], [par_owner])
            rows.append(
                _make_comparison_row(
                    field_name="Title Chain (Seller vs Parent Owner)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=cmp_res["status"],
                    explanation=(
                        f"{cmp_res['reason']} (Checks whether Sale Deed Seller aligns with Parent Document holder.)"
                    ),
                )
            )

    # 3. EC Parties vs Sale Deed / Parent Document Parties
    if ecs and (sale_deeds or parents):
        ec = ecs[0]
        ec_parties_raw = _get_field_val(ec, "parties_names")
        ec_party_list = normalizer.split_party_names(ec_parties_raw)
        deed_parties: list[str] = []
        vals = {_doc_label(ec): ec_parties_raw or "[Not Found]"}
        for sd in sale_deeds:
            s = _get_field_val(sd, "seller_name")
            b = _get_field_val(sd, "buyer_name")
            if s:
                deed_parties.append(s)
            if b:
                deed_parties.append(b)
            vals[_doc_label(sd)] = f"Seller: {s or '-'} | Buyer: {b or '-'}"
        for par in parents:
            po = _get_field_val(par, "previous_owner_name")
            if po:
                deed_parties.append(po)
            vals[_doc_label(par)] = f"Owner: {po or '-'}"

        if not ec_party_list or not deed_parties:
            rows.append(
                _make_comparison_row(
                    field_name="Party Names (EC vs Deeds)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_CANNOT_COMPARE,
                    explanation="Party names are insufficient in EC or Deeds to cross-check.",
                )
            )
        else:
            cmp_res = normalizer.compare_name_lists(ec_party_list, deed_parties)
            rows.append(
                _make_comparison_row(
                    field_name="Party Names (EC vs Deeds)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=cmp_res["status"],
                    explanation=f"EC party comparison against deed parties: {cmp_res['reason']}",
                )
            )

    gpas = [d for d in docs if d.get("document_type") == config.DOC_TYPE_GPA]

    # 4. GPA Principal / Attorney vs Sale Deed Seller / Buyer
    if gpas and sale_deeds:
        gpa = gpas[0]
        sd = sale_deeds[0]
        prin = _get_field_val(gpa, "principal_name")
        att = _get_field_val(gpa, "attorney_name")
        sd_seller = _get_field_val(sd, "seller_name")
        sd_buyer = _get_field_val(sd, "buyer_name")
        vals = {
            _doc_label(gpa): f"Principal: {prin or '-'} | Attorney: {att or '-'}",
            _doc_label(sd): f"Seller: {sd_seller or '-'} | Buyer: {sd_buyer or '-'}",
        }
        gpa_names = [n for n in [prin, att] if n]
        sd_names = [n for n in [sd_seller, sd_buyer] if n]
        if not gpa_names or not sd_names:
            rows.append(
                _make_comparison_row(
                    field_name="Party Names (GPA vs Sale Deed)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_CANNOT_COMPARE,
                    explanation="Principal/Attorney or Seller/Buyer names insufficient to compare.",
                )
            )
        else:
            cmp_res = normalizer.compare_name_lists(gpa_names, sd_names)
            rows.append(
                _make_comparison_row(
                    field_name="Party Names (GPA vs Sale Deed)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=cmp_res["status"],
                    explanation=f"GPA party alignment with Sale Deed: {cmp_res['reason']}",
                )
            )

    return rows


def _compare_doc_numbers_and_approvals(
    docs: list[dict[str, Any]],
    raw_texts_by_filename: dict[str, str],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    ecs = [d for d in docs if d.get("document_type") == config.DOC_TYPE_EC]
    sale_deeds = [d for d in docs if d.get("document_type") == config.DOC_TYPE_SALE_DEED]
    parents = [d for d in docs if d.get("document_type") == config.DOC_TYPE_PARENT]

    # Document Number cross-check: Sale Deed / Parent Doc number referenced in EC
    if ecs and (sale_deeds or parents):
        ec = ecs[0]
        ec_text = raw_texts_by_filename.get(ec["filename"], "")
        ec_ref = _get_field_val(ec, "ec_reference_number")
        vals = {_doc_label(ec): f"EC Ref: {ec_ref or '[Not Found]'}"}
        matched_refs = []
        missing_refs = []
        for deed in sale_deeds + parents:
            dno = _get_field_val(deed, "document_number")
            vals[_doc_label(deed)] = dno or "[Not Found]"
            if dno:
                norm_dno = normalizer.normalize_doc_number(dno) or ""
                norm_ec_text = re.sub(r"\s+", "", ec_text.upper()).replace("-", "/")
                if norm_dno and norm_dno.replace(" ", "") in norm_ec_text:
                    matched_refs.append(f"{deed['filename']} ({dno})")
                else:
                    missing_refs.append(f"{deed['filename']} ({dno})")

        if not matched_refs and not missing_refs:
            rows.append(
                _make_comparison_row(
                    field_name="Document Number (EC Cross-Reference)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_MISSING,
                    explanation="Deed document numbers were not extracted for EC cross-reference.",
                )
            )
        elif matched_refs and not missing_refs:
            rows.append(
                _make_comparison_row(
                    field_name="Document Number (EC Cross-Reference)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_MATCH,
                    explanation=f"Deed document number(s) found referenced inside EC: {', '.join(matched_refs)}.",
                )
            )
        else:
            rows.append(
                _make_comparison_row(
                    field_name="Document Number (EC Cross-Reference)",
                    documents_compared=list(vals.keys()),
                    values_by_document=vals,
                    status=config.COMP_NEEDS_REVIEW,
                    explanation=(
                        "EC may cover a limited period or omits explicit deed number(s): "
                        f"{', '.join(missing_refs)}. Verify EC search period against SRO records."
                    ),
                )
            )

    # Approval Number & Approving Authority across approvals / deeds
    approvals = [
        d
        for d in docs
        if d.get("document_type") in {config.DOC_TYPE_DTCP, config.DOC_TYPE_BUILDING}
    ]
    if approvals:
        app_vals = {_doc_label(a): _get_field_val(a, "approval_number") or "[Not Found]" for a in approvals}
        auth_vals = {
            _doc_label(a): _get_field_val(a, "approving_authority") or "[Not Found]" for a in approvals
        }
        # Also check if any Sale Deed/Parent Doc mentions an approval number
        for deed in sale_deeds + parents:
            txt = raw_texts_by_filename.get(deed["filename"], "")
            m = re.search(
                r"(?:DTCP|CMDA|LP|PP|Approval|Permit)\s*(?:No\.?|Number)?\s*[:\-]?\s*([A-Za-z0-9/\-]{4,30})",
                txt,
                flags=re.IGNORECASE,
            )
            if m and any(ch.isdigit() for ch in m.group(1)):
                app_vals[_doc_label(deed)] = m.group(1).strip()

        extracted_apps = {
            k: normalizer.normalize_doc_number(v)
            for k, v in app_vals.items()
            if not v.startswith("[")
        }
        if len(extracted_apps) >= 2:
            uniq = set(extracted_apps.values())
            rows.append(
                _make_comparison_row(
                    field_name="Approval Number",
                    documents_compared=list(app_vals.keys()),
                    values_by_document=app_vals,
                    status=config.COMP_MATCH if len(uniq) == 1 else config.COMP_CONFLICT,
                    explanation=(
                        "Approval numbers match across documents."
                        if len(uniq) == 1
                        else "Approval numbers differ between approval document and deed/other approval."
                    ),
                )
            )
        else:
            rows.append(
                _make_comparison_row(
                    field_name="Approval Number",
                    documents_compared=list(app_vals.keys()),
                    values_by_document=app_vals,
                    status=config.COMP_CANNOT_COMPARE,
                    explanation="Only one approval number available; no second reference to cross-compare.",
                )
            )

        extracted_auths = {
            k: re.sub(r"\s+", " ", v).strip().lower()
            for k, v in auth_vals.items()
            if not v.startswith("[")
        }
        if len(extracted_auths) >= 2:
            uniq_a = set(extracted_auths.values())
            rows.append(
                _make_comparison_row(
                    field_name="Approving Authority",
                    documents_compared=list(auth_vals.keys()),
                    values_by_document=auth_vals,
                    status=config.COMP_MATCH if len(uniq_a) == 1 else config.COMP_NEEDS_REVIEW,
                    explanation=(
                        "Approving authority matches."
                        if len(uniq_a) == 1
                        else "Multiple approving authorities listed (e.g., DTCP vs local body); review jurisdiction."
                    ),
                )
            )
        else:
            rows.append(
                _make_comparison_row(
                    field_name="Approving Authority",
                    documents_compared=list(auth_vals.keys()),
                    values_by_document=auth_vals,
                    status=config.COMP_CANNOT_COMPARE,
                    explanation="Only one approving authority extracted; cannot cross-compare.",
                )
            )

    return rows


def _compare_dates_and_chronology(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    date_records: list[tuple[str, str, str, dict[str, Any]]] = []
    values_by_doc: dict[str, str] = {}

    date_field_map = {
        config.DOC_TYPE_PARENT: ("registration_date", "Parent Registration Date"),
        config.DOC_TYPE_GPA: ("registration_date", "GPA Registration Date"),
        config.DOC_TYPE_DTCP: ("approval_date", "Layout Approval Date"),
        config.DOC_TYPE_SALE_DEED: ("registration_date", "Sale Deed Registration Date"),
        config.DOC_TYPE_EC: ("transaction_date", "EC Transaction Date"),
        config.DOC_TYPE_BUILDING: ("approval_date", "Building Approval Date"),
        config.DOC_TYPE_TAX: ("payment_date", "Tax Payment Date"),
    }

    for d in docs:
        dt_type = d.get("document_type", config.DOC_TYPE_UNKNOWN)
        if dt_type not in date_field_map:
            continue
        fkey, _ = date_field_map[dt_type]
        raw_date = _get_field_val(d, fkey)
        lbl = _doc_label(d)
        if not raw_date:
            values_by_doc[lbl] = "[Not Found]"
            continue
        # If multiple dates (e.g. EC transactions), take all valid ones and check latest/earliest
        first_part = raw_date.split(",")[0].strip()
        parsed = normalizer.normalize_date(first_part)
        values_by_doc[lbl] = f"{raw_date} ({parsed['iso'] or 'Invalid'})"
        date_records.append((dt_type, lbl, raw_date, parsed))

    # Registration / Transaction Dates validity check
    unusual = [r for r in date_records if not r[3]["is_valid"] or r[3]["is_unusual"]]
    if date_records:
        if unusual:
            reasons = "; ".join(f"{r[1]}: {r[3]['unusual_reason']}" for r in unusual)
            rows.append(
                _make_comparison_row(
                    field_name="Document & Transaction Dates",
                    documents_compared=list(values_by_doc.keys()),
                    values_by_document=values_by_doc,
                    status=config.COMP_CONFLICT,
                    explanation=f"Unusual or invalid date(s) detected: {reasons}",
                )
            )
        else:
            rows.append(
                _make_comparison_row(
                    field_name="Document & Transaction Dates",
                    documents_compared=list(values_by_doc.keys()),
                    values_by_document=values_by_doc,
                    status=config.COMP_MATCH if len(date_records) >= 2 else config.COMP_CANNOT_COMPARE,
                    explanation=(
                        "All extracted dates are valid calendar dates."
                        if len(date_records) >= 2
                        else "Only one document date available; cannot cross-compare."
                    ),
                )
            )

    # Chronological Order check: Parent <= Sale Deed, Layout Approval <= Sale Deed (when applicable)
    valid_by_type: dict[str, list[tuple[str, str]]] = {}
    for dt_type, lbl, _, parsed in date_records:
        if parsed["is_valid"] and parsed["iso"]:
            valid_by_type.setdefault(dt_type, []).append((lbl, parsed["iso"]))

    if len(date_records) < 2:
        rows.append(
            _make_comparison_row(
                field_name="Chronological Order of Documents",
                documents_compared=list(values_by_doc.keys()),
                values_by_document=values_by_doc or {"Session": "[Insufficient dates]"},
                status=config.COMP_CANNOT_COMPARE,
                explanation="At least two valid dated documents are required to verify chronological order.",
            )
        )
        return rows

    chrono_issues: list[str] = []
    if config.DOC_TYPE_PARENT in valid_by_type and config.DOC_TYPE_SALE_DEED in valid_by_type:
        par_lbl, par_iso = valid_by_type[config.DOC_TYPE_PARENT][0]
        sd_lbl, sd_iso = valid_by_type[config.DOC_TYPE_SALE_DEED][0]
        if par_iso > sd_iso:
            chrono_issues.append(
                f"Parent Document ({par_iso} in {par_lbl}) is dated AFTER Sale Deed ({sd_iso} in {sd_lbl})."
            )

    if config.DOC_TYPE_DTCP in valid_by_type and config.DOC_TYPE_SALE_DEED in valid_by_type:
        dtcp_lbl, dtcp_iso = valid_by_type[config.DOC_TYPE_DTCP][0]
        sd_lbl, sd_iso = valid_by_type[config.DOC_TYPE_SALE_DEED][0]
        if dtcp_iso > sd_iso:
            dtcp_doc = next((d for d in docs if _doc_label(d) == dtcp_lbl), {})
            dtcp_app_no = (_get_field_val(dtcp_doc, "approval_number") or "").upper()
            # Regularisation applications/orders naturally occur after an earlier unapproved plot sale
            if "WFFLOGR" in dtcp_app_no or "REG" in dtcp_app_no:
                chrono_issues.append(
                    f"DTCP Regularisation ({dtcp_iso} in {dtcp_lbl}) is dated AFTER Sale Deed ({sd_iso} in {sd_lbl}); "
                    "verify that final regularisation order was issued."
                )
            else:
                chrono_issues.append(
                    f"DTCP/CMDA Approval ({dtcp_iso} in {dtcp_lbl}) is dated AFTER Sale Deed ({sd_iso} in {sd_lbl})."
                )

    if config.DOC_TYPE_SALE_DEED in valid_by_type and config.DOC_TYPE_EC in valid_by_type:
        sd_lbl, sd_iso = valid_by_type[config.DOC_TYPE_SALE_DEED][0]
        ec_lbl, ec_iso = valid_by_type[config.DOC_TYPE_EC][0]
        if ec_iso < sd_iso:
            chrono_issues.append(
                f"EC latest extracted transaction date ({ec_iso}) precedes Sale Deed date ({sd_iso}); "
                "confirm whether EC covers transactions up to Sale Deed date."
            )

    if chrono_issues:
        # Distinguish hard parent > sale deed conflict vs EC coverage / regularisation review
        has_hard = any(
            "Parent Document" in c or "DTCP/CMDA Approval" in c for c in chrono_issues
        )
        rows.append(
            _make_comparison_row(
                field_name="Chronological Order of Documents",
                documents_compared=list(values_by_doc.keys()),
                values_by_document=values_by_doc,
                status=config.COMP_CONFLICT if has_hard else config.COMP_NEEDS_REVIEW,
                explanation=" ".join(chrono_issues),
            )
        )
    else:
        rows.append(
            _make_comparison_row(
                field_name="Chronological Order of Documents",
                documents_compared=list(values_by_doc.keys()),
                values_by_document=values_by_doc,
                status=config.COMP_MATCH,
                explanation="Document dates follow a logical chronological sequence (Parent/Approval <= Sale Deed <= EC).",
            )
        )

    return rows


def run_cross_document_comparison(
    extracted_documents: list[dict[str, Any]],
    raw_texts_by_filename: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Compare all applicable fields across classified documents in a property session."""
    texts = raw_texts_by_filename or {}
    supported_docs = [
        d
        for d in extracted_documents
        if d.get("document_type") not in {config.DOC_TYPE_UNKNOWN, None}
    ]

    if not supported_docs:
        return [
            _make_comparison_row(
                field_name="Cross-Document Comparison",
                documents_compared=[],
                values_by_document={},
                status=config.COMP_CANNOT_COMPARE,
                explanation="No supported property documents were classified for comparison.",
            )
        ]

    results: list[dict[str, Any]] = []
    results.append(_compare_survey_numbers(supported_docs))
    results.append(_compare_subdivisions(supported_docs))
    results.append(_compare_location_field(supported_docs, "village", "Village"))
    results.append(_compare_location_field(supported_docs, "taluk", "Taluk"))
    results.append(_compare_location_field(supported_docs, "district", "District"))
    results.append(_compare_property_description(supported_docs))
    results.append(_compare_land_area(supported_docs))
    results.extend(_compare_owner_and_party_names(supported_docs))
    results.extend(_compare_doc_numbers_and_approvals(supported_docs, texts))
    results.extend(_compare_dates_and_chronology(supported_docs))
    return results
