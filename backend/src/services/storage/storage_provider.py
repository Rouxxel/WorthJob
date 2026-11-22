"""
#############################################################################
### Storage providers file
###
### @file storage_provider.py
### @author WorthJob team
### @date 2026
#############################################################################

Private object storage for CV files (PRD §12.4, ADR-015).

* ``StorageProvider`` protocol: ``put``, ``get``, ``delete``, ``check``.
* ``LocalStorage``: files under ``LOCAL_STORAGE_ROOT`` (tests, CI, offline).
  Keys are validated and resolved inside the root, so a key can never escape it.
* ``SupabaseStorage``: the private ``cv-documents`` bucket through Supabase's
  S3-compatible endpoint (``boto3``, path-style addressing, server-side keys
  only). boto3 is synchronous, so calls run in a worker thread.

Keys are random (``cv/{user_id}/{uuid}.pdf``) and files are never exposed
through public URLs.
"""

# Native imports
import asyncio
import re
import uuid
from pathlib import Path
from typing import Optional, Protocol

# Other files imports
from src.core_specs.configuration.settings import get_settings

"""VARIABLES-----------------------------------------------------------"""
_KEY = re.compile(r"^cv/[0-9a-f-]{36}/[0-9a-f-]{36}\.pdf$")


class StorageError(Exception):
    """Storage is unavailable or the operation failed (message is safe to log)."""


def new_cv_key(user_id: uuid.UUID) -> str:
    """Random, non-guessable storage key for a user's CV."""
    return f"cv/{user_id}/{uuid.uuid4()}.pdf"


def _check_key(key: str) -> str:
    if not _KEY.match(key):
        raise StorageError("invalid storage key")
    return key


class StorageProvider(Protocol):
    """Private object storage."""

    name: str

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Store ``data`` under ``key``."""

    async def get(self, key: str) -> bytes:
        """Return the object's bytes."""

    async def delete(self, key: str) -> None:
        """Delete the object (no error if it doesn't exist)."""

    async def check(self) -> bool:
        """True when the storage is reachable."""


class LocalStorage:
    """
    Files on the local disk.

    Parameters:
        root (str | Path): Base folder (created on first write).
    """

    name = "local"

    def __init__(self, root: str | Path):
        self._root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self._root / _check_key(key)).resolve()
        if self._root not in path.parents:
            raise StorageError("key escapes storage root")
        return path

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Write the file (parent folders created)."""
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(path.write_bytes, data)

    async def get(self, key: str) -> bytes:
        """Read the file."""
        path = self._path(key)
        if not path.is_file():
            raise StorageError("object not found")
        return await asyncio.to_thread(path.read_bytes)

    async def delete(self, key: str) -> None:
        """Remove the file if present."""
        self._path(key).unlink(missing_ok=True)

    async def check(self) -> bool:
        """The root can be created and written."""
        try:
            self._root.mkdir(parents=True, exist_ok=True)
            return True
        except OSError:
            return False


class SupabaseStorage:
    """
    Supabase Storage via its S3-compatible API.

    Parameters:
        endpoint (str): ``https://<ref>.storage.supabase.co/storage/v1/s3``.
        region (str): Project region, for example ``eu-west-1``.
        access_key_id (str): S3 access key id (backend only).
        secret_access_key (str): S3 secret (backend only).
        bucket (str): Private bucket name.
        client (object | None): Injectable boto3-compatible client (tests).
    """

    name = "supabase"

    def __init__(
        self,
        endpoint: str,
        region: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
        client: Optional[object] = None,
    ):
        self._bucket = bucket
        if client is None:
            import boto3  # pylint: disable=import-outside-toplevel
            from botocore.config import Config  # pylint: disable=import-outside-toplevel

            client = boto3.client(
                "s3",
                endpoint_url=endpoint,
                region_name=region,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                config=Config(
                    s3={"addressing_style": "path"},
                    connect_timeout=10,
                    read_timeout=30,
                    retries={"max_attempts": 2},
                ),
            )
        self._client = client

    async def _call(self, method: str, **kwargs):
        try:
            return await asyncio.to_thread(
                getattr(self._client, method), Bucket=self._bucket, **kwargs
            )
        except Exception as exc:  # pylint: disable=broad-exception-caught
            raise StorageError(f"{method} failed: {type(exc).__name__}") from None

    async def put(self, key: str, data: bytes, content_type: str) -> None:
        """Upload the object (private; no ACL or public URL)."""
        await self._call("put_object", Key=_check_key(key), Body=data, ContentType=content_type)

    async def get(self, key: str) -> bytes:
        """Download the object."""
        response = await self._call("get_object", Key=_check_key(key))
        return await asyncio.to_thread(response["Body"].read)

    async def delete(self, key: str) -> None:
        """Delete the object."""
        await self._call("delete_object", Key=_check_key(key))

    async def check(self) -> bool:
        """``HeadBucket`` succeeds (bucket exists and keys are valid)."""
        try:
            await self._call("head_bucket")
            return True
        except StorageError:
            return False


def get_storage() -> StorageProvider:
    """Return the configured storage provider (``STORAGE_BACKEND``)."""
    settings = get_settings()
    if settings.storage_backend == "supabase":
        missing = [
            name
            for name, value in (
                ("SUPABASE_STORAGE_S3_ENDPOINT", settings.supabase_storage_s3_endpoint),
                ("SUPABASE_STORAGE_S3_REGION", settings.supabase_storage_s3_region),
                ("SUPABASE_STORAGE_S3_ACCESS_KEY_ID", settings.supabase_storage_s3_access_key_id),
                (
                    "SUPABASE_STORAGE_S3_SECRET_ACCESS_KEY",
                    settings.supabase_storage_s3_secret_access_key,
                ),
            )
            if not value
        ]
        if missing:
            raise StorageError(f"Supabase storage is not configured: {', '.join(missing)}")
        return SupabaseStorage(
            endpoint=settings.supabase_storage_s3_endpoint,
            region=settings.supabase_storage_s3_region,
            access_key_id=settings.supabase_storage_s3_access_key_id.get_secret_value(),
            secret_access_key=settings.supabase_storage_s3_secret_access_key.get_secret_value(),
            bucket=settings.supabase_storage_bucket,
        )
    return LocalStorage(settings.local_storage_root)
