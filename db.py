"""
db.py — MongoDB-backed user cache.
so the rest of the code stays the same.
"""
from pymongo import MongoClient
from dotenv import load_dotenv
import os

load_dotenv()

_client     = MongoClient(os.getenv("MONGODB_URI"))
_db         = _client[os.getenv("MONGODB_DB")]
_collection = _db["user_cache"]


class _UserCache:
    """
    Key → value store backed by MongoDB.
    Keys follow the pattern  "user:<email>"
    Values are user_id strings from osTicket.
    """

    def set(self, key: str, value: str) -> None:
        _collection.update_one(
            {"_id": key},
            {"$set": {"_id": key, "value": value}},
            upsert=True,
        )
        print(f"[MONGODB] stored  {key} → {value}")

    def get(self, key: str) -> str | None:
        doc = _collection.find_one({"_id": key}, {"value": 1, "_id": 0})
        if doc:
            print(f"[MONGODB] fetched {key} → {doc['value']}")
            return doc["value"]
        return None


user_cache = _UserCache()
