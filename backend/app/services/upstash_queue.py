"""Upstash Redis client (HTTPS REST or rediss:// URL) with in-memory fallback for fast job queuing."""
from __future__ import annotations

import json
import logging
import os
import threading
import urllib.request
from typing import Any

logger = logging.getLogger(__name__)

class UpstashQueue:
    def __init__(self) -> None:
        self.rest_url = (os.getenv("UPSTASH_REDIS_REST_URL") or "").rstrip("/")
        self.rest_token = os.getenv("UPSTASH_REDIS_REST_TOKEN") or ""
        self.redis_url = os.getenv("REDIS_URL") or ""
        self._mem: dict[str, str] = {}
        self._lists: dict[str, list[str]] = {}
        self._lock = threading.Lock()
        self._client = None

    @property
    def mode(self) -> str:
        if self.rest_url and self.rest_token:
            return "upstash-rest"
        if self.redis_url:
            return "redis-url"
        return "memory"

    def _rest(self, cmd: list[Any]) -> Any:
        req = urllib.request.Request(
            self.rest_url,
            data=json.dumps(cmd).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.rest_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body.get("result")

    def _get_redis(self):
        if self._client is not None:
            return self._client
        import redis
        self._client = redis.from_url(self.redis_url, decode_responses=True, socket_timeout=5)
        return self._client

    def set_json(self, key: str, value: dict[str, Any], ex: int = 86400) -> None:
        raw = json.dumps(value, default=str)
        try:
            if self.mode == "upstash-rest":
                self._rest(["SET", key, raw, "EX", ex])
                return
            if self.mode == "redis-url":
                self._get_redis().set(key, raw, ex=ex)
                return
        except Exception as exc:
            logger.warning("Redis SET fallback for %s: %s", key, exc)
        with self._lock:
            self._mem[key] = raw

    def get_json(self, key: str) -> dict[str, Any] | None:
        raw = None
        try:
            if self.mode == "upstash-rest":
                raw = self._rest(["GET", key])
            elif self.mode == "redis-url":
                raw = self._get_redis().get(key)
        except Exception as exc:
            logger.warning("Redis GET fallback for %s: %s", key, exc)
        if raw is None:
            with self._lock:
                raw = self._mem.get(key)
        if not raw:
            return None
        return json.loads(raw) if isinstance(raw, str) else raw

    def enqueue(self, queue_name: str, payload: dict[str, Any]) -> int:
        raw = json.dumps(payload, default=str)
        try:
            if self.mode == "upstash-rest":
                return int(self._rest(["LPUSH", queue_name, raw]) or 1)
            if self.mode == "redis-url":
                return int(self._get_redis().lpush(queue_name, raw))
        except Exception as exc:
            logger.warning("Redis LPUSH fallback: %s", exc)
        with self._lock:
            q = self._lists.setdefault(queue_name, [])
            q.insert(0, raw)
            return len(q)

    def dequeue(self, queue_name: str) -> dict[str, Any] | None:
        raw = None
        try:
            if self.mode == "upstash-rest":
                raw = self._rest(["RPOP", queue_name])
            elif self.mode == "redis-url":
                raw = self._get_redis().rpop(queue_name)
        except Exception as exc:
            logger.warning("Redis RPOP fallback: %s", exc)
        if raw is None:
            with self._lock:
                q = self._lists.get(queue_name)
                if q:
                    raw = q.pop()
        if not raw:
            return None
        return json.loads(raw) if isinstance(raw, str) else raw

upstash_queue = UpstashQueue()
