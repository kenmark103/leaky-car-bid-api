from pydantic import BaseModel, Field

TARGET_FIELDS = {
    "chassis_number", "registration_number", "make", "model", "year_of_manufacture", "valuation_amount",
    "reserve_amount", "colour", "body_type", "mileage_km", "runs", "sale_reason", "consignor_reference",
}


class ImportMappingRequest(BaseModel):
    column_mapping: dict[str, str]
    defaults: dict | None = None

    def validate_fields(self):
        unknown = set(self.column_mapping) - TARGET_FIELDS
        if unknown:
            raise ValueError(f"Unknown target fields: {sorted(unknown)}")
