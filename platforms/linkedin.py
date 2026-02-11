from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from bs4 import BeautifulSoup
from PIL import Image

from config import Config
from platforms.base import FetchContext, FetchResult, error, skipped, success
from utils.http import get_http_session, safe_get


def fetch(context: FetchContext) -> FetchResult:
    """
    Fetch a candidate's public LinkedIn profile photo and store it locally.

    This scraper:
      - Validates that the URL is a public LinkedIn profile URL.
      - Fetches the profile HTML using shared HTTP utilities.
      - Attempts to extract a profile image URL from the HTML.
      - Downloads the image, validates that it is an image/* response,
        converts it to RGB, and saves it as a JPEG under `photos/{rollno}.jpg`.
    """
    try:
        profile_url = _normalize_linkedin_url(context.url)
    except ValueError:
        return skipped("invalid linkedin url")

    session = get_http_session()

    # Fetch profile HTML
    try:
        html = _get_profile_html(session, profile_url)
    except (TimeoutError, ConnectionError) as exc:
        return error(f"linkedin blocked or unreachable: {exc}")
    except Exception as exc:
        return error(f"unable to fetch linkedin profile: {exc}")

    soup = BeautifulSoup(html, "html.parser")

    # Extract image URL
    try:
        image_url = _extract_profile_image_url(soup)
    except Exception as exc:
        return error(f"could not parse linkedin profile photo: {exc}")

    if not image_url:
        return error("profile photo not found")

    # Download image bytes
    try:
        image_bytes, content_type = _download_image(session, image_url)
    except (TimeoutError, ConnectionError) as exc:
        return error(f"failed to download profile photo: {exc}")
    except ValueError as exc:
        return error(str(exc))
    except Exception as exc:
        return error(f"unexpected error while downloading profile photo: {exc}")

    # Save JPEG locally
    try:
        photo_path = _save_jpeg(image_bytes, context)
    except Exception as exc:
        return error(f"failed to save profile photo: {exc}")

    data: Dict[str, Any] = {"photo_path": photo_path}
    return success(data, message="linkedin profile photo saved successfully")


def _normalize_linkedin_url(raw_url: str) -> str:
    """Validate and normalise a LinkedIn profile URL."""
    text = (raw_url or "").strip()
    if not text:
        raise ValueError("Empty LinkedIn URL.")

    # Must start with https://www.linkedin.com/
    lower = text.lower()
    if not lower.startswith("https://www.linkedin.com/"):
        raise ValueError("URL must start with https://www.linkedin.com/")

    # Strip query parameters and fragments
    for sep in ("#", "?"):
        if sep in text:
            text = text.split(sep, 1)[0]

    return text.rstrip("/")


def _get_profile_html(session, url: str) -> str:
    """Fetch LinkedIn profile HTML using shared HTTP utilities."""
    response = safe_get(session, url)
    if response.status_code != 200:
        raise ConnectionError(f"LinkedIn returned status code {response.status_code}")
    return response.text


def _extract_profile_image_url(soup: BeautifulSoup) -> Optional[str]:
    """
    Attempt to extract a profile image URL from the LinkedIn HTML.

    Tries <img> tags with profile/avatar semantics first, then falls back
    to the OpenGraph og:image meta tag.
    """
    # Strategy 1: <img> tags that look like profile photos.
    keywords = ("profile", "avatar", "photo", "face", "image")
    for img in soup.find_all("img"):
        attrs = " ".join(
            str(v) for v in [img.get("alt"), img.get("id"), " ".join(img.get("class", []))]
            if v
        ).lower()
        if any(kw in attrs for kw in keywords):
            src = (
                img.get("src")
                or img.get("data-src")
                or img.get("data-delayed-url")
            )
            if src and isinstance(src, str) and src.strip():
                return src.strip()

    # Strategy 2: OpenGraph image meta tag.
    og = soup.find("meta", property="og:image")
    if og:
        content = og.get("content")
        if content and isinstance(content, str) and content.strip():
            return content.strip()

    return None


def _download_image(session, url: str) -> Tuple[bytes, str]:
    """
    Download image bytes for the given URL and validate Content-Type.
    """
    response = safe_get(session, url)
    content_type = (response.headers.get("Content-Type") or "").strip().lower()
    if not content_type.startswith("image/"):
        raise ValueError("LinkedIn profile photo URL does not point to an image resource.")
    return response.content, content_type


def _save_jpeg(image_bytes: bytes, context: FetchContext) -> str:
    """
    Save the downloaded image bytes as a JPEG file under photos/{rollno}.jpg.

    The image is loaded with Pillow, converted to RGB, and written to disk.
    """
    image = Image.open(BytesIO(image_bytes)).convert("RGB")

    photo_dir_str = Config.PHOTO_DIR if getattr(Config, "PHOTO_DIR", None) else "photos"
    photo_dir = Path(photo_dir_str)
    photo_dir.mkdir(parents=True, exist_ok=True)

    filename = _build_photo_filename(context)
    disk_path = photo_dir / filename

    image.save(disk_path, format="JPEG")

    # Public path uses forward slashes for consistency.
    return f"{photo_dir_str}/{filename}"


def _build_photo_filename(context: FetchContext) -> str:
    """Construct a safe filename for the profile photo based on roll number."""
    base = (context.rollno or "").strip() or f"row_{context.row_id}"
    safe = re.sub(r"[^\w\-]+", "_", base).strip("_").lower()
    if not safe:
        safe = f"row_{context.row_id}"
    return f"{safe}.jpg"