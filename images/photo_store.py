from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Final

from PIL import Image


PHOTOS_ROOT: Final[Path] = Path("photos")


def save_profile_photo(image_bytes: bytes, identifier: str) -> str:
    """
    Save a profile photo under the canonical photos/ directory.

    The image is decoded from bytes using Pillow, converted to RGB, and
    written as a JPEG file named `photos/{identifier}.jpg`. Existing files
    are overwritten. The function returns the relative path as a string.

    Args:
        image_bytes: Raw image data from a remote source.
        identifier: Logical identifier (e.g. roll number or username).

    Returns:
        Relative path to the saved JPEG file (e.g. "photos/12345.jpg").

    Raises:
        ValueError: If the bytes are empty, cannot be decoded, or the
            identifier is empty or unsafe.
    """
    if not image_bytes:
        raise ValueError("image_bytes must not be empty.")

    safe_identifier = _sanitize_identifier(identifier)
    if not safe_identifier:
        raise ValueError("identifier must be a non-empty, safe string.")

    PHOTOS_ROOT.mkdir(parents=True, exist_ok=True)

    image = _decode_image(image_bytes).convert("RGB")
    filename = f"{safe_identifier}.jpg"
    path = PHOTOS_ROOT / filename

    image.save(path, format="JPEG")

    return f"{PHOTOS_ROOT.as_posix()}/{filename}"


def _sanitize_identifier(identifier: str) -> str:
    """
    Sanitize an identifier for use as a filename stem.

    Only alphanumeric characters, dashes, and underscores are preserved.
    All other characters are replaced with an underscore.
    """
    if identifier is None:
        return ""

    cleaned = identifier.strip()
    if not cleaned:
        return ""

    result_chars: list[str] = []
    for ch in cleaned:
        if ch.isalnum() or ch in {"-", "_"}:
            result_chars.append(ch)
        else:
            result_chars.append("_")

    # Remove leading/trailing underscores to avoid empty-looking names.
    sanitized = "".join(result_chars).strip("_")
    return sanitized


def _decode_image(image_bytes: bytes) -> Image.Image:
    """Decode raw image bytes into a Pillow Image."""
    try:
        return Image.open(BytesIO(image_bytes))
    except Exception as exc:
        raise ValueError("Image data could not be decoded.") from exc