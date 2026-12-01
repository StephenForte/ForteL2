#!/usr/bin/env python3
"""One-shot ForteL2 pipeline health snapshot → JSON (stdlib only).

Mirrors the pipeline viewer panels (sequencer / batcher / proposer / aggregate)
as a single static capture — no browser, no polling loop.

Usage:
  python3 scripts/pipeline-snapshot.py
  python3 scripts/pipeline-snapshot.py -o /tmp/fortel2-health.json
  FORTEL2_ENV=.env.sepolia python3 scripts/pipeline-snapshot.py -o snapshot.json

Reads FORTEL2_ENV (basename or path) → .env → .env.example under the repo root.
Does not print private keys. L1 RPC URLs are redacted in the JSON output.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

# Sepolia: 60 L1 blocks ≈ 12 min, ≥2 batch cycles at the measured ~360 s median (D-0141).
# Assigned, not derived — a 8-block (~96 s) window missed a healthy 360 s batcher
# on ~3/4 of daily snapshots.
L1_SCAN_BLOCKS = 60
L2_WINDOW_BLOCKS = 15

# Closed set written on batcher.verdict (additive; existing keys are frozen).
BATCHER_VERDICT_HEALTHY = "healthy"
BATCHER_VERDICT_NO_POSTS = "no-posts"

# Closed set written on proposer.verdict (additive; existing keys are frozen).
# "unknown" is the point of D-0142: a verdict that collapses "could not tell"
# into "healthy" recreates the exact silent-failure class this closes.
PROPOSER_VERDICT_HEALTHY = "healthy"
PROPOSER_VERDICT_OVERDUE = "overdue"
PROPOSER_VERDICT_UNKNOWN = "unknown"

# Assigned, not derived (D-0142): observed live jitter is ~2 min across
# consecutive 8h proposals, so 2 h is roughly 60x the worst observed slack —
# generous without waiting a whole extra cycle.
PROPOSER_OVERDUE_GRACE_SECS = 2 * 3600

# SuperFaultDisputeGame. l2SequenceNumber is an L2 timestamp, not a block.
SUPER_ROOT_GAME_TYPES = {5, 9}
# l2BlockNumber() / l2SequenceNumber()
_L2_BLOCK_NUMBER_SELECTOR = "0x8b85902b"
_L2_SEQUENCE_NUMBER_SELECTOR = "0x99735e32"

# Nightly dev-sleep window, America/Los_Angeles (D-0144). The installed
# launchd jobs are the source of truth — sleep StartCalendarInterval is the
# start, wake is the end — not these defaults. The defaults apply only when
# those plists are absent or unparseable, and dev_sleep_window() labels that
# source "default" so a reader can tell an assumption from a measurement.
# Independently reimplemented in scripts/alert-watch.sh (two processes, no
# shared import). The boundaries are read, not copied; do not reintroduce a
# second hardcoded window.
_DEV_SLEEP_TZ = "America/Los_Angeles"
_DEV_SLEEP_DEFAULT_START_MIN = 23 * 60 + 45  # 23:45
_DEV_SLEEP_DEFAULT_END_MIN = 15  # 00:15
_DEV_SLEEP_LABEL_SLEEP = "com.steve.fortel2-sleep"
_DEV_SLEEP_LABEL_WAKE = "com.steve.fortel2-wake"
_DEV_SLEEP_CACHE: tuple[str, dict[str, Any]] | None = None

_DURATION_RE = re.compile(r"^(\d+)(h|m|s)$")


def load_env_file(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip().strip("'").strip('"')
        if key:
            out[key] = val
    return out


def resolve_env_path() -> Path:
    fortel2_env = os.environ.get("FORTEL2_ENV", "").strip()
    if fortel2_env:
        p = Path(fortel2_env)
        if not p.is_absolute():
            p = ROOT / fortel2_env
        if not p.is_file():
            raise SystemExit(f"ERROR: FORTEL2_ENV not found: {p}")
        return p
    for name in (".env", ".env.example"):
        p = ROOT / name
        if p.is_file():
            return p
    raise SystemExit(f"ERROR: no .env / .env.example under {ROOT}")


def env_get(env: dict[str, str], key: str, default: str = "") -> str:
    return os.environ.get(key) or env.get(key) or default


def redact_rpc_url(url: str) -> str:
    if not url:
        return "<empty>"
    p = urllib.parse.urlparse(url)
    netloc = p.hostname or ""
    if p.port:
        netloc = f"{netloc}:{p.port}"
    path = "/…" if p.path and p.path != "/" else ""
    return f"{p.scheme}://{netloc}{path}"


# urllib's default opener supports file://; only allow JSON-RPC over HTTP(S).
_ALLOWED_RPC_SCHEMES = frozenset({"http", "https"})
_HTTP_OPENER = urllib.request.build_opener(
    urllib.request.HTTPHandler(),
    urllib.request.HTTPSHandler(),
)


def require_http_rpc_url(url: str, label: str = "RPC URL") -> str:
    """Reject non-http(s) URLs before urllib (blocks file:// and custom schemes)."""
    if not url or not str(url).strip():
        raise ValueError(f"{label} must be an http(s) URL, got: <empty>")
    scheme = urllib.parse.urlparse(url).scheme.lower()
    if scheme not in _ALLOWED_RPC_SCHEMES:
        raise ValueError(f"{label} must be an http(s) URL, got scheme={scheme!r}")
    return url


def rpc(url: str, method: str, params: list[Any] | None = None, timeout: float = 30.0) -> Any:
    url = require_http_rpc_url(url)
    body = json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or []}
    ).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"content-type": "application/json"},
        method="POST",
    )
    # Restricted opener: no FileHandler / unknown schemes (CWE-939 / dynamic-urllib-use).
    with _HTTP_OPENER.open(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode())
    if "error" in payload and payload["error"]:
        err = payload["error"]
        msg = err.get("message") if isinstance(err, dict) else str(err)
        raise RuntimeError(msg or json.dumps(err))
    return payload.get("result")


def hex_to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int):
        return value
    s = str(value).strip()
    try:
        return int(s, 0)
    except ValueError:
        return None


def is_eth_address(addr: str) -> bool:
    return bool(re.fullmatch(r"0x[0-9a-fA-F]{40}", addr or ""))


def deployments_json_path(root: Path, l2_chain_id: str) -> Path:
    if l2_chain_id == "852":
        return root / "deployments" / "sepolia" / "deployments.json"
    return root / "deployments" / "deployments.json"


def load_rollup_inbox(deploy_dir: Path) -> str:
    rollup = deploy_dir / "rollup.json"
    if not rollup.is_file():
        return ""
    data = json.loads(rollup.read_text())
    return str(data.get("batch_inbox_address") or data.get("batch_inbox") or "")


def load_factory(deployments: Path) -> str:
    if not deployments.is_file():
        return ""
    data = json.loads(deployments.read_text())
    return str(data.get("DisputeGameFactoryProxy") or data.get("disputeGameFactoryProxy") or "")


def age_seconds(ts: Any, now: float | None = None) -> int | None:
    n = hex_to_int(ts) if not isinstance(ts, (int, float)) else int(ts)
    if n is None or n <= 0:
        return None
    now = now or time.time()
    return max(0, int(now) - n)


def parse_duration_seconds(raw: str) -> int | None:
    """Parse the op-proposer duration suffix form ('8h' / '30m' / '12s').

    Returns None on anything unparseable — an unparseable interval must yield
    the "cannot tell" proposer verdict, never a default that silently
    disagrees with what the proposer is actually running (D-0142).
    """
    if not raw:
        return None
    m = _DURATION_RE.match(str(raw).strip())
    if not m:
        return None
    unit_secs = {"h": 3600, "m": 60, "s": 1}[m.group(2)]
    return int(m.group(1)) * unit_secs


# <<<DEV_SLEEP_READER
def _dev_sleep_hhmm(mins: int) -> str:
    hour, minute = divmod(int(mins), 60)
    return "%02d:%02d" % (hour, minute)


def _dev_sleep_plist_minutes(path: str) -> int | None:
    """Hour*60+Minute from StartCalendarInterval.

    Same acceptance rules as scripts/check-launchd.sh plist_calendar: a dict
    or a single-element array of one dict. A missing Hour is a wildcard
    (hourly jobs) and is not a nightly boundary. Anything else is unparseable.
    """
    import plistlib

    try:
        with open(path, "rb") as fh:
            data = plistlib.load(fh)
    except Exception:
        return None
    sci = data.get("StartCalendarInterval") if isinstance(data, dict) else None
    if isinstance(sci, list):
        if len(sci) != 1 or not isinstance(sci[0], dict):
            return None
        sci = sci[0]
    if not isinstance(sci, dict):
        return None
    hour = sci.get("Hour")
    minute = sci.get("Minute", 0)
    if hour is None:
        return None
    try:
        hour = int(hour)
        minute = int(minute)
    except (TypeError, ValueError):
        return None
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return hour * 60 + minute


def _dev_sleep_window_dict(start: int, end: int, source: str, agents_dir: str | None) -> dict[str, Any]:
    # start > end wraps midnight. start == end is empty and must not be
    # treated as a measurement (caller falls back). Duration is derived
    # from the two boundaries — never a restated 3 h 15 m.
    if start == end:
        duration = 0
        wraps = False
    elif start > end:
        duration = (24 * 60 - start + end) * 60
        wraps = True
    else:
        duration = (end - start) * 60
        wraps = False
    return {
        "start_min": start,
        "end_min": end,
        "startLocal": _dev_sleep_hhmm(start),
        "endLocal": _dev_sleep_hhmm(end),
        "tz": _DEV_SLEEP_TZ,
        "source": source,
        "agentsDir": agents_dir,
        "wraps": wraps,
        "duration_sec": duration,
    }


def dev_sleep_window() -> dict[str, Any]:
    """Installed sleep plist = start, wake plist = end.

    FORTEL2_DEV_SLEEP_AGENTS_DIR overrides ~/Library/LaunchAgents (tests
    only; never an env-file key). Absent, unparseable, or equal boundaries
    fall back to the documented default and source "default".
    """
    global _DEV_SLEEP_CACHE
    override = os.environ.get("FORTEL2_DEV_SLEEP_AGENTS_DIR")
    if override:
        agents = override
    else:
        agents = os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents")
    if _DEV_SLEEP_CACHE is not None and _DEV_SLEEP_CACHE[0] == agents:
        return _DEV_SLEEP_CACHE[1]
    sleep_min = _dev_sleep_plist_minutes(
        os.path.join(agents, _DEV_SLEEP_LABEL_SLEEP + ".plist")
    )
    wake_min = _dev_sleep_plist_minutes(
        os.path.join(agents, _DEV_SLEEP_LABEL_WAKE + ".plist")
    )
    if sleep_min is None or wake_min is None or sleep_min == wake_min:
        window = _dev_sleep_window_dict(
            _DEV_SLEEP_DEFAULT_START_MIN,
            _DEV_SLEEP_DEFAULT_END_MIN,
            "default",
            None,
        )
    else:
        window = _dev_sleep_window_dict(sleep_min, wake_min, "launchd", agents)
    _DEV_SLEEP_CACHE = (agents, window)
    return window


def dev_sleep_report() -> dict[str, Any]:
    """JSON-facing view: source is "launchd" or "default", never implied."""
    window = dev_sleep_window()
    return {
        "startLocal": window["startLocal"],
        "endLocal": window["endLocal"],
        "tz": window["tz"],
        "source": window["source"],
        "agentsDir": window["agentsDir"],
    }


def _minutes_in_dev_sleep(mins: int, start: int, end: int) -> bool:
    # Inclusive start, exclusive end. Wrapping (start > end) is the midnight
    # case. The non-wrapping branch is required: `mins >= start or mins < end`
    # is true for most of the day when start < end (D-0144 §7).
    if start == end:
        return False
    if start > end:
        return mins >= start or mins < end
    return mins >= start and mins < end


def in_dev_sleep_window(ts: float) -> bool:
    """True when local clock time is inside the resolved dev-sleep window."""
    try:
        from datetime import datetime
        from zoneinfo import ZoneInfo

        local = datetime.fromtimestamp(float(ts), ZoneInfo(_DEV_SLEEP_TZ))
    except Exception:
        return False
    window = dev_sleep_window()
    mins = local.hour * 60 + local.minute
    return _minutes_in_dev_sleep(mins, window["start_min"], window["end_min"])


def awake_seconds_between(lo: float, hi: float) -> float:
    """Seconds in [lo, hi] excluding every resolved nightly window it overlaps.

    Window length is the span between the two boundaries (wrapping across
    midnight when start > end), however many nights the gap covers (D-0142
    §7). It is not a fixed 3 h 15 m.
    """
    if hi <= lo:
        return 0.0
    try:
        lo_f = float(lo)
        hi_f = float(hi)
    except (TypeError, ValueError):
        return 0.0
    if hi_f <= lo_f:
        return 0.0
    try:
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        tz = ZoneInfo(_DEV_SLEEP_TZ)
        day = datetime.fromtimestamp(lo_f, tz).date() - timedelta(days=1)
        end_day = datetime.fromtimestamp(hi_f, tz).date()
    except Exception:
        return max(0.0, hi_f - lo_f)
    window = dev_sleep_window()
    start_min = window["start_min"]
    end_min = window["end_min"]
    if start_min == end_min:
        return hi_f - lo_f
    sh, sm = divmod(start_min, 60)
    eh, em = divmod(end_min, 60)
    sleep_secs = 0.0
    one_day = timedelta(days=1)
    while day <= end_day:
        try:
            start_dt = datetime(day.year, day.month, day.day, sh, sm, tzinfo=tz)
            if start_min > end_min:
                nxt = day + one_day
                end_dt = datetime(nxt.year, nxt.month, nxt.day, eh, em, tzinfo=tz)
            else:
                end_dt = datetime(day.year, day.month, day.day, eh, em, tzinfo=tz)
        except Exception:
            day += one_day
            continue
        ov_lo = max(lo_f, start_dt.timestamp())
        ov_hi = min(hi_f, end_dt.timestamp())
        if ov_hi > ov_lo:
            sleep_secs += ov_hi - ov_lo
        day += one_day
    return max(0.0, (hi_f - lo_f) - sleep_secs)
# >>>DEV_SLEEP_READER


def proposer_sequence_kind(game_type: int) -> str:
    """Type 9 is a timestamp. Every other type is a block number."""
    if int(game_type) in SUPER_ROOT_GAME_TYPES:
        return "timestamp"
    return "block"


def classify_proposer_sequence(game_type: int, sequence: int | None) -> dict[str, Any]:
    """Additive latest-game fields. Does not touch verdict inputs."""
    kind = proposer_sequence_kind(game_type)
    return {"sequence_number": sequence, "sequence_kind": kind if sequence is not None else None}


def read_proposer_sequence(l1_url: str, proxy: str, game_type: int) -> dict[str, Any]:
    """One eth_call. A failure leaves the sequence unset and does not raise.

    Type 9 calls l2SequenceNumber(). Calling l2BlockNumber() on that game
    reverts, and the value would be a timestamp if it did not.
    """
    kind = proposer_sequence_kind(game_type)
    selector = _L2_SEQUENCE_NUMBER_SELECTOR if kind == "timestamp" else _L2_BLOCK_NUMBER_SELECTOR
    try:
        raw = rpc(l1_url, "eth_call", [{"to": proxy, "data": selector}, "latest"])
        sequence = hex_to_int(raw)
    except Exception:
        sequence = None
    return classify_proposer_sequence(game_type, sequence)


def proposer_verdict(
    game_count: int,
    latest: dict[str, Any] | None,
    interval_secs: int | None,
    now: float | None = None,
) -> str:
    """Closed set (D-0142): healthy / overdue / unknown.

    unknown ("cannot tell") when game_count is 0, latest game details are
    missing, or the configured interval is unparseable — never collapsed into
    healthy, which would reproduce the exact defect this task closes.
    """
    if not game_count or not latest or interval_secs is None:
        return PROPOSER_VERDICT_UNKNOWN
    ts = latest.get("timestamp")
    if ts is None:
        return PROPOSER_VERDICT_UNKNOWN
    now = now if now is not None else time.time()
    awake_age = awake_seconds_between(float(ts), float(now))
    threshold = interval_secs + PROPOSER_OVERDUE_GRACE_SECS
    # Exclusive: exactly at the threshold is still healthy, one second past
    # is overdue (D-0142 §4 P2 / §9 coverage).
    if awake_age > threshold:
        return PROPOSER_VERDICT_OVERDUE
    return PROPOSER_VERDICT_HEALTHY


def scan_from(tip: int, window: int) -> int:
    if tip < 0:
        return 0
    if window <= 0:
        return tip
    return max(0, tip - window + 1)


def snapshot_sequencer(l2_url: str, node_url: str) -> dict[str, Any]:
    status = rpc(node_url, "optimism_syncStatus")
    unsafe = status.get("unsafe_l2") or status.get("unsafeL2") or {}
    safe = status.get("safe_l2") or status.get("safeL2") or {}
    finalized = status.get("finalized_l2") or status.get("finalizedL2") or {}
    unsafe_n = hex_to_int(unsafe.get("number"))
    safe_n = hex_to_int(safe.get("number"))
    finalized_n = hex_to_int(finalized.get("number"))
    lag = None
    if unsafe_n is not None and safe_n is not None:
        lag = unsafe_n - safe_n

    tip = hex_to_int(rpc(l2_url, "eth_blockNumber"))
    intervals: list[int] = []
    if tip is not None:
        start = scan_from(tip, 5)
        prev_ts = None
        for n in range(start, tip + 1):
            block = rpc(l2_url, "eth_getBlockByNumber", [hex(n), False])
            if not block:
                continue
            ts = hex_to_int(block.get("timestamp"))
            if prev_ts is not None and ts is not None and ts > prev_ts:
                intervals.append(ts - prev_ts)
            prev_ts = ts

    avg_interval = None
    if intervals:
        avg_interval = round(sum(intervals) / len(intervals), 2)

    return {
        "unsafe": unsafe_n,
        "safe": safe_n,
        "finalized": finalized_n,
        "lag_unsafe_safe": lag,
        "unsafe_age_sec": age_seconds(unsafe.get("timestamp")),
        "safe_age_sec": age_seconds(safe.get("timestamp")),
        "finalized_age_sec": age_seconds(finalized.get("timestamp")),
        "recent_block_interval_sec": avg_interval,
        "l2_tip": tip,
    }


def batcher_verdict(post_count: int) -> str:
    """Closed set: healthy iff the scan already collected at least one post."""
    if post_count > 0:
        return BATCHER_VERDICT_HEALTHY
    return BATCHER_VERDICT_NO_POSTS


def summarize_batcher(
    start: int,
    tip: int,
    posts: list[dict[str, Any]],
    batcher: str,
    inbox: str,
) -> dict[str, Any]:
    """Build the batcher panel from an already-scanned post list (no RPC).

    Existing keys, types, and null semantics are frozen (D-0141); verdict is additive.
    """
    posts_sorted = sorted(posts, key=lambda p: (p.get("block_number") or 0), reverse=True)
    last = posts_sorted[0] if posts_sorted else None
    cadence = None
    if len(posts_sorted) >= 2:
        gaps = []
        for i in range(len(posts_sorted) - 1):
            newer = posts_sorted[i].get("block_timestamp") or 0
            older = posts_sorted[i + 1].get("block_timestamp") or 0
            if newer > older:
                gaps.append(newer - older)
        if gaps:
            cadence = round(sum(gaps) / len(gaps))
    post_count = len(posts_sorted)
    return {
        "scan_from": start,
        "scan_to": tip,
        "post_count": post_count,
        "last_hash": last.get("hash") if last else None,
        "last_age_sec": last.get("age_sec") if last else None,
        "cadence_sec": cadence,
        "batcher": batcher,
        "inbox": inbox,
        "verdict": batcher_verdict(post_count),
    }


def snapshot_batcher(
    l1_url: str, batcher: str, inbox: str, window: int = L1_SCAN_BLOCKS
) -> dict[str, Any]:
    tip = hex_to_int(rpc(l1_url, "eth_blockNumber"))
    if tip is None:
        raise RuntimeError("eth_blockNumber failed on L1")
    start = scan_from(tip, window)
    batcher_l = batcher.lower()
    inbox_l = inbox.lower()
    posts: list[dict[str, Any]] = []
    for n in range(start, tip + 1):
        block = rpc(l1_url, "eth_getBlockByNumber", [hex(n), True])
        if not block:
            continue
        ts = hex_to_int(block.get("timestamp"))
        for tx in block.get("transactions") or []:
            if not isinstance(tx, dict):
                continue
            frm = (tx.get("from") or "").lower()
            to = (tx.get("to") or "").lower()
            if frm == batcher_l and to == inbox_l:
                posts.append(
                    {
                        "hash": tx.get("hash"),
                        "block_number": n,
                        "block_timestamp": ts,
                        "age_sec": age_seconds(ts),
                    }
                )
    return summarize_batcher(start, tip, posts, batcher, inbox)


def snapshot_proposer(l1_url: str, factory: str, interval_raw: str = "8h") -> dict[str, Any]:
    interval_secs = parse_duration_seconds(interval_raw)
    # gameCount()
    raw = rpc(l1_url, "eth_call", [{"to": factory, "data": "0x4d1975b4"}, "latest"])
    count = hex_to_int(raw) or 0
    out: dict[str, Any] = {
        "factory": factory,
        "game_count": count,
        "latest": None,
        # Additive (D-0142); existing keys above keep their names/types/null
        # semantics — an external agent reads this file byte-for-byte.
        "interval_sec": interval_secs,
    }
    if count == 0:
        out["verdict"] = proposer_verdict(count, out["latest"], interval_secs)
        return out
    # gameAtIndex(uint256) — selector 0xbb8aa1fc
    idx = count - 1
    data = "0xbb8aa1fc" + f"{idx:064x}"
    raw_game = rpc(l1_url, "eth_call", [{"to": factory, "data": data}, "latest"])
    if not raw_game or raw_game == "0x" or len(raw_game) < 2 + 64 * 3:
        out["verdict"] = proposer_verdict(count, out["latest"], interval_secs)
        return out
    # ABI: uint32 gameType, uint64 timestamp, address proxy (each 32-byte word)
    h = raw_game[2:]
    game_type = int(h[0:64], 16)
    ts = int(h[64:128], 16)
    proxy = "0x" + h[128 + 24 : 128 + 64]
    out["latest"] = {
        "index": idx,
        "game_type": game_type,
        "timestamp": ts,
        "age_sec": age_seconds(ts),
        "proxy": proxy,
    }
    # Additive. timestamp above stays the L1 createdAt used by the verdict.
    # sequence_number is the game's l2 sequence: a block number, or for super-root games
    # an L2 timestamp. A failed read leaves both new fields null.
    out["latest"].update(read_proposer_sequence(l1_url, proxy, game_type))
    out["verdict"] = proposer_verdict(count, out["latest"], interval_secs)
    return out


def unknown_proposer_panel(factory: str, interval_raw: str) -> dict[str, Any]:
    """Proposer panel for a raised snapshot_proposer() call (D-0143).

    Same shape snapshot_proposer() returns on its own "cannot tell" paths
    (game_count 0 / empty gameAtIndex) — an L1 timeout, JSON-RPC error, or
    malformed gameAtIndex reply must land on the identical three-state
    contract (D-0142), never a bare `null` panel a downstream reader can't
    tell apart from "no factory configured".
    """
    interval_secs = parse_duration_seconds(interval_raw)
    return {
        "factory": factory,
        "game_count": 0,
        "latest": None,
        "interval_sec": interval_secs,
        "verdict": proposer_verdict(0, None, interval_secs),
    }


def snapshot_aggregate(l2_url: str, window: int = L2_WINDOW_BLOCKS) -> dict[str, Any]:
    tip = hex_to_int(rpc(l2_url, "eth_blockNumber"))
    if tip is None:
        raise RuntimeError("eth_blockNumber failed on L2")
    start = scan_from(tip, window)
    empty = non_empty = tx_count = 0
    timestamps: list[int] = []
    for n in range(start, tip + 1):
        block = rpc(l2_url, "eth_getBlockByNumber", [hex(n), False])
        if not block:
            continue
        txs = block.get("transactions") or []
        n_tx = len(txs) if isinstance(txs, list) else 0
        tx_count += n_tx
        if n_tx == 0:
            empty += 1
        else:
            non_empty += 1
        ts = hex_to_int(block.get("timestamp"))
        if ts is not None:
            timestamps.append(ts)
    timestamps.sort()
    window_sec = None
    tx_per_min = None
    if len(timestamps) >= 2:
        window_sec = timestamps[-1] - timestamps[0]
        if window_sec > 0:
            tx_per_min = round((tx_count / window_sec) * 60, 2)

    mempool: dict[str, Any] = {"ok": False}
    try:
        pool = rpc(l2_url, "txpool_status")
        pending = hex_to_int(pool.get("pending"))
        queued = hex_to_int(pool.get("queued"))
        mempool = {
            "ok": True,
            "pending": pending,
            "queued": queued,
            "label": f"{pending or 0} pending / {queued or 0} queued",
        }
    except Exception as exc:  # noqa: BLE001 — best-effort panel
        mempool = {"ok": False, "error": str(exc)}

    return {
        "scan_from": start,
        "scan_to": tip,
        "block_count": empty + non_empty,
        "empty_blocks": empty,
        "non_empty_blocks": non_empty,
        "tx_count": tx_count,
        "window_sec": window_sec,
        "tx_per_min": tx_per_min,
        "mempool": mempool,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="ForteL2 one-shot pipeline health → JSON")
    parser.add_argument(
        "-o",
        "--output",
        help="Write JSON to this path (default: stdout)",
    )
    parser.add_argument(
        "--l1-blocks",
        type=int,
        default=L1_SCAN_BLOCKS,
        help=f"L1 blocks to scan for batcher posts (default {L1_SCAN_BLOCKS})",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        default=True,
        help="Pretty-print JSON (default on)",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Compact JSON (no indent)",
    )
    args = parser.parse_args()

    env_path = resolve_env_path()
    file_env = load_env_file(env_path)
    # Repo root override from env file (Cloud / custom layouts)
    root = Path(env_get(file_env, "FORTEL2_ROOT", str(ROOT))).resolve()

    l1_chain = env_get(file_env, "L1_CHAIN_ID", "900")
    l2_chain = env_get(file_env, "L2_CHAIN_ID", "901")
    l1_url = env_get(file_env, "L1_RPC_URL")
    l2_url = env_get(file_env, "L2_RPC_URL", "http://127.0.0.1:9545")
    node_url = env_get(file_env, "L2_NODE_RPC_URL", "http://127.0.0.1:9547")
    batcher = env_get(file_env, "BATCHER_ADDRESS")
    deploy_dir = Path(env_get(file_env, "DEPLOY_DIR", str(root / "deployments" / ".deployer")))
    # SEPOLIA_PROPOSER_INTERVAL only (D-0142) — the legacy PROPOSER_INTERVAL key
    # is a Phase-1 Anvil knob that 06-start-proposer-sepolia.sh already ignores.
    proposer_interval_raw = env_get(file_env, "SEPOLIA_PROPOSER_INTERVAL", "8h")

    if not l1_url:
        raise SystemExit("ERROR: L1_RPC_URL unset")

    deployments = deployments_json_path(root, l2_chain)
    inbox = load_rollup_inbox(deploy_dir)
    factory = load_factory(deployments)

    mode = "sepolia" if l2_chain == "852" else "local"
    result: dict[str, Any] = {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "mode": mode,
        "env_file": str(env_path),
        "chain": {"l1": int(l1_chain) if l1_chain.isdigit() else l1_chain, "l2": int(l2_chain) if l2_chain.isdigit() else l2_chain},
        "rpc": {
            "l1": redact_rpc_url(l1_url),
            "l2": l2_url,
            "l2_node": node_url,
        },
        "sequencer": None,
        "batcher": None,
        "proposer": None,
        "aggregate": None,
        "errors": [],
        # Additive (D-0144). Existing panel keys are unchanged. source is
        # "launchd" when the installed jobs parsed, "default" when they did not.
        "devSleep": dev_sleep_report(),
    }

    try:
        result["sequencer"] = snapshot_sequencer(l2_url, node_url)
    except Exception as exc:  # noqa: BLE001
        result["errors"].append({"panel": "sequencer", "error": str(exc)})

    if is_eth_address(batcher) and is_eth_address(inbox):
        try:
            result["batcher"] = snapshot_batcher(l1_url, batcher, inbox, args.l1_blocks)
        except Exception as exc:  # noqa: BLE001
            result["errors"].append({"panel": "batcher", "error": str(exc)})
    else:
        result["errors"].append(
            {
                "panel": "batcher",
                "error": "BATCHER_ADDRESS or batch inbox missing/invalid "
                f"(batcher={batcher!r} inbox={inbox!r} rollup={deploy_dir / 'rollup.json'})",
            }
        )

    if is_eth_address(factory):
        try:
            result["proposer"] = snapshot_proposer(l1_url, factory, proposer_interval_raw)
        except Exception as exc:  # noqa: BLE001
            result["proposer"] = unknown_proposer_panel(factory, proposer_interval_raw)
            result["errors"].append({"panel": "proposer", "error": str(exc)})
    else:
        result["errors"].append(
            {
                "panel": "proposer",
                "error": f"DisputeGameFactoryProxy missing in {deployments}",
            }
        )

    try:
        result["aggregate"] = snapshot_aggregate(l2_url)
    except Exception as exc:  # noqa: BLE001
        result["errors"].append({"panel": "aggregate", "error": str(exc)})

    indent = None if args.compact else 2
    text = json.dumps(result, indent=indent) + "\n"
    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text)
        print(f"Wrote {out}", file=sys.stderr)
    else:
        sys.stdout.write(text)

    # Exit 0 if at least sequencer or aggregate worked; 1 if everything failed.
    if result["sequencer"] is None and result["aggregate"] is None:
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except urllib.error.URLError as exc:
        print(f"ERROR: RPC network failure: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
