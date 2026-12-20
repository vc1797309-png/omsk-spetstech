from __future__ import annotations

import logging
import os
import uuid
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ARTIFACT_DIR = Path(__file__).resolve().parents[2]
S3_ENDPOINT = "https://storage.yandexcloud.net"
S3_PUBLIC_HOST = "storage.yandexcloud.net"
MAX_IMAGE_BYTES = 8 * 1024 * 1024
MIME_BY_EXTENSION = {
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
logger = logging.getLogger(__name__)


class PhotoStorageError(RuntimeError):
    """Raised when configured remote photo storage cannot accept an upload."""


def _settings() -> tuple[str, str, str, str] | None:
    bucket = os.getenv("YC_S3_BUCKET", "").strip()
    access_key = os.getenv("YC_S3_ACCESS_KEY", "").strip()
    secret_key = os.getenv("YC_S3_SECRET_KEY", "").strip()
    prefix = os.getenv("YC_S3_PREFIX", "spetstech").strip().strip("/") or "spetstech"
    configured = bool(bucket or access_key or secret_key)
    if not configured:
        return None
    if not bucket or not access_key or not secret_key:
        raise PhotoStorageError(
            "Для Yandex Object Storage задайте YC_S3_BUCKET, "
            "YC_S3_ACCESS_KEY и YC_S3_SECRET_KEY."
        )
    return bucket, access_key, secret_key, prefix


def _s3_client(access_key: str, secret_key: str):
    try:
        import boto3
        from botocore.config import Config
    except ImportError as exc:
        raise PhotoStorageError(
            "Для работы с Yandex Object Storage установите boto3."
        ) from exc

    return boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        region_name="ru-central1",
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
        ),
    )


def save_vehicle_photo(content: bytes, extension: str) -> str:
    extension = extension.lower()
    if extension not in MIME_BY_EXTENSION:
        raise ValueError("Разрешены только фотографии JPG, PNG или WebP.")
    if not content or len(content) > MAX_IMAGE_BYTES:
        raise ValueError("Размер фотографии должен быть от 1 байта до 8 МБ.")

    settings = _settings()
    filename = f"{uuid.uuid4().hex}{extension}"
    if settings is None:
        upload_dir = ARTIFACT_DIR / "static" / "uploads"
        upload_dir.mkdir(parents=True, exist_ok=True)
        (upload_dir / filename).write_bytes(content)
        return f"/static/uploads/{filename}"

    bucket, access_key, secret_key, prefix = settings
    key = f"{prefix}/{filename}"
    try:
        _s3_client(access_key, secret_key).put_object(
            Bucket=bucket,
            Key=key,
            Body=content,
            ContentType=MIME_BY_EXTENSION[extension],
            ACL="public-read",
        )
    except Exception as exc:
        logger.exception("Yandex Object Storage photo upload failed")
        raise PhotoStorageError(
            "Не удалось загрузить фотографию в Yandex Object Storage. "
            "Проверьте настройки бакета и ключей доступа."
        ) from exc

    return f"{S3_ENDPOINT}/{quote(bucket, safe='')}/{quote(key, safe='/')}"


def delete_vehicle_photo(photo_url: str) -> None:
    photo_url = (photo_url or "").strip()
    if photo_url.startswith("/static/uploads/"):
        filename = Path(photo_url).name
        if filename and filename == photo_url.rsplit("/", 1)[-1]:
            (ARTIFACT_DIR / "static" / "uploads" / filename).unlink(missing_ok=True)
        return

    try:
        settings = _settings()
    except PhotoStorageError:
        logger.warning("Yandex Object Storage settings are incomplete; skipping old photo cleanup")
        return
    if settings is None:
        return
    bucket, access_key, secret_key, prefix = settings
    parsed = urlsplit(photo_url)
    expected_prefix = f"/{bucket}/{prefix}/"
    if parsed.scheme != "https" or parsed.netloc != S3_PUBLIC_HOST:
        return
    decoded_path = unquote(parsed.path)
    if not decoded_path.startswith(expected_prefix):
        return
    key = decoded_path.lstrip("/").split("/", 1)[1]
    try:
        _s3_client(access_key, secret_key).delete_object(Bucket=bucket, Key=key)
    except Exception:
        # A stale remote image should not make a successful profile update fail.
        logger.warning("Could not remove replaced Yandex Object Storage photo")
