import json
import subprocess
import sys
from pathlib import Path

import fitz
import pytest

import logbook_parser as parser


def synthetic_pdf(path):
    # Synthetic FOCA coordinates: contains no real pilot or logbook data.
    doc = fitz.open()
    page = doc.new_page(width=842, height=595)
    for x, y, text in [
        (10, 30, "Logbook FOCA"), (10, 48, "Synthetic Pilot"),
        (10, 85, "Year: 2026"),
        (10, 150, "15"), (30, 150, "6"),
        (48, 140, "LSZH"), (84, 140, "LSGG"),
        (120, 140, "C172"), (120, 163, "HB-TEST"),
        (290, 150, "1"), (317, 150, "30"),
        (530, 150, "1"), (544, 150, "30"),
        (388, 150, "1"), (332, 150, "SELF"), (680, 150, "XC"),
    ]:
        page.insert_text((x, y), text, fontsize=6)
    doc.save(path)
    doc.close()


def test_real_pdf_parser_and_cli(tmp_path):
    pdf = tmp_path / "synthetic.pdf"
    synthetic_pdf(pdf)
    summary = parser.parse_pdf_to_summary(pdf, "synthetic.pdf")
    assert summary["meta"]["flight_count"] == 1
    assert summary["totals"]["total_minutes"] == 90
    assert summary["totals"]["pic_minutes"] == 90
    assert summary["totals"]["xc_minutes"] == 90
    assert summary["totals"]["xc_distance_nm"] > 100
    assert summary["recent_flights"][0]["date"] == "2026-06-15"
    output = tmp_path / "summary.json"
    result = subprocess.run(
        [sys.executable, str(Path(parser.__file__)), str(pdf), "--output", str(output), "--progress"],
        capture_output=True, text=True, timeout=20, check=True,
    )
    assert "PROGRESS 1 1" in result.stdout
    assert json.loads(output.read_text())["totals"]["total_minutes"] == 90


def test_non_logbook_pdf_rejected(tmp_path):
    path = tmp_path / "empty.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(path)
    doc.close()
    with pytest.raises(ValueError, match="No flights"):
        parser.parse_pdf_to_summary(path)


def test_airport_and_cross_country_helpers():
    assert parser.place_key("ZZZZ", "DEP: Rhino Park", "DEP") == "Rhino Park"
    assert parser.resolve_airport("Rhino Park").source == "custom"
    assert parser.is_cross_country("cross-country")
    assert not parser.is_cross_country("local circuits")
    assert parser.great_circle_nm(0, 0, 0, 1) == pytest.approx(60.04, rel=0.01)


def test_pdfplumber_fallback_reads_ruled_table(tmp_path, monkeypatch):
    path = tmp_path / "ruled.pdf"
    with fitz.open() as doc:
        page = doc.new_page(width=900, height=200)
        for col in range(30):
            x = 10 + col * 30
            page.draw_line((x, 20), (x, 80))
        for y in (20, 40, 60, 80):
            page.draw_line((10, y), (880, y))
        for col, text in {0: "15", 1: "6", 2: "LSZH", 3: "LSGG", 4: "C172", 11: "1", 12: "30"}.items():
            page.insert_text((12 + col * 30, 54), text, fontsize=7)
        doc.save(path)
    monkeypatch.setattr(parser, "parse_logbook_fast", lambda *args, **kwargs: ([], ""))
    flights, _ = parser.parse_logbook(path)
    assert [(f.dep_code, f.arr_code, f.total_minutes) for f in flights] == [("LSZH", "LSGG", 90)]
