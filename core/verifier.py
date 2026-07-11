"""
KARYA Node — Independent Verifier
Separately checks whether each case was processed correctly.
Compares source documents with what was entered in the Windows app.
Detects unexpected changes and duplicate operations.
"""
import json
from typing import Any
from core.audit import audit
from core.agent import agent
from db.database import db_fetchone, db_execute


class IndependentVerifier:
    """
    Completely independent verification pass.
    Does NOT share state with the main processing workflow.
    """

    async def verify(
        self,
        source_data: dict,
        case_id: str,
        entered_data: dict = None
    ) -> dict:
        """
        Compare source data with what was entered in the application.
        Returns: {passed, discrepancies, confidence, recommendation}
        """
        await audit.observe("verifier", f"Starting verification for case {case_id}", case_id)

        # Get entered data from Windows app simulation if not provided
        if entered_data is None:
            entered_data = await self._get_entered_data(case_id)

        if not entered_data:
            return {
                "passed": False,
                "discrepancies": ["No entered data found to verify against"],
                "confidence": 0.0,
                "recommendation": "re_enter"
            }

        # Field-level comparison
        discrepancies = self._compare_fields(source_data, entered_data)

        # Check for unexpected fields (data that wasn't in source)
        unexpected = self._find_unexpected_fields(source_data, entered_data)

        # Use AI to assess semantic equivalence for complex fields
        ai_assessment = await agent.reason(
            "Verify that the entered application data matches the source document data. Flag any discrepancies.",
            context={
                "source_data": source_data,
                "entered_data": entered_data,
                "field_discrepancies": discrepancies
            },
            case_id=case_id
        )

        # Check for duplicate entries
        is_duplicate = await self._check_for_duplicates(case_id, source_data)

        all_clear = (
            len(discrepancies) == 0
            and len(unexpected) == 0
            and not is_duplicate
            and not ai_assessment.get("escalate", False)
            and ai_assessment.get("confidence", 0) >= 0.8
        )

        result = {
            "passed": all_clear,
            "discrepancies": discrepancies,
            "unexpected_fields": unexpected,
            "is_duplicate": is_duplicate,
            "ai_confidence": ai_assessment.get("confidence", 0),
            "ai_assessment": ai_assessment.get("decision", ""),
            "recommendation": "accept" if all_clear else "reject_and_correct"
        }

        if all_clear:
            await audit.verify("verifier", "case_data_match", True, case_id, result)
        else:
            await audit.verify("verifier", "case_data_match", False, case_id, result)
            if is_duplicate:
                await audit.escalate("verifier", "Duplicate operation detected", result, case_id)

        return result

    def _compare_fields(self, source: dict, entered: dict) -> list[str]:
        """Field-by-field comparison between source and entered data."""
        discrepancies = []
        critical_fields = ["applicant_name", "applicant_id", "amount", "date", "category"]

        for field in critical_fields:
            s_val = str(source.get(field, "")).strip().lower()
            e_val = str(entered.get(field, "")).strip().lower()

            if s_val and e_val and s_val != e_val:
                discrepancies.append(
                    f"Field '{field}': source='{source.get(field)}', entered='{entered.get(field)}'"
                )
            elif s_val and not e_val:
                discrepancies.append(f"Field '{field}': present in source but missing in entry")

        return discrepancies

    def _find_unexpected_fields(self, source: dict, entered: dict) -> list[str]:
        """Find fields in entered data not present in source."""
        unexpected = []
        for key, val in entered.items():
            if val and key not in source and key not in ("entry_timestamp", "operator_id", "case_id"):
                unexpected.append(f"Field '{key}' = '{val}' was added but not in source")
        return unexpected

    async def _get_entered_data(self, case_id: str) -> dict:
        """Retrieve what was entered into the Windows app for this case."""
        row = await db_fetchone(
            "SELECT data FROM cases WHERE id = ?",
            (case_id,)
        )
        if row and row.get("data"):
            try:
                return json.loads(row["data"])
            except Exception:
                pass
        return {}

    async def _check_for_duplicates(self, case_id: str, source_data: dict) -> bool:
        """Check if this case has been processed before."""
        from db.database import db_fetchall
        applicant_id = source_data.get("applicant_id", "")
        if not applicant_id:
            return False

        existing = await db_fetchall(
            """SELECT id FROM cases
               WHERE applicant_id = ? AND id != ? AND status IN ('completed', 'processing')""",
            (applicant_id, case_id)
        )
        return len(existing) > 0

    async def batch_verify(self, case_ids: list[str]) -> dict:
        """Run verification for multiple cases. Returns summary."""
        results = {}
        passed = 0
        failed = 0
        for cid in case_ids:
            row = await db_fetchone("SELECT data, source_file FROM cases WHERE id=?", (cid,))
            if row:
                source = json.loads(row.get("data") or "{}")
                result = await self.verify(source, cid)
                results[cid] = result
                if result["passed"]:
                    passed += 1
                else:
                    failed += 1
        return {"total": len(case_ids), "passed": passed, "failed": failed, "details": results}
