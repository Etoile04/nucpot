"""Contract tests: offsite redis lane <-> prod compose publish (NFM-6089).

The nightly off-site backup failed two consecutive nights (2026-11-29/30,
fail=1 redis-rdb-pull-failed) because the two sides of the redis snapshot
stage drifted apart across #1574 (NFM-1212): the compose publish was
removed and the ship script was moved onto a prod-network join that the
g2 daemon policy (ADR-013 G5 / NFM-4270) refuses on the host. These tests
pin the reconciled contract so neither side can silently regress:

- compose publishes redis LOOPBACK-ONLY (``127.0.0.1`` bind — keeps
  NFM-1212's zero LAN/tailnet exposure), never ``0.0.0.0``/``::``
- the ship script pulls over ``host.docker.internal`` from the default
  bridge — a ``--network`` prod join is g2-blocked and must never return
- the script's publish port matches the compose publish default
- the compose comment names the lane script it serves (documented pairing)

Offline, stdlib-only: reads the two files, no docker, no network.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_COMPOSE = _REPO_ROOT / "docker-compose.prod.yml"
_SHIP = _REPO_ROOT / "scripts/host/offsite-backup/nfm-6018-z203-offsite.sh"

_LANE_SCRIPT_NAME = "nfm-6018-z203-offsite.sh"


def _redis_service_block() -> str:
    """Return the ``redis:`` service block (4-space-indented) from prod compose."""
    lines = _COMPOSE.read_text(encoding="utf-8").splitlines()
    starts = [i for i, ln in enumerate(lines) if ln.rstrip() == "  redis:"]
    if not starts:
        pytest.fail("no 'redis:' service found in docker-compose.prod.yml")
    block: list[str] = []
    for ln in lines[starts[0] + 1:]:
        if ln.strip() and not ln.startswith("    "):
            break
        block.append(ln)
    return "\n".join(block)


def test_compose_publishes_redis_loopback_only() -> None:
    """The publish must exist and bind 127.0.0.1 only (NFM-1212 + NFM-6089)."""
    block = _redis_service_block()
    quoted = re.findall(r'^\s*-\s*"([^"]+)"\s*$', block, flags=re.MULTILINE)
    redis_ports = [p for p in quoted if p.endswith(":6379")]
    assert redis_ports, (
        "redis host publish missing — the offsite lane's host.docker.internal "
        "pull has nothing to connect to (NFM-6089 failure class: "
        "redis-rdb-pull-failed / Connection refused, night of 2026-11-30)"
    )
    for p in redis_ports:
        assert p.startswith("127.0.0.1:"), (
            f"redis publish must be loopback-only, got {p!r} "
            "(NFM-1212: no LAN/tailnet exposure)"
        )


def test_ship_script_pulls_via_docker_internal_not_prod_network() -> None:
    """Pull must ride host.docker.internal; no g2-blocked prod-network join."""
    script = _SHIP.read_text(encoding="utf-8")
    assert "--network" not in script, (
        "ship script must not join any docker network — nfm-g2 (ADR-013 G5 / "
        "NFM-4270) refuses non-sanctioned `docker run` on prod networks "
        "(NFM-6089 night of 2026-11-29: redis-rdb-pull-failed)"
    )
    assert "-h host.docker.internal" in script, (
        "ship script must pull the RDB via host.docker.internal (the "
        "loopback publish path)"
    )
    assert "--rdb" in script, (
        "ship script must keep the fork-consistent --rdb snapshot"
    )


def test_ship_script_port_matches_compose_default() -> None:
    """Drift guard: script port == compose publish default (both 6380)."""
    script = _SHIP.read_text(encoding="utf-8")
    m = re.search(r'^REDIS_HOST_PORT="(\d+)"', script, flags=re.MULTILINE)
    assert m, "REDIS_HOST_PORT definition missing from ship script"
    script_port = m.group(1)

    block = _redis_service_block()
    c = re.search(r'"127\.0\.0\.1:\$\{PROD_REDIS_HOST_PORT:-(\d+)\}:6379"', block)
    assert c, (
        "compose loopback publish line with PROD_REDIS_HOST_PORT default "
        "missing"
    )
    compose_port = c.group(1)

    assert script_port == compose_port, (
        f"ship script port ({script_port}) != compose publish default "
        f"({compose_port}) — the pull would fail with Connection refused "
        "(NFM-6089 night of 2026-11-30)"
    )


def test_compose_still_references_lane_contract() -> None:
    """The compose comment must name the lane script it serves."""
    block = _redis_service_block()
    assert _LANE_SCRIPT_NAME in block, (
        "compose redis comment should reference the offsite lane script — "
        "this pairing is the contract NFM-6089 had to reconstruct from logs"
    )
