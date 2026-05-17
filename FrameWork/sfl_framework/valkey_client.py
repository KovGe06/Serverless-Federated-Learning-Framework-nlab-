"""Valkey helpers for SFL Framework.

All Valkey access goes through these functions.
Key naming lives here via client_key() and agg_key().

    client_key("client-1", "data:processed")   →  "client-1:data:processed"
    agg_key("local-agg-1", "pending_weights")  →  "local-agg-1:pending_weights"
"""
import json
import os
import redis

_r = redis.Redis(
    host=os.environ.get("VALKEY_HOST", "valkey.default.svc.cluster.local"),
    port=6379,
    decode_responses=True,
)

# ── Key builders ──────────────────────────────────────────────────────────────

def client_key(client_id: str, resource: str) -> str:
    return f"{client_id}:{resource}"

def agg_key(local_id: str, resource: str) -> str:
    return f"{local_id}:{resource}"


# ── JSON read / write / delete ────────────────────────────────────────────────

def read(key: str) -> dict | None:
    raw = _r.get(key)
    return json.loads(raw) if raw else None

def write(key: str, value: dict) -> None:
    _r.set(key, json.dumps(value))

def delete(*keys: str) -> None:
    if keys:
        _r.delete(*keys)


# ── Counter & lock ────────────────────────────────────────────────────────────

def incr(key: str) -> int:
    return _r.incr(key)

def try_lock(key: str) -> bool:
    """Atomic setnx – returns True if the lock was acquired."""
    return bool(_r.setnx(key, "1"))


# ── Hash (pending weights) ────────────────────────────────────────────────────

def hset(key: str, field: str, value: dict) -> None:
    _r.hset(key, field, json.dumps(value))

def hgetall(key: str) -> dict:
    return {k: json.loads(v) for k, v in _r.hgetall(key).items()}

def hlen(key: str) -> int:
    return _r.hlen(key)


# ── List (metrics) ────────────────────────────────────────────────────────────

def append_record(key: str, value: dict, max_len: int = 200) -> None:
    pipe = _r.pipeline()
    pipe.rpush(key, json.dumps(value))
    pipe.ltrim(key, -max_len, -1)
    pipe.execute()

def read_records(key: str, start: int = 0, end: int = -1) -> list:
    return [json.loads(r) for r in _r.lrange(key, start, end) if r]


# ── Misc ──────────────────────────────────────────────────────────────────────

def set_once(key: str, value: str) -> None:
    """Set only if the key does not already exist."""
    if not _r.exists(key):
        _r.set(key, value)

def read_raw(key: str) -> str | None:
    return _r.get(key)

def scan(pattern: str) -> list:
    return _r.keys(pattern)
