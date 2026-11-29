from collections.abc import Iterator
from contextlib import contextmanager

from pymongo import MongoClient
from pymongo.database import Database

from app.config import MONGODB_DB_NAME, MONGODB_URI

_client: MongoClient | None = None


def get_mongo_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(MONGODB_URI)
    return _client


def get_db() -> Database:
    return get_mongo_client()[MONGODB_DB_NAME]


@contextmanager
def mongo_client_lifecycle() -> Iterator[MongoClient]:
    client = get_mongo_client()
    try:
        yield client
    finally:
        client.close()
        global _client
        _client = None


def close_mongo_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
