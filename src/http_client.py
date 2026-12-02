"""One shared HTTP client for the whole process.

`httpx.get(...)` builds a new client for every call, and each one loads a fresh
SSL context with the full certificate bundle, even for a plain http://localhost
URL. Freed or not, that memory doesn't come back: the Signal bot polls every
5 seconds and grew ~60 MB every 10 minutes until the tray restarted it (every
~4 hours), and the tray's health checks pushed it to ~2.5 GB. A shared client
keeps one SSL context and one connection pool, so memory stays flat.

Use `http_client.get/post/request` exactly like the `httpx` functions; the
exceptions are still `httpx`'s. The client is thread-safe. Its defaults (5 s
timeout, no redirects) match `httpx.get`'s, and most callers pass a timeout.
"""

import httpx

_client = httpx.Client()


def get(url, **kwargs) -> httpx.Response:
    return _client.get(url, **kwargs)


def post(url, **kwargs) -> httpx.Response:
    return _client.post(url, **kwargs)


def request(method, url, **kwargs) -> httpx.Response:
    return _client.request(method, url, **kwargs)
