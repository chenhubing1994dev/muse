"""Pytest session configuration: protect loopback HTTP tests from host proxies."""

from __future__ import annotations

import os
from collections.abc import MutableMapping

LOOPBACK_NO_PROXY_HOSTS: tuple[str, ...] = ("127.0.0.1", "localhost", "::1")


def _merge_no_proxy_value(raw: str | None) -> str:
    entries = [item.strip() for item in (raw or "").split(",") if item.strip()]
    normalized = {item.casefold() for item in entries}
    if "*" in normalized:
        return ",".join(entries)
    for host in LOOPBACK_NO_PROXY_HOSTS:
        candidates = {host.casefold()}
        if host == "::1":
            candidates.add("[::1]")
        if normalized.isdisjoint(candidates):
            entries.append(host)
            normalized.add(host.casefold())
    return ",".join(entries)


def ensure_loopback_no_proxy(
    environ: MutableMapping[str, str] | None = None,
) -> dict[str, str]:
    target = os.environ if environ is None else environ
    applied: dict[str, str] = {}
    for key in ("NO_PROXY", "no_proxy"):
        merged = _merge_no_proxy_value(target.get(key))
        target[key] = merged
        applied[key] = merged
    return applied


ensure_loopback_no_proxy()


def pytest_configure(config: object) -> None:
    del config
    ensure_loopback_no_proxy()


def pytest_runtest_setup(item: object) -> None:
    del item
    ensure_loopback_no_proxy()
