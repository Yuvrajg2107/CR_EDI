"""Tests for document acquisition, format extraction, and deduplication."""

import pytest
import json
from pathlib import Path
from app.document_processing.extractors import (
    DocumentExtractor,
    compute_sha256
)


def test_compute_sha256(tmp_path):
    test_file = tmp_path / "sample.txt"
    test_file.write_text("Engineering knowledge document content", encoding="utf-8")
    checksum = compute_sha256(test_file)
    assert len(checksum) == 64
    assert checksum == compute_sha256(test_file)


def test_extract_from_txt(tmp_path):
    txt_file = tmp_path / "spec.txt"
    content = "The operating junction temperature limit is 150 C with R_th = 0.5 K/W."
    txt_file.write_text(content, encoding="utf-8")
    
    extracted = DocumentExtractor.extract_from_txt(txt_file)
    assert extracted.text == content
    assert extracted.page_count == 1


def test_extract_from_json(tmp_path):
    json_file = tmp_path / "data.json"
    data = {"material": "Gallium Nitride", "bandgap": 3.4, "unit": "eV"}
    json_file.write_text(json.dumps(data), encoding="utf-8")

    extracted = DocumentExtractor.extract_from_json(json_file)
    assert "Gallium Nitride" in extracted.text
    assert "3.4" in extracted.text


def test_extract_from_html(tmp_path):
    html_file = tmp_path / "report.html"
    html_content = "<html><head><script>alert('x')</script></head><body><h1>LED Television Thermal Report</h1><p>Dissipation is 65 Watts.</p></body></html>"
    html_file.write_text(html_content, encoding="utf-8")

    extracted = DocumentExtractor.extract_from_html(html_file)
    assert "alert" not in extracted.text
    assert "LED Television Thermal Report" in extracted.text
    assert "65 Watts" in extracted.text

