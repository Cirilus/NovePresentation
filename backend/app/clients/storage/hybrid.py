from __future__ import annotations

from pathlib import Path

import boto3
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.clients.storage.base import ObjectNotFoundError, ObjectStorageClient, ObjectStorageError


class HybridObjectStorageClient(ObjectStorageClient):
    def __init__(
        self,
        *,
        endpoint_url: str | None,
        region_name: str,
        access_key_id: str | None,
        secret_access_key: str | None,
        bucket_name: str,
        local_fallback_dir: str,
        force_path_style: bool = True,
    ) -> None:
        self._bucket_name = bucket_name.strip()
        self._local_base = Path(local_fallback_dir).resolve()
        self._local_base.mkdir(parents=True, exist_ok=True)

        self._client = None
        self._garage_enabled = bool(
            endpoint_url and self._bucket_name and access_key_id and secret_access_key
        )

        if self._garage_enabled:
            s3_config = {"addressing_style": "path"} if force_path_style else None
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                region_name=region_name,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                config=Config(signature_version="s3v4", s3=s3_config),
            )

    @property
    def remote_enabled(self) -> bool:
        return self._garage_enabled

    @property
    def garage_enabled(self) -> bool:
        return self._garage_enabled

    def ensure_bucket(self) -> None:
        if not self._client:
            return

        try:
            self._client.head_bucket(Bucket=self._bucket_name)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code") or "")
            if code in {"404", "NoSuchBucket", "NotFound"}:
                self._client.create_bucket(Bucket=self._bucket_name)
                return
            raise ObjectStorageError(f"Garage bucket check failed: {code}") from exc
        except BotoCoreError as exc:
            raise ObjectStorageError("Garage bucket check failed") from exc

    def put_bytes(self, key: str, payload: bytes, *, content_type: str) -> None:
        if self._client:
            try:
                self._client.put_object(
                    Bucket=self._bucket_name,
                    Key=key,
                    Body=payload,
                    ContentType=content_type,
                )
                return
            except (ClientError, BotoCoreError):
                # Keep service available in local environments: fallback to FS.
                pass

        local_path = self._resolve_local_path(key)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_bytes(payload)

    def get_bytes(self, key: str) -> bytes:
        if self._client:
            try:
                response = self._client.get_object(Bucket=self._bucket_name, Key=key)
                body = response["Body"].read()
                return bytes(body)
            except ClientError as exc:
                code = str(exc.response.get("Error", {}).get("Code") or "")
                if code not in {"NoSuchKey", "404", "NotFound"}:
                    # For transient or auth errors try fallback copy if available.
                    pass
            except BotoCoreError:
                pass

        local_path = self._resolve_local_path(key)
        if not local_path.exists():
            raise ObjectNotFoundError(key)
        return local_path.read_bytes()

    def _resolve_local_path(self, key: str) -> Path:
        normalized = key.strip().lstrip("/")
        safe_parts = [part for part in normalized.split("/") if part and part not in {".", ".."}]
        return self._local_base.joinpath(*safe_parts)
