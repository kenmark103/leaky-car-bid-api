import csv
import io
import json
import re
import zipfile
from datetime import date
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree

from app.core.deps import TxHandle
from app.core.errors import DomainError
from app.core.ids import is_uuid, new_uuid
from app.core.pagination import PageParams
from app.modules.documents import service as documents_service
from app.modules.imports import repo
from app.modules.imports.schemas import TARGET_FIELDS
from app.modules.listings import schemas as listing_schemas
from app.modules.listings import service as listings_service

SALE_REASONS = {"repossession", "insurance_write_off", "disposal"}
RUNS = {"starts_drives", "starts_not_drives", "no_start", "not_tested"}
PRIVATE_COLUMN_NAMES = {
    "national_id", "passport", "phone", "email", "bank_account", "bank_account_number",
    "id_number", "tax_number", "pin", "private_notes", "storage_key", "document_url",
}


def _safe_header(value: str) -> str:
    return re.sub(r"\s+", " ", str(value).replace("\ufeff", "").strip())


def _strip_private_columns(row: dict[str, str]) -> dict[str, str]:
    return {
        key: value for key, value in row.items()
        if key.lower().replace(" ", "_") not in PRIVATE_COLUMN_NAMES
    }


def _parse_xlsx(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """Read the first worksheet using the stdlib; no spreadsheet runtime is needed."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            shared: list[str] = []
            if "xl/sharedStrings.xml" in archive.namelist():
                root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
                for item in root.findall("x:si", ns):
                    shared.append("".join(item.itertext()))
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
            rel_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
            rel_map = {rel.attrib["Id"]: rel.attrib["Target"] for rel in rels.findall(f"{{{rel_ns}}}Relationship")}
            main_ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
            first = workbook.find(f"{{{main_ns}}}sheets/{{{main_ns}}}sheet")
            if first is None:
                raise ValueError("XLSX file has no worksheets")
            target = rel_map[first.attrib["{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"]]
            sheet_name = "xl/" + target.lstrip("/")
            root = ElementTree.fromstring(archive.read(sheet_name))
    except (KeyError, OSError, ValueError, ElementTree.ParseError, zipfile.BadZipFile) as exc:
        raise DomainError(422, "invalid_value", f"XLSX could not be parsed: {exc}")

    ns = {"x": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    table: list[list[str]] = []
    for row in root.findall(".//x:sheetData/x:row", ns):
        values: list[str] = []
        for cell in row.findall("x:c", ns):
            ref = cell.attrib.get("r", "A1")
            match = re.search(r"[A-Z]+", ref)
            column = 0
            for char in match.group(0) if match else "A":
                column = column * 26 + ord(char) - 64
            while len(values) < column:
                values.append("")
            value = cell.find("x:v", ns)
            text_value = "" if value is None else (value.text or "")
            if cell.attrib.get("t") == "inlineStr":
                text_node = cell.find("x:is/x:t", ns)
                text_value = "" if text_node is None else (text_node.text or "")
            if cell.attrib.get("t") == "s" and text_value.isdigit():
                index = int(text_value)
                text_value = shared[index] if index < len(shared) else ""
            values[column - 1] = text_value
        if any(value.strip() for value in values):
            table.append(values)
    if not table or not any(value.strip() for value in table[0]):
        raise DomainError(422, "invalid_value", "XLSX file has no header row")
    headers = [_safe_header(value) for value in table[0]]
    rows = [_strip_private_columns({headers[i]: (values[i] if i < len(values) else "").strip() for i in range(len(headers))}) for values in table[1:]]
    return headers, [row for row in rows if any(row.values())]


def _parse_upload(data: bytes, filename: str, mime_type: str) -> tuple[list[str], list[dict[str, str]]]:
    is_xlsx = filename.lower().endswith((".xlsx", ".xlsm")) or "spreadsheetml" in mime_type
    if is_xlsx:
        return _parse_xlsx(data)
    try:
        text_data = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise DomainError(422, "invalid_value", "CSV file must be UTF-8 encoded")
    try:
        reader = csv.DictReader(io.StringIO(text_data))
        raw_headers = reader.fieldnames or []
        headers = [_safe_header(h) for h in raw_headers if h is not None and _safe_header(h)]
        if not headers:
            raise DomainError(422, "invalid_value", "CSV file has no header row")
        rows = []
        for raw in reader:
            if raw is None:
                continue
            cleaned = {}
            for key, value in raw.items():
                if key is None:
                    continue
                cleaned[_safe_header(key)] = (value or "").strip()
            cleaned = _strip_private_columns(cleaned)
            if any(cleaned.values()):
                rows.append(cleaned)
        return headers, rows
    except csv.Error as exc:
        raise DomainError(422, "invalid_value", f"CSV could not be parsed: {exc}")


def _parse_json_field(value: str | None, name: str):
    if value is None or value == "":
        return None
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (ValueError, TypeError):
        raise DomainError(422, "invalid_value", f"{name} must contain valid JSON")


def _validate_mapping(mapping: dict, headers: list[str] | None = None) -> dict:
    if not isinstance(mapping, dict):
        raise DomainError(422, "invalid_value", "column_mapping must be an object of target field to CSV column")
    cleaned: dict[str, str] = {}
    for target, source in mapping.items():
        if target not in TARGET_FIELDS:
            raise DomainError(422, "invalid_value", f"Unknown target field: {target}")
        if not isinstance(source, str) or not source.strip():
            raise DomainError(422, "invalid_value", f"Column for {target} must be a column name")
        cleaned[target] = source.strip()
    if headers is not None:
        unknown_cols = sorted(set(cleaned.values()) - set(headers))
        if unknown_cols:
            raise DomainError(422, "invalid_value", "column_mapping refers to columns not in the CSV", {"columns": unknown_cols})
    return cleaned


def _validate_defaults(defaults, *, require_yard: bool = True) -> dict:
    if defaults is None:
        defaults = {}
    if not isinstance(defaults, dict):
        raise DomainError(422, "invalid_value", "defaults must be an object")
    defaults = dict(defaults)
    if require_yard:
        yard_id = defaults.get("yard_id")
        if not yard_id or not isinstance(yard_id, str) or not is_uuid(yard_id):
            raise DomainError(422, "validation_failed", "defaults.yard_id is required", {"errors": [{"field": "defaults.yard_id", "message": "A valid yard_id is required"}]})
    if defaults.get("yard_id") is not None and not is_uuid(str(defaults["yard_id"])):
        raise DomainError(422, "invalid_value", "defaults.yard_id must be a UUID")
    if defaults.get("planned_auction_id") is not None and not is_uuid(str(defaults["planned_auction_id"])):
        raise DomainError(422, "invalid_value", "defaults.planned_auction_id must be a UUID")
    return defaults


def _auto_mapping(headers: list[str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    lower_headers = {h.lower(): h for h in headers}
    for target in TARGET_FIELDS:
        if target in lower_headers:
            mapping[target] = lower_headers[target]
    return mapping


async def _detail(handle: TxHandle, batch_id: str) -> dict:
    batch = await repo.get_batch(handle, batch_id)
    if batch is None:
        raise DomainError(404, "not_found", "Import batch not found")
    return batch


async def create_batch(
    handle: TxHandle,
    *,
    consignor_id: str,
    planned_auction_id: str | None,
    defaults_raw: str | None,
    column_mapping_raw: str | None,
    data: bytes,
    filename: str,
    mime_type: str,
) -> dict:
    if not is_uuid(consignor_id):
        raise DomainError(422, "invalid_value", "consignor_id must be a UUID")
    consignor_status = await repo.consignor_status(handle, consignor_id)
    if consignor_status is None:
        raise DomainError(422, "invalid_reference", "Consignor does not exist")
    if consignor_status != "active":
        raise DomainError(422, "invalid_value", "Consignor is not active")
    if planned_auction_id is not None and planned_auction_id != "":
        if not is_uuid(planned_auction_id):
            raise DomainError(422, "invalid_value", "planned_auction_id must be a UUID")
        if not await repo.auction_exists(handle, planned_auction_id):
            raise DomainError(422, "invalid_reference", "Planned auction does not exist")
    else:
        planned_auction_id = None

    defaults = _validate_defaults(_parse_json_field(defaults_raw, "defaults"))
    if not await repo.yard_active(handle, defaults["yard_id"]):
        raise DomainError(422, "invalid_value", "defaults.yard_id must be an active yard")
    if defaults.get("planned_auction_id") and not await repo.auction_exists(handle, str(defaults["planned_auction_id"])):
        raise DomainError(422, "invalid_reference", "Planned auction does not exist")

    if not data:
        raise DomainError(422, "invalid_value", "Uploaded file is empty")
    headers, rows = _parse_upload(data, filename, mime_type)
    if not rows:
        raise DomainError(422, "invalid_value", "Spreadsheet has no data rows")

    mapping_raw = _parse_json_field(column_mapping_raw, "column_mapping")
    if mapping_raw is None:
        mapping = _auto_mapping(headers)
    else:
        mapping = _validate_mapping(mapping_raw, headers)

    batch_id = new_uuid()
    doc = await documents_service.upload_document(
        handle,
        owner_type="import_batch",
        owner_id=batch_id,
        kind="spreadsheet",
        visibility="staff",
        data=data,
        filename=filename or "import.csv",
        mime_type=mime_type or "text/csv",
        supersedes_id=None,
    )
    batch = await repo.insert_batch(handle, {
        "id": batch_id,
        "consignor_id": consignor_id,
        "file_document_id": str(doc["id"]),
        "planned_auction_id": planned_auction_id or defaults.get("planned_auction_id"),
        "column_mapping": mapping,
        "defaults": defaults,
        "rows_total": len(rows),
    })
    await repo.insert_rows(handle, batch_id, [
        {"row_number": idx, "raw": raw, "status": "ready"} for idx, raw in enumerate(rows, start=2)
    ])
    detail = await _detail(handle, batch_id)
    detail["rows_total"] = len(rows)
    return detail


async def list_batches(handle: TxHandle, page: PageParams, status: str | None, consignor_id: str | None) -> dict:
    if consignor_id and not is_uuid(consignor_id):
        raise DomainError(422, "invalid_value", "consignor_id must be a UUID")
    return await repo.list_batches(handle, page, status, consignor_id)


async def get_batch(handle: TxHandle, batch_id: str) -> dict:
    if not is_uuid(batch_id):
        raise DomainError(404, "not_found", "Import batch not found")
    batch = await _detail(handle, batch_id)
    batch["rows"] = await repo.get_batch_rows(handle, batch_id)
    return batch


async def list_rows(handle: TxHandle, batch_id: str, page: PageParams, status: str | None) -> dict:
    if not is_uuid(batch_id) or await repo.get_batch(handle, batch_id) is None:
        raise DomainError(404, "not_found", "Import batch not found")
    return await repo.list_rows(handle, batch_id, page, status)


async def update_mapping(handle: TxHandle, batch_id: str, payload) -> dict:
    if not is_uuid(batch_id):
        raise DomainError(404, "not_found", "Import batch not found")
    batch = await repo.get_batch_for_update(handle, batch_id)
    if batch is None:
        raise DomainError(404, "not_found", "Import batch not found")
    if batch["status"] not in ("mapping", "checked"):
        raise DomainError(409, "invalid_state", "Mapping can only be changed before the batch is imported or abandoned")
    try:
        payload.validate_fields()
    except ValueError as exc:
        raise DomainError(422, "invalid_value", str(exc))
    rows = await repo.get_batch_rows(handle, batch_id)
    headers: list[str] = []
    if rows:
        headers = list((rows[0]["raw"] or {}).keys())
    mapping = _validate_mapping(payload.column_mapping, headers)
    defaults = batch["defaults"] if payload.defaults is None else payload.defaults
    defaults = _validate_defaults(defaults)
    if not await repo.yard_active(handle, defaults["yard_id"]):
        raise DomainError(422, "invalid_value", "defaults.yard_id must be an active yard")
    if defaults.get("planned_auction_id") and not await repo.auction_exists(handle, str(defaults["planned_auction_id"])):
        raise DomainError(422, "invalid_reference", "Planned auction does not exist")
    await repo.reset_rows(handle, batch_id)
    updated = await repo.update_batch_mapping(handle, batch_id, mapping, defaults)
    if updated is None:
        raise DomainError(409, "invalid_state", "Batch could not be updated")
    return await _detail(handle, batch_id)


def _value_for(raw: dict, mapping: dict, defaults: dict, field: str) -> str | None:
    source = mapping.get(field)
    if source is not None and source in raw:
        value = raw.get(source)
        if value is not None and str(value).strip() != "":
            return str(value).strip()
    fallback = defaults.get(field)
    if fallback is not None and str(fallback).strip() != "":
        return str(fallback).strip()
    return None


def _parse_decimal(value: str | None):
    if value is None:
        return None
    try:
        number = Decimal(value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return "invalid"
    if not number.is_finite() or number < 0:
        return "invalid"
    return number


def _parse_int(value: str | None):
    if value is None:
        return None
    try:
        number = Decimal(value.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return "invalid"
    if not number.is_finite() or number != int(number):
        return "invalid"
    return int(number)


def _evaluate_row(raw: dict, mapping: dict, defaults: dict, makes: dict[str, int], models: dict[tuple[int, str], int]) -> tuple[dict, list[dict]]:
    errors: list[dict] = []
    values: dict = {}

    chassis = _value_for(raw, mapping, defaults, "chassis_number")
    if not chassis:
        errors.append({"field": "chassis_number", "message": "Chassis number is required"})
        chassis = None
    else:
        chassis = chassis.upper()
        if len(chassis) > 64:
            errors.append({"field": "chassis_number", "message": "Chassis number is too long"})
    values["chassis_number"] = chassis

    registration = _value_for(raw, mapping, defaults, "registration_number")
    if registration is not None and len(registration) > 32:
        errors.append({"field": "registration_number", "message": "Registration number is too long"})
    values["registration_number"] = registration

    make_name = _value_for(raw, mapping, defaults, "make")
    make_id = None
    if not make_name:
        errors.append({"field": "make", "message": "Make is required"})
    else:
        make_id = makes.get(make_name.lower())
        if make_id is None:
            errors.append({"field": "make", "message": f"Unknown make: {make_name}"})
    values["make_id"] = make_id

    model_name = _value_for(raw, mapping, defaults, "model")
    model_id = None
    if not model_name:
        errors.append({"field": "model", "message": "Model is required"})
    elif make_id is not None:
        model_id = models.get((make_id, model_name.lower()))
        if model_id is None:
            errors.append({"field": "model", "message": f"Unknown model for {make_name}: {model_name}"})
    elif not any(m_name == model_name.lower() for (_, m_name) in models):
        errors.append({"field": "model", "message": f"Unknown model: {model_name}"})
    values["model_id"] = model_id

    year = _parse_int(_value_for(raw, mapping, defaults, "year_of_manufacture"))
    if year == "invalid":
        errors.append({"field": "year_of_manufacture", "message": "Year of manufacture must be a whole number"})
        year = None
    elif year is not None and not (1900 <= year <= date.today().year + 1):
        errors.append({"field": "year_of_manufacture", "message": "Year of manufacture is out of range"})
        year = None
    values["year_of_manufacture"] = year

    valuation = _parse_decimal(_value_for(raw, mapping, defaults, "valuation_amount"))
    if valuation == "invalid":
        errors.append({"field": "valuation_amount", "message": "Valuation amount must be a number of zero or more"})
        valuation = None
    values["valuation_amount"] = valuation

    reserve = _parse_decimal(_value_for(raw, mapping, defaults, "reserve_amount"))
    if reserve == "invalid":
        errors.append({"field": "reserve_amount", "message": "Reserve amount must be a number of zero or more"})
        reserve = None
    values["reserve_amount"] = reserve

    mileage = _parse_int(_value_for(raw, mapping, defaults, "mileage_km"))
    if mileage == "invalid":
        errors.append({"field": "mileage_km", "message": "Mileage must be a whole number of zero or more"})
        mileage = None
    elif mileage is not None and mileage < 0:
        errors.append({"field": "mileage_km", "message": "Mileage must be zero or more"})
        mileage = None
    values["mileage_km"] = mileage

    sale_reason = _value_for(raw, mapping, defaults, "sale_reason")
    if sale_reason is not None:
        sale_reason = sale_reason.lower()
        if sale_reason not in SALE_REASONS:
            errors.append({"field": "sale_reason", "message": "Sale reason must be repossession, insurance_write_off or disposal"})
            sale_reason = None
    values["sale_reason"] = sale_reason

    runs = _value_for(raw, mapping, defaults, "runs")
    if runs is not None:
        runs = runs.lower()
        if runs not in RUNS:
            errors.append({"field": "runs", "message": "Running condition is not recognised"})
            runs = None
    values["runs"] = runs

    colour = _value_for(raw, mapping, defaults, "colour")
    if colour is not None and len(colour) > 60:
        errors.append({"field": "colour", "message": "Colour is too long"})
    values["colour"] = colour

    body_type = _value_for(raw, mapping, defaults, "body_type")
    if body_type is not None and len(body_type) > 60:
        errors.append({"field": "body_type", "message": "Body type is too long"})
    values["body_type"] = body_type

    consignor_reference = _value_for(raw, mapping, defaults, "consignor_reference")
    if consignor_reference is not None and len(consignor_reference) > 120:
        errors.append({"field": "consignor_reference", "message": "Consignor reference is too long"})
    values["consignor_reference"] = consignor_reference

    return values, errors


async def check_batch(handle: TxHandle, batch_id: str) -> dict:
    if not is_uuid(batch_id):
        raise DomainError(404, "not_found", "Import batch not found")
    batch = await repo.get_batch_for_update(handle, batch_id)
    if batch is None:
        raise DomainError(404, "not_found", "Import batch not found")
    if batch["status"] not in ("mapping", "checked"):
        raise DomainError(409, "invalid_state", "Only a batch in mapping or checked status can be checked")
    defaults = _validate_defaults(batch["defaults"])
    if not await repo.yard_active(handle, defaults["yard_id"]):
        raise DomainError(422, "invalid_value", "defaults.yard_id must be an active yard")
    if not await repo.consignor_status(handle, str(batch["consignor_id"])) == "active":
        raise DomainError(422, "invalid_value", "Consignor is not active")
    rows = await repo.get_batch_rows(handle, batch_id)
    headers = list((rows[0]["raw"] or {}).keys()) if rows else []
    mapping = _validate_mapping(batch["column_mapping"] or {}, headers)
    makes = await repo.all_makes(handle)
    models = await repo.all_models(handle)

    counts = {"rows_total": len(rows), "rows_ready": 0, "rows_error": 0, "rows_duplicate": 0}
    seen_chassis: dict[str, int] = {}
    for row in rows:
        if row["status"] in ("imported", "skipped"):
            counts["rows_total"] -= 1
            continue
        values, errors = _evaluate_row(row["raw"] or {}, mapping, defaults, makes, models)
        chassis = values.get("chassis_number")
        status = "ready"
        duplicate_of = None
        if errors:
            status = "error"
        elif chassis:
            existing = await repo.find_vehicle_by_chassis(handle, chassis)
            if existing is not None:
                status = "duplicate"
                duplicate_of = str(existing["listing_id"]) if existing.get("listing_id") else None
                errors = [{"field": "chassis_number", "message": "A vehicle with this chassis number already exists"}]
            elif chassis in seen_chassis:
                status = "duplicate"
                errors = [{"field": "chassis_number", "message": f"Duplicate chassis number in this batch (first seen on row {seen_chassis[chassis]})"}]
            else:
                seen_chassis[chassis] = row["row_number"]
        await repo.update_row_check(handle, str(row["id"]), status, errors or None, duplicate_of)
        if status == "ready":
            counts["rows_ready"] += 1
        elif status == "duplicate":
            counts["rows_duplicate"] += 1
        else:
            counts["rows_error"] += 1
    updated = await repo.update_batch_counts(handle, batch_id, counts, "checked")
    if updated is None:
        raise DomainError(409, "invalid_state", "Batch could not be checked")
    detail = await _detail(handle, batch_id)
    detail["rows"] = await repo.get_batch_rows(handle, batch_id)
    return detail


async def commit_batch(handle: TxHandle, batch_id: str) -> dict:
    if not is_uuid(batch_id):
        raise DomainError(404, "not_found", "Import batch not found")
    batch = await repo.get_batch_for_update(handle, batch_id)
    if batch is None:
        raise DomainError(404, "not_found", "Import batch not found")
    if batch["status"] == "imported":
        detail = await _detail(handle, batch_id)
        detail["imported_listings"] = [
            {"row_id": str(row["id"]), "row_number": row["row_number"], "listing_id": str(row["listing_id"])}
            for row in await repo.get_batch_rows(handle, batch_id) if row.get("listing_id")
        ]
        return detail
    if batch["status"] != "checked":
        raise DomainError(409, "invalid_state", "A batch must be checked before it can be imported")
    if await repo.consignor_status(handle, str(batch["consignor_id"])) != "active":
        raise DomainError(422, "invalid_value", "Consignor is not active")
    defaults = batch["defaults"] or {}
    if not await repo.yard_active(handle, defaults.get("yard_id", "")):
        raise DomainError(422, "invalid_value", "defaults.yard_id must be an active yard")
    planned_auction_id = batch["planned_auction_id"] or defaults.get("planned_auction_id")
    if planned_auction_id and not await repo.auction_exists(handle, str(planned_auction_id)):
        raise DomainError(422, "invalid_reference", "Planned auction does not exist")
    rows = await repo.get_batch_rows(handle, batch_id)
    headers = list((rows[0]["raw"] or {}).keys()) if rows else []
    mapping = _validate_mapping(batch["column_mapping"] or {}, headers)
    makes = await repo.all_makes(handle)
    models = await repo.all_models(handle)
    imported: list[dict] = []
    now_duplicates = 0
    for row in rows:
        if row["status"] != "ready":
            continue
        values, errors = _evaluate_row(row["raw"] or {}, mapping, defaults, makes, models)
        if errors:
            await repo.update_row_check(handle, str(row["id"]), "error", errors, None)
            continue
        existing = await repo.find_vehicle_by_chassis(handle, values["chassis_number"])
        if existing is not None:
            dup_of = str(existing["listing_id"]) if existing.get("listing_id") else None
            await repo.update_row_check(
                handle,
                str(row["id"]),
                "duplicate",
                [{"field": "chassis_number", "message": "A vehicle with this chassis number already exists"}],
                dup_of,
            )
            now_duplicates += 1
            continue
        vehicle_id = await repo.insert_vehicle_for_import(handle, {
            "chassis_number": values["chassis_number"],
            "registration_number": values["registration_number"],
            "make_id": values["make_id"],
            "model_id": values["model_id"],
            "year_of_manufacture": values["year_of_manufacture"],
            "body_type": values["body_type"],
            "colour": values["colour"],
        })
        listing = await listings_service.create_listing(
            handle,
            listing_schemas.ListingCreate(
                vehicle_id=vehicle_id,
                consignor_id=str(batch["consignor_id"]),
                yard_id=str(defaults["yard_id"]),
                consignor_reference=values["consignor_reference"],
                planned_auction_id=str(planned_auction_id) if planned_auction_id else None,
                sale_reason=values["sale_reason"],
                runs=values["runs"],
                mileage_km=values["mileage_km"],
                valuation_amount=values["valuation_amount"],
                reserve_amount=values["reserve_amount"],
            ),
            f"import:{batch_id}:{row['id']}",
        )
        listing_id = str(listing["id"])
        await repo.link_listing_import_row(handle, listing_id, str(row["id"]))
        await repo.update_row_imported(handle, str(row["id"]), listing_id)
        imported.append({"row_id": str(row["id"]), "row_number": row["row_number"], "listing_id": listing_id, "vehicle_id": vehicle_id})
    updated = await repo.set_batch_imported(handle, batch_id, handle.ctx.actor_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Batch could not be marked imported")
    detail = await _detail(handle, batch_id)
    detail["imported_listings"] = imported
    if now_duplicates:
        detail["new_duplicates"] = now_duplicates
    return detail


async def abandon_batch(handle: TxHandle, batch_id: str) -> dict:
    if not is_uuid(batch_id):
        raise DomainError(404, "not_found", "Import batch not found")
    batch = await repo.get_batch_for_update(handle, batch_id)
    if batch is None:
        raise DomainError(404, "not_found", "Import batch not found")
    if batch["status"] not in ("mapping", "checked"):
        raise DomainError(409, "invalid_state", "Only a batch that has not been imported can be abandoned")
    updated = await repo.set_batch_abandoned(handle, batch_id)
    if updated is None:
        raise DomainError(409, "invalid_state", "Batch could not be abandoned")
    return await _detail(handle, batch_id)
