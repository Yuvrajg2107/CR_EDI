"""Document Format Extractors for PDF, HTML, XML, JSON, CSV, and Plain Text."""

import hashlib
from html import unescape
import json
import csv
import io
import re
import unicodedata
from pathlib import Path
from typing import Dict, Any, List, Optional
import pypdf
from app.core.logging_config import logger
from app.core.security import sanitize_untrusted_text
from app.document_processing.mathml import replace_mathml


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 checksum for duplicate prevention."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


class ExtractedDocumentContent:
    def __init__(
        self,
        text: str,
        tables: Optional[List[List[List[str]]]] = None,
        equations: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        page_count: int = 1
    ):
        self.text = text
        self.tables = tables or []
        self.equations = equations or []
        self.metadata = metadata or {}
        self.page_count = page_count


class DocumentExtractor:
    """Extracts clean text, structured tables, and equations from diverse file types."""
    
    @staticmethod
    def extract_from_pdf(file_path: Path) -> ExtractedDocumentContent:
        """Extract text, page references, and inline equations from PDF."""
        extracted_pages = []
        metadata = {}
        equations = []
        page_count = 0
        
        try:
            reader = pypdf.PdfReader(str(file_path))
            page_count = len(reader.pages)
            if reader.metadata:
                metadata = {
                    "title": reader.metadata.title,
                    "author": reader.metadata.author,
                    "creator": reader.metadata.creator,
                }
            for idx, page in enumerate(reader.pages):
                page_text = unicodedata.normalize("NFKC", page.extract_text() or "")
                page_text = page_text.replace("\u00ad", "").replace("\u200b", "")
                # Search for math notation or equations
                eq_matches = re.findall(r'(\b[A-Za-z]\s*=\s*[^;\.\n]+[;\n])', page_text)
                equations.extend(eq_matches[:5])
                extracted_pages.append(f"--- PAGE {idx+1} ---\n{page_text}")
        except Exception as e:
            logger.error(f"Error reading PDF {file_path}: {e}")
            extracted_pages.append(f"[PDF Extraction Error: {e}]")

        full_text = sanitize_untrusted_text("\n\n".join(extracted_pages))
        return ExtractedDocumentContent(
            text=full_text,
            equations=equations,
            metadata=metadata,
            page_count=page_count
        )

    @staticmethod
    def extract_from_html(file_path: Path) -> ExtractedDocumentContent:
        """Extract clean text and tables from HTML file."""
        text = ""
        tables = []
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            # Strip script and style tags
            clean = re.sub(r'<script.*?</script>', '', content, flags=re.DOTALL | re.IGNORECASE)
            clean = re.sub(r'<style.*?</style>', '', clean, flags=re.DOTALL | re.IGNORECASE)
            # JATS and publisher HTML can contain exact structured equations.
            clean = replace_mathml(clean)
            text = unicodedata.normalize("NFKC", unescape(re.sub(r'<[^>]+>', ' ', clean)))
            text = " ".join(text.split())
        except Exception as e:
            logger.error(f"Error reading HTML {file_path}: {e}")
            text = f"[HTML Extraction Error: {e}]"

        return ExtractedDocumentContent(
            text=sanitize_untrusted_text(text),
            tables=tables,
            page_count=1
        )

    @staticmethod
    def extract_from_json(file_path: Path) -> ExtractedDocumentContent:
        """Extract formatted key-value pairs from JSON."""
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            data = json.loads(content)
            formatted_text = json.dumps(data, indent=2)
            return ExtractedDocumentContent(
                text=sanitize_untrusted_text(formatted_text),
                metadata={"format": "JSON"},
                page_count=1
            )
        except Exception as e:
            return ExtractedDocumentContent(text=f"[JSON Read Error: {e}]", page_count=1)

    @staticmethod
    def extract_from_csv(file_path: Path) -> ExtractedDocumentContent:
        """Extract tabular rows from CSV."""
        rows = []
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                reader = csv.reader(f)
                for r in reader:
                    rows.append(r)
            text = "\n".join([", ".join(r) for r in rows[:100]])
            return ExtractedDocumentContent(
                text=sanitize_untrusted_text(text),
                tables=[rows],
                metadata={"row_count": len(rows)},
                page_count=1
            )
        except Exception as e:
            return ExtractedDocumentContent(text=f"[CSV Read Error: {e}]", page_count=1)

    @staticmethod
    def extract_from_txt(file_path: Path) -> ExtractedDocumentContent:
        try:
            text = file_path.read_text(encoding="utf-8", errors="ignore")
            return ExtractedDocumentContent(text=sanitize_untrusted_text(text), page_count=1)
        except Exception as e:
            return ExtractedDocumentContent(text=f"[TXT Read Error: {e}]", page_count=1)

