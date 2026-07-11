"""
KARYA Node — Document Extractor
Reads PDFs, scanned images, Excel/CSV files.
Extracts structured information for case processing.
"""
import json
import asyncio
from pathlib import Path
from typing import Any


class DocumentExtractor:
    """
    Multi-format document extractor.
    Handles PDF, image (OCR), Excel, CSV, and plain text.
    """

    async def extract(self, file_path: str) -> dict:
        """Extract structured data from any supported file format."""
        path = Path(file_path)
        suffix = path.suffix.lower()

        extractors = {
            ".pdf": self._extract_pdf,
            ".png": self._extract_image,
            ".jpg": self._extract_image,
            ".jpeg": self._extract_image,
            ".tiff": self._extract_image,
            ".xlsx": self._extract_excel,
            ".xls": self._extract_excel,
            ".csv": self._extract_csv,
            ".txt": self._extract_text,
        }

        extractor_fn = extractors.get(suffix)
        if not extractor_fn:
            raise ValueError(f"Unsupported file format: {suffix}")

        raw_data = await asyncio.to_thread(extractor_fn, file_path)

        # Use AI to structure the raw text into fields
        structured = await self._structure_with_ai(raw_data, path.name)
        return structured

    def _extract_pdf(self, file_path: str) -> str:
        try:
            import pdfplumber
            with pdfplumber.open(file_path) as pdf:
                text = "\n".join(
                    page.extract_text() or "" for page in pdf.pages
                )
                # Also try to extract tables
                tables = []
                for page in pdf.pages:
                    tbls = page.extract_tables()
                    for tbl in tbls:
                        tables.append(str(tbl))
                if tables:
                    text += "\n\nTABLES:\n" + "\n".join(tables)
                return text
        except ImportError:
            # Fallback: try PyPDF2
            try:
                import PyPDF2
                with open(file_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    return "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception as e:
                return f"[PDF extraction failed: {e}]"

    def _extract_image(self, file_path: str) -> str:
        try:
            import pytesseract
            from PIL import Image
            img = Image.open(file_path)
            text = pytesseract.image_to_string(img, lang='eng+hin')
            return text
        except ImportError:
            try:
                import easyocr
                reader = easyocr.Reader(['en', 'hi'])
                results = reader.readtext(file_path)
                return " ".join([r[1] for r in results])
            except Exception as e:
                return f"[Image OCR failed: {e}]"

    def _extract_excel(self, file_path: str) -> str:
        try:
            import openpyxl
            wb = openpyxl.load_workbook(file_path, read_only=True)
            all_text = []
            for sheet in wb.worksheets:
                all_text.append(f"Sheet: {sheet.title}")
                for row in sheet.iter_rows(values_only=True):
                    row_text = " | ".join(str(c) if c is not None else "" for c in row)
                    all_text.append(row_text)
            return "\n".join(all_text)
        except Exception as e:
            try:
                import pandas as pd
                df = pd.read_excel(file_path)
                return df.to_string()
            except Exception as e2:
                return f"[Excel extraction failed: {e}, {e2}]"

    def _extract_csv(self, file_path: str) -> str:
        try:
            import pandas as pd
            df = pd.read_csv(file_path, encoding='utf-8-sig')
            return df.to_string()
        except Exception as e:
            try:
                with open(file_path, 'r', encoding='utf-8-sig', errors='replace') as f:
                    return f.read()
            except Exception:
                return f"[CSV extraction failed: {e}]"

    def _extract_text(self, file_path: str) -> str:
        try:
            with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                return f.read()
        except Exception as e:
            return f"[Text extraction failed: {e}]"

    async def _structure_with_ai(self, raw_text: str, filename: str) -> dict:
        """Use Gemma/Gemini to extract structured fields from raw text."""
        from core.agent import agent

        result = await agent.reason(
            """Extract structured fields from this document. 
            Return a JSON object with these fields (use null if not found):
            applicant_name, applicant_id, father_name, address, district, state, 
            pincode, phone, category (flood/earthquake/fire/drought/other),
            damage_type, amount_requested, date_of_incident, date_of_application,
            supporting_docs_mentioned, bank_account, ifsc_code, aadhaar_last4""",
            context={"document_text": raw_text[:3000], "filename": filename}
        )

        # The agent returns a structured response; try to get the 'action' or 'observation' as data
        extracted = {}
        fields = [
            "applicant_name", "applicant_id", "father_name", "address", "district",
            "state", "pincode", "phone", "category", "damage_type", "amount_requested",
            "date_of_incident", "date_of_application", "bank_account", "ifsc_code",
            "aadhaar_last4", "supporting_docs_mentioned"
        ]

        # Try to extract from the AI response
        for field in fields:
            val = result.get(field) or result.get("action", {})
            if isinstance(val, dict):
                extracted[field] = val.get(field)
            elif isinstance(result.get("decision"), dict):
                extracted[field] = result["decision"].get(field)

        # If AI couldn't structure it, do basic parsing
        if not any(extracted.values()):
            extracted = self._basic_parse(raw_text)

        extracted["raw_text"] = raw_text[:500]
        extracted["source_filename"] = filename
        return extracted

    def _basic_parse(self, text: str) -> dict:
        """Fallback basic parsing using regex patterns."""
        import re
        result = {}

        patterns = {
            "applicant_id": r"(?:Aadhaar|ID|Application No)[:\s#]+([A-Z0-9\-]{8,20})",
            "phone": r"(?:Mobile|Phone|Contact)[:\s]+(\d{10})",
            "pincode": r"\b(\d{6})\b",
            "amount_requested": r"(?:Amount|Rs\.?|₹)[:\s]+([\d,]+(?:\.\d{2})?)",
        }

        for field, pattern in patterns.items():
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                result[field] = match.group(1).strip()

        # Simple name extraction (first occurrence of capitalized words)
        name_match = re.search(r"(?:Name|Applicant)[:\s]+([A-Z][a-z]+ (?:[A-Z][a-z]+ )?[A-Z][a-z]+)", text)
        if name_match:
            result["applicant_name"] = name_match.group(1)

        return result
