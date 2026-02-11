from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from config import Config  # noqa: F401  # imported for potential configuration use


ENRICHED_COLUMNS: List[str] = [
    "LC_Global_Contest_Rank",
    "CF_Rating",
    "Photos_Path",
    "GH_Commits_12mo",
    "GH_Public_Repos",
]


def write_enriched_excel(
    input_file_path: str,
    output_file_path: str,
    rows_data: List[Dict[str, Any]],
    column_mapping: Mapping[str, str],
    logs: List[Dict[str, Any]],
) -> None:
    """
    Write an enriched Excel workbook based on the original input file.

    The original workbook structure is preserved. New columns are appended to
    the primary data sheet, and an `Enrich_Logs` sheet is added with
    structured log entries.
    """
    workbook = _load_workbook(input_file_path)
    data_sheet = _get_primary_sheet(workbook)

    header_index = _ensure_enriched_columns(data_sheet)
    _write_enriched_rows(data_sheet, header_index, rows_data)
    _write_logs_sheet(workbook, logs)

    try:
        workbook.save(output_file_path)
    except Exception as exc:
        raise ValueError(f"Failed to write enriched workbook: {exc}") from exc


def _load_workbook(file_path: str):
    """Load the input workbook or raise a clear error on failure."""
    try:
        return load_workbook(filename=file_path, data_only=True)
    except Exception as exc:
        raise ValueError(f"Unable to open input workbook: {exc}") from exc


def _get_primary_sheet(workbook) -> Worksheet:
    """
    Return the primary data sheet.

    Currently this is the workbook's active sheet.
    """
    sheet = workbook.active
    if sheet is None:
        raise ValueError("Workbook does not contain an active sheet.")
    return sheet


def _ensure_enriched_columns(sheet: Worksheet) -> Dict[str, int]:
    """
    Ensure all enriched columns exist in the header row.

    Returns a mapping from column name to 1-based column index.
    """
    header_row = next(
        sheet.iter_rows(min_row=1, max_row=1, values_only=True),
        None,
    )
    if header_row is None:
        raise ValueError("Primary sheet does not contain a header row.")

    header_index: Dict[str, int] = {}
    for idx, value in enumerate(header_row, start=1):
        if value is None:
            continue
        header_index[str(value)] = idx

    next_col = len(header_row) + 1
    for col_name in ENRICHED_COLUMNS:
        if col_name not in header_index:
            col_idx = next_col
            header_index[col_name] = col_idx
            sheet.cell(row=1, column=col_idx, value=col_name)
            next_col += 1

    return header_index


def _write_enriched_rows(
    sheet: Worksheet,
    header_index: Mapping[str, int],
    rows_data: Iterable[Dict[str, Any]],
) -> None:
    """
    Write enriched values into the primary data sheet.

    Rows are matched by order: the first entry corresponds to Excel row 2,
    the second to row 3, and so on. If a row dict contains an enriched value
    for a known column but that column is missing from the header index, a
    fatal error is raised to avoid silently dropping data.
    """
    for offset, row_dict in enumerate(rows_data, start=2):
        excel_row = int(row_dict.get("row_id", offset))

        for col_name in ENRICHED_COLUMNS:
            if col_name in row_dict:
                if col_name not in header_index:
                    raise ValueError(
                        f"Enriched column '{col_name}' is missing from the header row."
                    )
                col_idx = header_index[col_name]
                sheet.cell(row=excel_row, column=col_idx, value=row_dict[col_name])


def _write_logs_sheet(workbook, logs: List[Dict[str, Any]]) -> None:
    """
    Create or replace the `Enrich_Logs` sheet and populate it with log entries.

    Each log entry is expected to provide: timestamp, row_id, platform, url,
    status, and message.
    """
    sheet_name = "Enrich_Logs"
    if sheet_name in workbook.sheetnames:
        del workbook[sheet_name]

    log_sheet = workbook.create_sheet(title=sheet_name)

    headers = ["timestamp", "row_id", "platform", "url", "status", "message"]
    for col_idx, header in enumerate(headers, start=1):
        log_sheet.cell(row=1, column=col_idx, value=header)

    for row_idx, entry in enumerate(logs, start=2):
        log_sheet.cell(row=row_idx, column=1, value=str(entry.get("timestamp")))
        log_sheet.cell(row=row_idx, column=2, value=entry.get("row_id"))
        log_sheet.cell(row=row_idx, column=3, value=entry.get("platform"))
        log_sheet.cell(row=row_idx, column=4, value=entry.get("url"))
        log_sheet.cell(row=row_idx, column=5, value=entry.get("status"))
        log_sheet.cell(row=row_idx, column=6, value=entry.get("message"))