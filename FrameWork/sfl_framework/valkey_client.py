import json
import os
import redis

r = redis.Redis(host=os.environ.get("VALKEY_HOST", "valkey"), port=6379, decode_responses=True)


def client_key(client_id: str, name: str) -> str:
    return f"{client_id}:{name}"


def agg_key(local_id: str, name: str) -> str:
    return f"{local_id}:{name}"


def read(key: str) -> dict:
    value = r.get(key)
    if value is None:
        return None
    return json.loads(value)


def write(key: str, value: dict):
    r.set(key, json.dumps(value))


def read_raw(key: str) -> str:
    return r.get(key)


def delete(*keys):
    if keys:
        r.delete(*keys)


def incr(key: str) -> int:
    return r.incr(key)

def set_once(key: str, value):
    r.setnx(key, value)

def try_lock(key: str) -> bool:
    return bool(r.setnx(key, "1"))

def scan(pattern: str):
    return list(r.scan_iter(pattern))

def hset(key, field, value):
    r.hset(key, field, json.dumps(value))


def hgetall(key):
    result = {}
    for field, value in r.hgetall(key).items():
        result[field] = json.loads(value)
    return result


def hlen(key):
    return r.hlen(key)



def append_record(key, value):
    r.rpush(key, json.dumps(value))


def read_records(key):
    return [json.loads(value) for value in r.lrange(key, 0, -1)]
