from __future__ import annotations

import os
from typing import Any, Dict, Iterable, Mapping, Protocol, Tuple

import pandas as pd
from openpyxl import load_workbook

from config import Config


LogicalRow = Tuple[int, Dict[str, Any]]

LOGICAL_COLUMNS = (
    "RollNo",
    "LeetCodeURL",
    "CodeforcesURL",
    "LinkedInURL",
    "GitHubURL",
)


class ExcelReader(Protocol):
    """Uniform interface for reading Excel rows."""

    def iter_rows(self) -> Iterable[Dict[str, Any]]:
        """Yield row data dictionaries in original Excel order."""
        ...


def get_excel_reader(
    file_path: str,
    column_mapping: Mapping[str, str],
) -> ExcelReader:
    """
    Return an ExcelReader implementation appropriate for the given file.

    Small/medium files are read via pandas, while large files fall back to
    openpyxl's streaming mode. The choice is based on file size and an
    estimated cell count.
    """
    size_bytes = _get_file_size_bytes(file_path)
    size_mb = size_bytes / (1024 * 1024) if size_bytes is not None else 0.0

    cell_count = _estimate_cell_count(file_path)

    if (
        size_mb <= Config.STREAMING_FILE_SIZE_MB
        and cell_count <= Config.STREAMING_CELL_THRESHOLD
    ):
        return _PandasExcelReader(file_path, column_mapping)

    return _StreamingExcelReader(file_path, column_mapping)


def _get_file_size_bytes(file_path: str) -> int:
    """Return the size of the file in bytes, or 0 if it cannot be determined."""
    try:
        return os.path.getsize(file_path)
    except OSError:
        return 0


def _estimate_cell_count(file_path: str) -> int:
    """Estimate the total number of cells in the first sheet."""
    try:
        wb = load_workbook(filename=file_path, read_only=True, data_only=True)
    except Exception:
        # Fail fast if the workbook cannot be opened.
        raise

    try:
        ws = wb.active
        max_row = ws.max_row or 0
        max_col = ws.max_column or 0
        return max_row * max_col
    finally:
        wb.close()


class _BaseReader:
    """Shared utilities for concrete reader implementations."""

    def __init__(self, column_mapping: Mapping[str, str]) -> None:
        self._column_mapping: Dict[str, str] = dict(column_mapping)

    def _build_row_data(self, row_values: Mapping[str, Any]) -> Dict[str, Any]:
        """Construct a logical row mapping using the configured column mapping."""
        logical_row: Dict[str, Any] = {}
        for logical in LOGICAL_COLUMNS:
            actual = self._column_mapping.get(logical)
            logical_row[logical] = row_values.get(actual) if actual else None
        return logical_row


class _PandasExcelReader(_BaseReader):
    """Excel reader implementation backed by pandas."""

    def __init__(self, file_path: str, column_mapping: Mapping[str, str]) -> None:
        super().__init__(column_mapping)
        try:
            self._df = pd.read_excel(file_path, dtype=object)
            # Store headers for access
            self.headers = list(self._df.columns)
        except Exception as exc:
            raise ValueError(f"Unable to read Excel file with pandas: {exc}") from exc

    def iter_rows(self) -> Iterable[LogicalRow]:
        """Iterate over rows using pandas while preserving Excel row order."""
        records = self._df.to_dict(orient="records")
        for record in records:
            row_data = self._build_row_data(record)
            yield row_data


class _StreamingExcelReader(_BaseReader):
    """Excel reader implementation using openpyxl's streaming mode."""

    def __init__(self, file_path: str, column_mapping: Mapping[str, str]) -> None:
        super().__init__(column_mapping)
        try:
            self._wb = load_workbook(
                filename=file_path,
                read_only=True,
                data_only=True,
            )
            self._ws = self._wb.active
            self._header_index = self._build_header_index()
            # Store headers for access
            self.headers = list(self._header_index.keys())
        except Exception as exc:
            raise ValueError(f"Unable to open Excel file for streaming: {exc}") from exc

    def _build_header_index(self) -> Dict[str, int]:
        """Build a mapping from header name to column index."""
        header_row = next(
            self._ws.iter_rows(min_row=1, max_row=1, values_only=True),
            None,
        )
        if not header_row:
            self._wb.close()
            raise ValueError("Excel sheet does not contain a header row.")

        header_index: Dict[str, int] = {}
        for idx, value in enumerate(header_row):
            if value is None:
                continue
            header_index[str(value)] = idx
        return header_index

    def iter_rows(self) -> Iterable[Dict[str, Any]]:
        """Stream rows from the worksheet without loading the full sheet."""
        try:
            for row in self._ws.iter_rows(min_row=2, values_only=True):
                values_by_header: Dict[str, Any] = {}
                for header, idx in self._header_index.items():
                    if idx < len(row):
                        values_by_header[header] = row[idx]
                    else:
                        values_by_header[header] = None

                row_data = self._build_row_data(values_by_header)
                yield row_data
        finally:
            self._wb.close()