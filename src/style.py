"""Minimal CFI-style formatting helpers for openpyxl reports."""
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.worksheet.properties import PageSetupProperties

FONT = "Open Sans"
NAVY, BLUE, BAR, DKBLUE, ORANGE = "000C3F", "3271D2", "E7F2FF", "132E57", "FA621C"
NUM = '_(#,##0_);\\(#,##0\\);_("–"_);_(@_)'
DATE = "dd-mmm-yy"


def F(sz=10, b=False, i=False, color="000000", u=None):
    return Font(name=FONT, sz=sz, b=b, i=i, color=color, u=u)


def side(s, c="000000"):
    return Side(style=s, color=c)


HDR = Border(top=side("thin", BLUE), bottom=side("medium", BLUE))
TOTAL = Border(top=side("thin"), bottom=side("medium"))
KEY = Border(*(side("medium", BLUE),) * 4)


def band(ws, title, sub, ref, width=8):
    for c in range(1, width + 1):
        ws.cell(1, c).fill = PatternFill("solid", fgColor=NAVY)
    ws.cell(1, 1, title).font = F(16, b=True, color="FFFFFF")
    ws.cell(1, 1).alignment = Alignment(vertical="center", indent=1)
    w = ws.cell(1, width, ref)
    w.font = F(11, b=True, color="FFFFFF")
    w.alignment = Alignment(horizontal="right", vertical="center")
    ws.row_dimensions[1].height = 40
    ws.cell(2, 1, sub).font = F(9, i=True)
    ws.sheet_view.showGridLines = False
    ws.page_setup.orientation = "landscape"
    ws.sheet_properties.pageSetUpPr = PageSetupProperties(fitToPage=True)
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.oddHeader.right.text = "Prepared by Milind  |  Simulated data"


def header(ws, row, cols):
    for i, t in enumerate(cols, 1):
        c = ws.cell(row, i, t)
        c.font = F(10, b=True)
        c.border = HDR
        c.alignment = Alignment(wrap_text=True, vertical="bottom")


def section(ws, row, text, width=8):
    for c in range(1, width + 1):
        ws.cell(row, c).fill = PatternFill("solid", fgColor=BAR)
    ws.cell(row, 1, text).font = F(12, b=True, color=BLUE)


def widths(ws, ws_widths):
    from openpyxl.utils import get_column_letter
    for i, w in enumerate(ws_widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
