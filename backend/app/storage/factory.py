from functools import lru_cache

from app.core.config import get_settings
from app.storage.base import Storage


@lru_cache
def get_storage() -> Storage:
    s = get_settings()
    if s.storage_backend == "s3":
        from app.storage.s3 import S3Storage
        return S3Storage(s.s3_bucket, s.aws_region, s.s3_prefix, s.s3_kms_key_id)
    from app.storage.local import LocalStorage
    return LocalStorage(s.local_storage_dir)
