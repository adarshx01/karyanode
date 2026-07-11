"""
KARYA Node — Data Validator
Validates extracted case data for completeness, conflicts, and duplicates.
"""
import re
from typing import Any
from db.database import db_fetchall


REQUIRED_FIELDS = ["applicant_name", "applicant_id", "category", "damage_type"]
RECOMMENDED_FIELDS = ["address", "district", "state", "phone", "date_of_incident"]
VALID_CATEGORIES = {"flood", "earthquake", "fire", "drought", "cyclone", "landslide", "other"}


class DataValidator:

    async def validate(self, data: dict) -> dict:
        errors = []
        warnings = []
        conflict_details = None
        duplicate_of = None

        # 1. Required field check
        for field in REQUIRED_FIELDS:
            if not data.get(field):
                errors.append(f"Missing required field: {field}")

        # 2. Recommended field check
        for field in RECOMMENDED_FIELDS:
            if not data.get(field):
                warnings.append(f"Missing recommended field: {field}")

        # 3. Category validation
        category = str(data.get("category", "")).lower().strip()
        if category and category not in VALID_CATEGORIES:
            errors.append(f"Invalid category '{category}'. Valid: {', '.join(VALID_CATEGORIES)}")

        # 4. Phone validation
        phone = str(data.get("phone", "")).strip()
        if phone and not re.match(r"^\d{10}$", phone):
            errors.append(f"Invalid phone number format: {phone}")

        # 5. Pincode validation
        pincode = str(data.get("pincode", "")).strip()
        if pincode and not re.match(r"^\d{6}$", pincode):
            warnings.append(f"Invalid pincode: {pincode}")

        # 6. Amount validation
        amount = data.get("amount_requested")
        if amount:
            try:
                amt = float(str(amount).replace(",", ""))
                if amt <= 0:
                    errors.append("Amount requested must be positive")
                elif amt > 5000000:  # 50 lakh cap
                    warnings.append(f"Unusually high amount: ₹{amount}")
            except ValueError:
                errors.append(f"Invalid amount format: {amount}")

        # 7. Conflict detection — same applicant with different district
        conflicts = await self._detect_conflicts(data)
        has_conflicts = len(conflicts) > 0
        if has_conflicts:
            conflict_details = "; ".join(conflicts)

        # 8. Duplicate detection — same applicant_id already exists
        dup = await self._detect_duplicate(data.get("applicant_id"))
        if dup:
            duplicate_of = dup

        return {
            "valid": len(errors) == 0 and not has_conflicts and not duplicate_of,
            "errors": errors,
            "warnings": warnings,
            "has_conflicts": has_conflicts,
            "conflict_details": conflict_details,
            "is_duplicate": duplicate_of is not None,
            "duplicate_of": duplicate_of,
            "completeness_score": self._completeness_score(data)
        }

    async def _detect_conflicts(self, data: dict) -> list[str]:
        """Detect conflicting records for the same applicant."""
        conflicts = []
        aid = data.get("applicant_id")
        if not aid:
            return conflicts

        existing = await db_fetchall(
            "SELECT data FROM cases WHERE applicant_id=? AND status NOT IN ('failed')",
            (aid,)
        )
        import json
        for row in existing:
            try:
                existing_data = json.loads(row.get("data") or "{}")
                if existing_data.get("district") and data.get("district"):
                    if existing_data["district"].lower() != data["district"].lower():
                        conflicts.append(
                            f"District mismatch: existing='{existing_data['district']}', new='{data['district']}'"
                        )
                if existing_data.get("category") and data.get("category"):
                    if existing_data["category"].lower() != data["category"].lower():
                        conflicts.append(
                            f"Category mismatch: existing='{existing_data['category']}', new='{data['category']}'"
                        )
            except Exception:
                pass
        return conflicts

    async def _detect_duplicate(self, applicant_id: str) -> str | None:
        """Check if this applicant_id already has a completed/processing case."""
        if not applicant_id:
            return None
        rows = await db_fetchall(
            "SELECT id FROM cases WHERE applicant_id=? AND status IN ('completed', 'processing')",
            (applicant_id,)
        )
        return rows[0]["id"] if rows else None

    def _completeness_score(self, data: dict) -> float:
        """0.0–1.0 score based on filled fields."""
        all_fields = REQUIRED_FIELDS + RECOMMENDED_FIELDS
        filled = sum(1 for f in all_fields if data.get(f))
        return round(filled / len(all_fields), 2)
