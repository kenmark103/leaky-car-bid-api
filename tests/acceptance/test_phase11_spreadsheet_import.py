"""Task 11 acceptance checks for spreadsheet import boundaries."""

import io
import zipfile

import pytest

from app.modules.imports.service import _parse_upload


pytestmark = pytest.mark.acceptance


def test_csv_parser_removes_private_columns_before_persistence():
    headers, rows = _parse_upload(
        b"Chassis Number,Make,Model,National ID\nABC123,Toyota,Corolla,private-value\n",
        "vehicles.csv",
        "text/csv",
    )

    assert headers == ["Chassis Number", "Make", "Model", "National ID"]
    assert rows == [{"Chassis Number": "ABC123", "Make": "Toyota", "Model": "Corolla"}]


def test_xlsx_parser_reads_first_worksheet_and_strips_private_columns():
    workbook = b'''<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Sheet1" r:id="rId1"/></sheets></workbook>'''
    rels = b'''<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'''
    sheet = b'''<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>chassis_number</t></is></c><c r="B1" t="inlineStr"><is><t>private_notes</t></is></c></row><row r="2"><c r="A2"><v>ABC123</v></c><c r="B2" t="inlineStr"><is><t>do not retain</t></is></c></row></sheetData></worksheet>'''
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)

    headers, rows = _parse_upload(stream.getvalue(), "vehicles.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

    assert headers == ["chassis_number", "private_notes"]
    assert rows == [{"chassis_number": "ABC123"}]
