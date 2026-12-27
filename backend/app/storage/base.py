"""Storage interface. Business code only ever sees this class."""
from __future__ import annotations

import re
from abc import ABC, abstractmethod


class StorageError(Exception):
    pass


class ObjectNotFound(StorageError):
    pass


_KEY = re.compile(r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*\.pdf$")


def check_key(key: str) -> str:
    """Keys are built by the server from UUIDs. Anything else (dots, backslashes, absolute paths) is refused."""
    if not _KEY.fullmatch(key):
        raise StorageError("invalid storage key")
    return key


class Storage(ABC):
    name: str

    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str) -> None: ...

    @abstractmethod
    def read(self, key: str) -> bytes: ...

    @abstractmethod
    def delete(self, key: str) -> None: ...
