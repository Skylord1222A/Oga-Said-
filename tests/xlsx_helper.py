"""Tiny stdlib .xlsx builder for tests (no third-party Excel library)."""
from __future__ import annotations

from decimal import Decimal
import io
from xml.sax.saxutils import escape
import zipfile

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _col(index):
    letters = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def _sheet_xml(rows, shared, use_shared, float_ints=False):
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
           '<worksheet xmlns="%s"><sheetData>' % NS_MAIN]
    for r_idx, row in enumerate(rows, start=1):
        out.append('<row r="%d">' % r_idx)
        for c_idx, value in enumerate(row):
            if value is None or value == "":
                continue
            ref = "%s%d" % (_col(c_idx), r_idx)
            if isinstance(value, bool):
                out.append('<c r="%s" t="b"><v>%d</v></c>' % (ref, 1 if value else 0))
            elif isinstance(value, (int, float, Decimal)):
                if float_ints and isinstance(value, int):
                    text = "%d.0" % value
                else:
                    text = format(Decimal(str(value)), "f")
                out.append('<c r="%s"><v>%s</v></c>' % (ref, escape(text)))
            else:
                text = str(value)
                if use_shared:
                    shared.append(text)
                    out.append('<c r="%s" t="s"><v>%d</v></c>' % (ref, len(shared) - 1))
                else:
                    out.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, escape(text)))
        out.append("</row>")
    out.append("</sheetData></worksheet>")
    return "".join(out)


def make_xlsx(rows, use_shared=True, float_ints=False, sheet_name="Sheet1", extra_parts=None):
    """Build a minimal .xlsx workbook from rows of str/int/float/Decimal/None."""
    shared = []
    sheet = _sheet_xml(rows, shared, use_shared, float_ints)
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        "</Types>"
    )
    root_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="%s" xmlns:r="%s"><sheets>'
        '<sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>'
        % (NS_MAIN, NS_REL, escape(sheet_name))
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        "</Relationships>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
        if use_shared:
            items = "".join("<si><t>%s</t></si>" % escape(text) for text in shared)
            archive.writestr(
                "xl/sharedStrings.xml",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<sst xmlns="%s" count="%d" uniqueCount="%d">%s</sst>'
                % (NS_MAIN, len(shared), len(shared), items),
            )
        for name, data in (extra_parts or {}).items():
            archive.writestr(name, data)
    return buffer.getvalue()


def make_custom_xlsx(sheet_target, sheet_path, sheet_content, sheets_xml=None, rels_xml=None):
    """Build a workbook whose first <sheet> r:id points at a chosen target part."""
    content_types = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        "</Types>"
    )
    if sheets_xml is None:
        sheets_xml = '<sheet name="Sheet1" sheetId="1" r:id="rId1"/>'
    workbook = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>'
        % (NS_MAIN, NS_REL, sheets_xml)
    )
    if rels_xml is None:
        rels_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="%s"/>'
            "</Relationships>" % sheet_target
        )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels_xml)
        archive.writestr(sheet_path, sheet_content)
    return buffer.getvalue()
