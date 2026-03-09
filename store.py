"""
store.py — In-memory key/value store with semantic search.

API used by the rest of the project:
    store.put(namespace, key, value)
    store.get(namespace, key)          → _Item  (.value is a dict)
    store.search(namespace, query, limit=3) → list[_Item]
"""
from embeddings import embed_query
import numpy as np


class _Item:
    """Wrapper so callers can do  item.value['key']  just like before."""
    def __init__(self, value: dict):
        self.value = value


class InMemoryStore:
    def __init__(self):
        self._data: dict = {}   # (namespace_tuple, key) → dict

    def put(self, namespace: tuple, key: str, value: dict) -> None:
        self._data[(namespace, key)] = value

    def get(self, namespace: tuple, key: str) -> _Item:
        return _Item(self._data.get((namespace, key), {}))

    def search(self, namespace: tuple, query: str, limit: int = 3) -> list[_Item]:
        candidates = [
            (k, v) for (ns, k), v in self._data.items() if ns == namespace
        ]
        if not candidates:
            return []
        try:
            q_vec = np.array(embed_query(query), dtype=np.float32)
            scored = []
            for _, val in candidates:
                text  = val.get("text", str(val))
                c_vec = np.array(embed_query(text), dtype=np.float32)
                norm  = np.linalg.norm(q_vec) * np.linalg.norm(c_vec)
                score = float(np.dot(q_vec, c_vec) / norm) if norm > 0 else 0.0
                scored.append((score, val))
            scored.sort(key=lambda x: x[0], reverse=True)
            return [_Item(v) for _, v in scored[:limit]]
        except Exception as exc:
            print(f"[STORE] search error: {exc}")
            return [_Item(v) for _, v in candidates[:limit]]


store = InMemoryStore()
