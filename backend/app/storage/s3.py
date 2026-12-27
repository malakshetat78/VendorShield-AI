"""Amazon S3 adapter. Credentials come from the standard AWS chain (the EC2 instance role), never from settings."""
from __future__ import annotations

from app.storage.base import ObjectNotFound, Storage, StorageError, check_key


class S3Storage(Storage):
    name = "s3"

    def __init__(self, bucket: str, region: str, prefix: str = "", kms_key_id: str = "", client=None) -> None:
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("s3", region_name=region, config=Config(
                connect_timeout=5, read_timeout=30, retries={"max_attempts": 3, "mode": "standard"}))
        self.client, self.bucket, self.prefix, self.kms_key_id = client, bucket, prefix.strip("/"), kms_key_id

    def _key(self, key: str) -> str:
        check_key(key)
        return f"{self.prefix}/{key}" if self.prefix else key

    def _call(self, op: str, **kwargs):
        from botocore.exceptions import BotoCoreError, ClientError
        try:
            return getattr(self.client, op)(Bucket=self.bucket, **kwargs)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code in ("NoSuchKey", "404"):
                raise ObjectNotFound(kwargs.get("Key", "")) from exc
            raise StorageError(f"S3 {op} failed: {code}") from exc
        except BotoCoreError as exc:
            raise StorageError(f"S3 {op} failed: {type(exc).__name__}") from exc

    def save(self, key: str, data: bytes, content_type: str) -> None:
        sse = ({"ServerSideEncryption": "aws:kms", "SSEKMSKeyId": self.kms_key_id} if self.kms_key_id
               else {"ServerSideEncryption": "AES256"})
        self._call("put_object", Key=self._key(key), Body=data, ContentType=content_type, **sse)

    def read(self, key: str) -> bytes:
        return self._call("get_object", Key=self._key(key))["Body"].read()

    def delete(self, key: str) -> None:
        self._call("delete_object", Key=self._key(key))
