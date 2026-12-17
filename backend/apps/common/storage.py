"""
Encrypted file storage: a local directory (Docker volume) by default, or any S3-compatible service.

Objects are encrypted with AES-256-GCM before they leave the process, so the
storage layer (and anything that copies it, e.g. backups) only sees ciphertext.
With S3 storage, enable the provider's server-side encryption as a second layer.
"""
from functools import lru_cache
from pathlib import Path

from django.conf import settings

from . import crypto


class LocalStorage:
    def __init__(self, root: Path):
        self.root = Path(root)

    def _path(self, bucket, key):
        p = (self.root / bucket / key).resolve()
        if not str(p).startswith(str(self.root.resolve())):
            raise ValueError("Invalid object key")
        return p

    def put(self, bucket, key, data: bytes):
        p = self._path(bucket, key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def get(self, bucket, key) -> bytes:
        return self._path(bucket, key).read_bytes()

    def delete(self, bucket, key):
        p = self._path(bucket, key)
        if p.exists():
            p.unlink()

    def exists(self, bucket, key):
        return self._path(bucket, key).exists()

    def usage_bytes(self, bucket, prefix=""):
        base = self.root / bucket / prefix
        if not base.exists():
            return 0
        return sum(f.stat().st_size for f in base.rglob("*") if f.is_file())


class S3Storage:
    def __init__(self):
        import boto3

        self.client = boto3.client(
            "s3",
            endpoint_url=settings.S3_ENDPOINT_URL or None,
            aws_access_key_id=settings.S3_ACCESS_KEY,
            aws_secret_access_key=settings.S3_SECRET_KEY,
            region_name=settings.S3_REGION,
        )

    def put(self, bucket, key, data: bytes):
        self.client.put_object(Bucket=bucket, Key=key, Body=data)

    def get(self, bucket, key) -> bytes:
        return self.client.get_object(Bucket=bucket, Key=key)["Body"].read()

    def delete(self, bucket, key):
        self.client.delete_object(Bucket=bucket, Key=key)

    def exists(self, bucket, key):
        try:
            self.client.head_object(Bucket=bucket, Key=key)
            return True
        except Exception:  # noqa: BLE001
            return False

    def usage_bytes(self, bucket, prefix=""):
        total = 0
        for page in self.client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix):
            total += sum(o["Size"] for o in page.get("Contents", []))
        return total


@lru_cache(maxsize=1)
def backend():
    if settings.STORAGE_BACKEND == "s3":
        return S3Storage()
    return LocalStorage(settings.LOCAL_STORAGE_ROOT)


def put_encrypted(bucket, key, data: bytes):
    backend().put(bucket, key, crypto.encrypt(data, aad=key.encode()))


def get_decrypted(bucket, key) -> bytes:
    return crypto.decrypt(backend().get(bucket, key), aad=key.encode())
