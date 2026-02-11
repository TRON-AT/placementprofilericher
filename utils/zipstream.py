from __future__ import annotations

import io
import os
import zipfile
from typing import Dict

from flask import Response


def create_zip_response(files: Dict[str, str], zip_name: str) -> Response:
    """
    Create a Flask-compatible streaming ZIP response from given files.

    Args:
        files: Mapping of archive filenames to absolute file paths.
        zip_name: Filename to expose for the ZIP download.

    Returns:
        A Flask Response object streaming the ZIP archive.
    """
    if not files:
        raise ValueError("At least one file must be provided to create a ZIP response.")

    for archive_name, path in files.items():
        if not archive_name:
            raise ValueError("Archive filename keys must be non-empty strings.")
        if not os.path.isabs(path):
            raise ValueError(f"File path must be absolute: {path!r}")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"File not found: {path!r}")

    def generate():
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for archive_name, path in files.items():
                zf.write(path, arcname=archive_name)
        buffer.seek(0)
        chunk = buffer.read(8192)
        while chunk:
            yield chunk
            chunk = buffer.read(8192)

    headers = {
        "Content-Type": "application/zip",
        "Content-Disposition": f'attachment; filename="{zip_name}"',
    }

    return Response(generate(), headers=headers)