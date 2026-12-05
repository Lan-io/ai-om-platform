"""Write a landscape registration workbook (openpyxl; no pandas)."""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.header_footer import HeaderFooterItem
from openpyxl.worksheet.page import PageMargins
from openpyxl.worksheet.worksheet import Worksheet

from aion.registration.assemble import COLUMNS, RegistrationRow

# Navy / cyan register look — dark header, cool body, no plain white sheet.
_NAVY = "0B1F3A"
_NAVY_MID = "123056"
_CYAN = "1AA6D6"
_INK = "1B2A41"
_MUTED = "5B6B7C"
_PAPER = "F3F6FA"
_ROW_A = "FFFFFF"
_ROW_B = "E8EEF5"
_LINE = "C5D0DC"
_OK_BG = "D8F3E1"
_OK_FG = "146C43"
_FAIL_BG = "FDE8E8"
_FAIL_FG = "B42318"
_SKIP_FG = "667085"
_NONE_FG = "98A2B3"
_YES_FG = "146C43"
_NO_FG = "B42318"
_ACCENT_BAR = "0E7490"
_WARN_BG = "FFF4CC"
_WARN_FG = "B45309"
_ROW_RISK = "FCEEEE"

_ORG = "青岛市教育装备与信息技术中心  网络运维团队"
_PHONE = "18678958207"

_COL_WIDTHS: tuple[float, ...] = (
    12,  # 设备ID
    38,  # 主机名
    16,  # 管理地址
    11,  # 厂商
    32,  # 型号
    13,  # 角色
    12,  # 站点
    13,  # 设备类型
    8,  # 启用
    12,  # basic
    14,  # standard
    22,  # 备份（四态 + 变更短摘要）
    9,  # CPU%
    9,  # 内存%
    12,  # 温度
    10,  # 电源
    10,  # 风险
    28,  # 异常摘要
    32,  # 解析提示
    32,  # 备注
)

_HEADER_ROW = 4
_DATA_START = 5
_SideName = Literal["hair", "medium", "thin"]

_FONT = "Microsoft YaHei"
_FONT_LATIN = "Calibri"


def _fill(color: str) -> PatternFill:
    return PatternFill("solid", fgColor=color)


def _font(
    *,
    size: int,
    bold: bool = False,
    color: str = _INK,
    name: str = _FONT,
) -> Font:
    return Font(name=name, size=size, bold=bold, color=color)


def _side(style: _SideName, color: str) -> Side:
    return Side(style=style, color=color)


def _border(
    *,
    left: Side | None = None,
    right: Side | None = None,
    top: Side | None = None,
    bottom: Side | None = None,
) -> Border:
    return Border(left=left, right=right, top=top, bottom=bottom)


def _col(name: str) -> int:
    return COLUMNS.index(name) + 1


def _status_style(value: str) -> tuple[Font, PatternFill | None]:
    if value == "ok":
        return _font(size=10, bold=True, color=_OK_FG), _fill(_OK_BG)
    if value == "fail":
        return _font(size=10, bold=True, color=_FAIL_FG), _fill(_FAIL_BG)
    if value == "skipped":
        return _font(size=10, color=_SKIP_FG), None
    if value == "无":
        return _font(size=10, color=_NONE_FG), None
    if value == "有":
        return _font(size=10, bold=True, color=_OK_FG), _fill(_OK_BG)
    return _font(size=10, color=_INK), None


def _backup_style(value: str) -> tuple[Font, PatternFill | None] | None:
    """缺当日/无 still red; 有变更 is visible, not a missing-backup fill."""
    text = (value or "").strip()
    if text in ("无", "缺当日") or text.startswith("缺当日"):
        return _flag_style("red")
    if text in ("有", "有备份", "与上次相同"):
        return _status_style("有")
    if text == "有变更" or text.startswith("有变更"):
        return _font(size=10, bold=True, color=_INK), None
    return None


def _flag_style(flag: str) -> tuple[Font, PatternFill] | None:
    if flag == "red":
        return _font(size=10, bold=True, color=_FAIL_FG), _fill(_FAIL_BG)
    if flag == "yellow":
        return _font(size=10, bold=True, color=_WARN_FG), _fill(_WARN_BG)
    return None


def _active_worksheet(wb: Workbook) -> Worksheet:
    """``Workbook()`` always has a sheet; stubs type ``active`` as optional/chart."""
    ws = wb.active
    if isinstance(ws, Worksheet):
        return ws
    return wb.create_sheet()


def _apply_page(ws: Worksheet, last_col: int, last_data_row: int) -> None:
    setup = ws.page_setup
    setup.orientation = "landscape"
    setup.paperSize = 9  # A4
    setup.fitToPage = True
    setup.fitToWidth = 1
    setup.fitToHeight = 0
    setup.autoPageBreaks = True
    ws.page_margins = PageMargins(
        left=0.4, right=0.4, top=0.5, bottom=0.5, header=0.2, footer=0.25
    )
    ws.print_title_rows = f"1:{_HEADER_ROW}"
    # Print centering lives on print_options, not PrintPageSetup.
    ws.print_options.horizontalCentered = True

    footer = HeaderFooterItem()
    footer.left.text = f"{_ORG}  {_PHONE}"
    footer.center.text = "第 &P 页 / 共 &N 页"
    footer.right.text = "内部运维 · 只读登记"
    ws.oddFooter = footer

    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = _NAVY
    ws.freeze_panes = f"A{_DATA_START}"
    last_letter = get_column_letter(last_col)
    end_row = max(last_data_row, _HEADER_ROW)
    ws.auto_filter.ref = f"A{_HEADER_ROW}:{last_letter}{end_row}"
    ws.sheet_view.zoomScale = 110


def _paint_title(ws: Worksheet, ncols: int, day: date, generated_at: datetime, n: int) -> None:
    last = get_column_letter(ncols)
    ws.merge_cells(f"A1:{last}1")
    title = ws["A1"]
    title.value = "设备登记表"
    title.font = _font(size=20, bold=True, color="FFFFFF")
    title.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    title.fill = _fill(_NAVY)
    for col in range(1, ncols + 1):
        ws.cell(1, col).fill = _fill(_NAVY)
        ws.cell(1, col).border = _border(bottom=_side("medium", _CYAN))
    ws.row_dimensions[1].height = 32

    ws.merge_cells(f"A2:{last}2")
    sub = ws["A2"]
    sub.value = f"{_ORG}    {_PHONE}"
    sub.font = _font(size=10, color="D6E4F0")
    sub.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    sub.fill = _fill(_NAVY_MID)
    for col in range(1, ncols + 1):
        ws.cell(2, col).fill = _fill(_NAVY_MID)
    ws.row_dimensions[2].height = 18

    stamp = generated_at.strftime("%Y-%m-%d %H:%M")
    meta = (
        f"登记日期  {day.isoformat()}      设备 {n} 台      "
        f"生成  {stamp}      "
        "主机名/型号以当日 identity 覆盖清单（有采集时）"
    )
    ws.merge_cells(f"A3:{last}3")
    m = ws["A3"]
    m.value = meta
    m.font = _font(size=9, color=_MUTED)
    m.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    m.fill = _fill(_PAPER)
    for col in range(1, ncols + 1):
        cell = ws.cell(3, col)
        cell.fill = _fill(_PAPER)
        cell.border = _border(bottom=_side("thin", _CYAN))
    ws.row_dimensions[3].height = 18


def _paint_header(ws: Worksheet, ncols: int) -> None:
    hair = _side("hair", "1B3A5A")
    for col, name in enumerate(COLUMNS, start=1):
        cell = ws.cell(_HEADER_ROW, col, name)
        cell.font = _font(size=10, bold=True, color="FFFFFF")
        cell.fill = _fill(_NAVY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _border(
            left=hair,
            right=hair,
            top=_side("thin", _CYAN),
            bottom=_side("medium", _CYAN),
        )
    ws.row_dimensions[_HEADER_ROW].height = 22


def _set_text(cell: Any, value: Any) -> None:
    """Write device-derived text as text (LAN-172).

    Control characters from device output made openpyxl raise IllegalCharacterError
    and the whole registration.xlsx failed; a sysname starting with "=" became a
    formula. Strip the former, force the latter to a string cell.
    """
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell.value = value
    if isinstance(value, str) and value.startswith("="):
        cell.data_type = "s"


def _paint_row(ws: Worksheet, excel_row: int, row: RegistrationRow, zebra: bool) -> None:
    values = row.as_tuple()
    if row.risk_flag:
        base_fill = _fill(_ROW_RISK)
    else:
        base_fill = _fill(_ROW_B if zebra else _ROW_A)
    thin = _side("hair", _LINE)
    body_border = _border(left=thin, right=thin, top=thin, bottom=thin)
    wrap = Alignment(horizontal="left", vertical="center", wrap_text=True)
    center = Alignment(horizontal="center", vertical="center")
    col_basic = _col("当日basic")
    col_std = _col("当日standard")
    col_backup = _col("配置备份")
    col_cpu = _col("CPU%")
    col_mem = _col("内存%")
    col_temp = _col("温度℃")
    col_power = _col("电源")
    col_risk = _col("风险")
    col_alerts = _col("异常摘要")
    col_parse = _col("解析提示")
    col_notes = _col("备注")
    status_cols = {col_basic, col_std}
    metric_cols = {col_cpu, col_mem, col_temp, col_power, col_risk, 9}

    for col, value in enumerate(values, start=1):
        cell = ws.cell(excel_row, col)
        _set_text(cell, value)
        cell.border = body_border
        cell.number_format = "@"
        if col in metric_cols or col in status_cols or col == col_backup:
            cell.alignment = center
        else:
            cell.alignment = wrap

        extra = None
        if col == col_cpu:
            extra = _flag_style(row.cpu_flag)
        elif col == col_mem:
            extra = _flag_style(row.mem_flag)
        elif col == col_temp and row.temp_flag:
            extra = _flag_style("red")
        elif col == col_power and row.power_flag:
            extra = _flag_style("red")
        elif col == col_risk and row.risk_flag:
            extra = _flag_style("red")
        elif col == col_parse and row.parse_flag:
            extra = _flag_style("yellow")
        elif col == col_backup:
            extra = _backup_style(value)
        elif col in status_cols:
            extra = _status_style(value)

        if extra is not None:
            cell.font, fill = extra
            cell.fill = fill if fill is not None else base_fill
        elif col == 9:
            if value == "是":
                cell.font = _font(size=10, bold=True, color=_YES_FG)
            else:
                cell.font = _font(size=10, bold=True, color=_NO_FG)
            cell.fill = base_fill
        elif col == 1:
            cell.font = _font(size=10, bold=True, color=_NAVY, name=_FONT_LATIN)
            cell.fill = base_fill
            cell.alignment = center
        elif col in (col_notes, col_alerts, col_parse):
            cell.font = _font(size=9, color=_MUTED)
            cell.fill = base_fill
        else:
            cell.font = _font(size=10, color=_INK)
            cell.fill = base_fill

        if col == 1:
            cell.border = _border(
                left=_side("medium", _ACCENT_BAR),
                right=thin,
                top=thin,
                bottom=thin,
            )

    ws.row_dimensions[excel_row].height = 20


def write_registration_xlsx(
    path: Path,
    rows: list[RegistrationRow],
    *,
    day: date,
    generated_at: datetime | None = None,
) -> Path:
    """Write ``registration.xlsx``. Parent directories are created."""
    generated_at = generated_at or datetime.now()
    wb = Workbook()
    ws = _active_worksheet(wb)
    ws.title = "设备登记"

    ncols = len(COLUMNS)
    _paint_title(ws, ncols, day, generated_at, len(rows))
    _paint_header(ws, ncols)
    for index, row in enumerate(rows):
        _paint_row(ws, _DATA_START + index, row, zebra=index % 2 == 1)

    last_data = _DATA_START + max(len(rows) - 1, 0)
    for col, width in enumerate(_COL_WIDTHS, start=1):
        ws.column_dimensions[get_column_letter(col)].width = width

    _apply_page(ws, ncols, last_data if rows else _HEADER_ROW)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path
