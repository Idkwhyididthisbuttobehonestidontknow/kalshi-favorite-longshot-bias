"""Minimal read-only client for Kalshi's public market-data API (no auth needed)."""
from __future__ import annotations

import threading
import time
from typing import Iterator

import requests

BASE_URL = "https://api.elections.kalshi.com/trade-api/v2"


class KalshiClient:
    def __init__(self, base_url: str = BASE_URL, min_interval: float = 0.1,
                 timeout: float = 30.0, max_retries: int = 5):
        self.base_url = base_url.rstrip("/")
        self.min_interval = min_interval    # stay well under the public read rate limit
        self.timeout = timeout
        self.max_retries = max_retries
        self._last = 0.0
        self._lock = threading.Lock()
        self._local = threading.local()

    @property
    def session(self) -> requests.Session:
        # one Session per thread; the rate limiter below is shared across threads
        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
            self._local.session.headers["Accept"] = "application/json"
        return self._local.session

    def _throttle(self):
        with self._lock:
            now = time.monotonic()
            slot = max(now, self._last + self.min_interval)
            self._last = slot
        if slot > now:
            time.sleep(slot - now)

    def get(self, path: str, params: dict | None = None) -> dict:
        url = f"{self.base_url}/{path.lstrip('/')}"
        for attempt in range(self.max_retries):
            self._throttle()
            try:
                r = self.session.get(url, params=params, timeout=self.timeout)
            except requests.RequestException:
                if attempt == self.max_retries - 1:
                    raise
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()
        raise RuntimeError(f"GET {url} failed after {self.max_retries} attempts")

    def paginate(self, path: str, key: str, params: dict | None = None,
                 max_items: int | None = None) -> Iterator[dict]:
        params = dict(params or {})
        n = 0
        while True:
            data = self.get(path, params)
            for item in data.get(key, []) or []:
                yield item
                n += 1
                if max_items is not None and n >= max_items:
                    return
            cursor = data.get("cursor")
            if not cursor:
                return
            params["cursor"] = cursor
