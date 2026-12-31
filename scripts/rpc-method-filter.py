#!/usr/bin/env python3
"""Loopback JSON-RPC method filter for the Sepolia sequencer write path (T5-D1).

Listens on loopback, forwards only an explicit allowlist of eth/net/web3 methods
to the loopback execution client (default :9545). cloudflared dials this
process only. Responses are limited to 8 MiB, including mixed batches.

Allowlist semantics (fail closed):
  - exact method string match only (no prefix, no case/whitespace normalisation)
  - every element of a JSON-RPC batch is checked independently
  - omit notifications (absent id) before forwarding or reading local records
  - unknown methods (including invented eth_* names) are rejected

fortel2_versions is not on the allowlist and is never forwarded. The filter
answers it from $DATA_DIR/versions at request time (the batcher and proposer
records appear after this process starts). A missing record is null.

Env:
  L2_RPC_FILTER_LISTEN     host:port (default 127.0.0.1:9555); host must be loopback
  L2_RPC_FILTER_UPSTREAM   http(s) URL of the EL (default http://127.0.0.1:9545)
  L2_RPC_FILTER_MAX_INFLIGHT
                           POSTs forwarding to the EL at once (default 12, integer >= 1)
"""

from __future__ import annotations

import json
import os
import re
import socket
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
from enum import Enum
from http.client import IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional, Union
from urllib.parse import urlparse

# Explicit method allowlist — namespaces eth / net / web3 only, by full name.
# Prefix matching is intentionally NOT used (eth_evilMustFail stays rejected).
ALLOWED_METHODS: frozenset[str] = frozenset(
    {
        # web3
        "web3_clientVersion",
        "web3_sha3",
        # net
        "net_version",
        "net_listening",
        "net_peerCount",
        # eth — read + write surface SOS / wallets need
        "eth_blobBaseFee",
        "eth_blockNumber",
        "eth_call",
        "eth_chainId",
        "eth_createAccessList",
        "eth_estimateGas",
        "eth_feeHistory",
        "eth_gasPrice",
        "eth_getBalance",
        "eth_getBlockByHash",
        "eth_getBlockByNumber",
        "eth_getBlockReceipts",
        "eth_getBlockTransactionCountByHash",
        "eth_getBlockTransactionCountByNumber",
        "eth_getCode",
        "eth_getLogs",
        "eth_getProof",
        "eth_getRawTransactionByBlockHashAndIndex",
        "eth_getRawTransactionByBlockNumberAndIndex",
        "eth_getRawTransactionByHash",
        "eth_getStorageAt",
        "eth_getTransactionByBlockHashAndIndex",
        "eth_getTransactionByBlockNumberAndIndex",
        "eth_getTransactionByHash",
        "eth_getTransactionCount",
        "eth_getTransactionReceipt",
        "eth_getUncleByBlockHashAndIndex",
        "eth_getUncleByBlockNumberAndIndex",
        "eth_getUncleCountByBlockHash",
        "eth_getUncleCountByBlockNumber",
        "eth_maxPriorityFeePerGas",
        "eth_protocolVersion",
        "eth_sendRawTransaction",
        "eth_syncing",
        # Use eth_getLogs for logs. No stateful EL filters on the write path.
    }
)

JSONRPC_METHOD_NOT_FOUND = -32601
JSONRPC_INVALID_REQUEST = -32600
JSONRPC_PARSE_ERROR = -32700
JSONRPC_SERVER_ERROR = -32000

# Cap request bodies — cloudflared may deliver chunked; never read unbounded.
# Size lines and trailers share this budget; a payload-only cap is not enough.
MAX_BODY_BYTES = 1_048_576  # 1 MiB
MAX_LINE_BYTES = 8192  # chunk-size lines and trailer lines
MAX_TRAILER_LINES = 64
MAX_RESPONSE_BYTES = 8 * MAX_BODY_BYTES  # 8 MiB per reply, including batches
UPSTREAM_READ_CHUNK = 65_536
DOWNSTREAM_READ_CHUNK = 65_536
DOWNSTREAM_WRITE_CHUNK = 65_536

# D-0188. The public sequencer gateway budgets 30 s for each origin POST,
# including time queued here. Both reads and writes use this loopback EL.
DEFAULT_MAX_INFLIGHT = 12
MAX_SLOT_WAITERS = 64
SLOT_WAIT_SECS = 5.0
REQUEST_DEADLINE_SECS = 30.0
MAX_BATCH_ITEMS = 100
BODY_READ_DEADLINE_SECS = 15.0
IDLE_TIMEOUT_SECS = 120.0  # Stay above cloudflared's 90 s idle pool timeout.

# Before Python 3.10 socket.timeout is not a TimeoutError.
_TIMEOUT_TYPES = (TimeoutError, socket.timeout)
TIMEOUT_MESSAGE = "upstream timeout; execution unknown"
NOT_EXECUTED = "not executed: request deadline exceeded"

# Answered locally. Not a member of ALLOWED_METHODS — that set is forwarded.
FORTEL2_VERSIONS_METHOD = "fortel2_versions"
VERSION_COMPONENTS = ("op-reth", "op-node", "op-batcher", "op-proposer")
VERSIONS_SCHEMA = 1
MAX_VERSION_RECORD_BYTES = 65536
MAX_VERSION_RAW_CHARS = 240
_VERSION_TOKEN = re.compile(r"^v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$")


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def is_method_allowed(method: Any) -> bool:
    """True only when method is an exact allowlisted string."""
    return isinstance(method, str) and method in ALLOWED_METHODS


def reject_response(req_id: Any, message: str, code: int = JSONRPC_METHOD_NOT_FOUND) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    }


class LocalAction(Enum):
    OMIT = "notification"
    VERSIONS = "versions"


Decision = Optional[Union[dict, LocalAction]]


def filter_single(obj: Any) -> Decision:
    """None forwards, a dict rejects, a local action never reaches the EL."""
    if not isinstance(obj, dict):
        return reject_response(None, "invalid request", JSONRPC_INVALID_REQUEST)
    # An invalid request without a method is not a notification.
    method = obj.get("method")
    req_id = obj.get("id")
    if not isinstance(method, str):
        return reject_response(req_id, "invalid request: method must be a string", JSONRPC_INVALID_REQUEST)
    # Explicit null still identifies a request. No id means no work or reply.
    if "id" not in obj:
        return LocalAction.OMIT
    if _is_fortel2_versions(obj):
        return LocalAction.VERSIONS
    if not is_method_allowed(method):
        return reject_response(req_id, f"method not allowed: {method}", JSONRPC_METHOD_NOT_FOUND)
    return None


def classify_body(parsed: Any) -> tuple[str, list[Any], list[Decision]]:
    """
    Classify a parsed JSON-RPC body.

    Returns (kind, items, decisions) where kind is 'single', 'batch', or 'empty_batch'.
    For 'empty_batch', items is [] and decisions holds a single error Response object
    (JSON-RPC 2.0: empty array → one Response, not []).
    For 'batch'/'single', one decision per item, including local actions.
    """
    if isinstance(parsed, list):
        if len(parsed) == 0:
            return (
                "empty_batch",
                [],
                [reject_response(None, "empty batch", JSONRPC_INVALID_REQUEST)],
            )
        return "batch", parsed, [filter_single(item) for item in parsed]
    if isinstance(parsed, dict):
        return "single", [parsed], [filter_single(parsed)]
    # Non-object / non-array JSON value
    return "single", [parsed], [reject_response(None, "invalid request", JSONRPC_INVALID_REQUEST)]


def require_loopback_listen(host: str) -> str:
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(
            f"ERROR: L2_RPC_FILTER_LISTEN host must be loopback "
            f"(127.0.0.1/localhost/::1), got {host!r}"
        )
    return host


def require_http_url(name: str, url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SystemExit(f"ERROR: {name} must be an http(s) URL with a host")
    return url


def require_loopback_upstream(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit(
            f"ERROR: L2_RPC_FILTER_UPSTREAM must be loopback "
            f"(got host {host!r})"
        )
    return url


def _transfer_encoding_is_chunked(te_header: str) -> bool:
    # RFC 7230: if Transfer-Encoding is present, chunked is the final encoding.
    parts = [p.strip().lower() for p in te_header.split(",") if p.strip()]
    return bool(parts) and parts[-1] == "chunked"


def _readline_bounded(rfile, max_line: int = MAX_LINE_BYTES) -> bytes:
    """Read one line; reject if it exceeds max_line (including CRLF)."""
    line = rfile.readline(max_line + 1)
    if not line:
        return b""
    if b"\n" not in line or len(line) > max_line:
        raise ValueError(f"header line exceeds max {max_line} bytes")
    return line


def read_chunked_body(rfile, max_bytes: int = MAX_BODY_BYTES) -> bytes:
    """Decode an HTTP/1.1 chunked body; reject if total exceeds max_bytes.

    Size lines, chunk payloads, chunk CRLFs, and trailers all count toward
    max_bytes. Line length and trailer count are capped separately so a
    missing newline cannot grow RSS without bound.
    """
    chunks: list[bytes] = []
    total = 0
    trailer_count = 0
    while True:
        size_line = _readline_bounded(rfile)
        if not size_line:
            raise ValueError("truncated chunked body")
        total += len(size_line)
        if total > max_bytes:
            raise ValueError(f"body exceeds max {max_bytes} bytes")
        size_field = size_line.strip()
        if b";" in size_field:
            size_field = size_field.split(b";", 1)[0].strip()
        try:
            size = int(size_field, 16)
        except ValueError as exc:
            raise ValueError("bad chunk size") from exc
        if size < 0:
            raise ValueError("bad chunk size")
        if size == 0:
            # Consume optional trailers until the terminating blank line.
            while True:
                trailer = _readline_bounded(rfile)
                if not trailer:
                    raise ValueError("truncated chunked trailers")
                total += len(trailer)
                if total > max_bytes:
                    raise ValueError(f"body exceeds max {max_bytes} bytes")
                if trailer in (b"\r\n", b"\n"):
                    break
                trailer_count += 1
                if trailer_count > MAX_TRAILER_LINES:
                    raise ValueError(f"too many trailer lines (max {MAX_TRAILER_LINES})")
            break
        if total + size + 2 > max_bytes:
            raise ValueError(f"body exceeds max {max_bytes} bytes")
        data = rfile.read(size)
        if len(data) < size:
            raise ValueError("truncated chunk")
        chunks.append(data)
        total += size
        crlf = rfile.read(2)
        if crlf != b"\r\n":
            raise ValueError("missing chunk CRLF")
        total += 2
    return b"".join(chunks)


class BodyReadTimeout(ValueError):
    """The client did not deliver its request body within the total deadline."""


class DeadlineReader:
    """Bound the total time spent reading from a client socket.

    A socket timeout restarts on every recv, so one byte every few seconds
    never trips it. This does at most one recv per step and shrinks the socket
    timeout to the time left before each one. The caller restores the timeout.
    """

    def __init__(self, rfile: Any, sock: Any, seconds: float) -> None:
        self._rfile = rfile
        self._sock = sock
        self._seconds = seconds
        self._deadline = time.monotonic() + seconds

    def _expired(self) -> BodyReadTimeout:
        return BodyReadTimeout(f"body not received within {self._seconds:g} s")

    def _arm(self) -> None:
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise self._expired()
        self._sock.settimeout(remaining)

    def read(self, size: int) -> bytes:
        chunks: list[bytes] = []
        left = size
        while left > 0:
            self._arm()
            try:
                chunk = self._rfile.read1(min(left, DOWNSTREAM_READ_CHUNK))
            except _TIMEOUT_TYPES:
                raise self._expired() from None
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks)

    def readline(self, limit: int) -> bytes:
        line = b""
        while len(line) < limit:
            self._arm()
            try:
                buffered = self._rfile.peek(1)
            except _TIMEOUT_TYPES:
                raise self._expired() from None
            if not buffered:
                break
            newline = buffered.find(b"\n")
            take = len(buffered) if newline < 0 else newline + 1
            line += self._rfile.read(min(take, limit - len(line)))
            if line.endswith(b"\n"):
                break
        return line


def read_http_body(headers, rfile, max_bytes: int = MAX_BODY_BYTES) -> bytes:
    """
    Read a request body supporting Content-Length and Transfer-Encoding: chunked.

    cloudflared (HTTP/1.1 to origin) often emits chunked when the inbound length
    is unknown — that is the normal SOS path once the tunnel is up.
    """
    te = headers.get("Transfer-Encoding", "") or ""
    if _transfer_encoding_is_chunked(te):
        return read_chunked_body(rfile, max_bytes=max_bytes)
    if te.strip():
        # Non-chunked TE (e.g. gzip alone) is not supported on this door.
        raise ValueError(f"unsupported Transfer-Encoding: {te!r}")
    raw_len = headers.get("Content-Length", "0") or "0"
    try:
        length = int(raw_len)
    except ValueError as exc:
        raise ValueError("bad Content-Length") from exc
    if length < 0:
        raise ValueError("negative Content-Length")
    if length > max_bytes:
        raise ValueError(f"body exceeds max {max_bytes} bytes")
    if length == 0:
        return b""
    data = rfile.read(length)
    if len(data) < length:
        raise ValueError("truncated body")
    return data


STATE: Optional["FilterState"] = None


class FilterBusy(Exception):
    """No in-flight slot came free in time; nothing was forwarded."""

    def __init__(self, req_id: Any = None) -> None:
        super().__init__("filter busy; request not forwarded")
        self.req_id = req_id


class InflightGate:
    """Counting gate with a bounded, time-limited queue (D-0188)."""

    def __init__(self, limit: int) -> None:
        self._limit = limit
        self._active = 0
        self._waiting = 0
        self._cond = threading.Condition()

    @property
    def limit(self) -> int:
        return self._limit

    def acquire(self) -> bool:
        with self._cond:
            if self._active < self._limit and self._waiting == 0:
                self._active += 1
                return True
            if self._waiting >= MAX_SLOT_WAITERS:
                return False
            self._waiting += 1
            try:
                if not self._cond.wait_for(
                    lambda: self._active < self._limit, timeout=SLOT_WAIT_SECS
                ):
                    return False
                self._active += 1
                return True
            finally:
                self._waiting -= 1

    def release(self) -> None:
        with self._cond:
            self._active -= 1
            self._cond.notify()


def max_inflight_from_env() -> int:
    raw = _env("L2_RPC_FILTER_MAX_INFLIGHT", str(DEFAULT_MAX_INFLIGHT))
    if not re.fullmatch(r"[0-9]+", raw) or int(raw) < 1:
        raise SystemExit(
            f"ERROR: L2_RPC_FILTER_MAX_INFLIGHT must be an integer >= 1 (got {raw!r})"
        )
    return int(raw)


class FilterState:
    def __init__(self) -> None:
        upstream = _env("L2_RPC_FILTER_UPSTREAM", "http://127.0.0.1:9545")
        self.upstream = require_loopback_upstream(require_http_url("L2_RPC_FILTER_UPSTREAM", upstream))
        self.gate = InflightGate(max_inflight_from_env())


class UpstreamBodyTooLarge(ValueError):
    pass


class UpstreamBodyTruncated(ValueError):
    pass


class UpstreamTimeout(Exception):
    """The POST budget expired. The message distinguishes sent from unsent work."""


def _upstream_socket(resp: Any) -> Any:
    """Socket under an HTTPResponse or HTTPError, or None if not reachable."""
    fp = getattr(resp, "fp", None)
    while fp is not None:
        sock = getattr(getattr(fp, "raw", None), "_sock", None)
        if sock is not None:
            return sock
        fp = getattr(fp, "fp", None)
    return None


def read_upstream_bounded(
    resp: Any,
    max_bytes: int = MAX_RESPONSE_BYTES,
    deadline: Optional[float] = None,
) -> bytes:
    """Read at most one byte over budget. The caller closes without draining.

    As in RPC-2, use read1 and reset the socket timeout to the remaining
    POST budget before each body read, including HTTP error responses.
    """
    try:
        declared = int(resp.headers.get("Content-Length", ""))
    except (TypeError, ValueError):
        declared = -1  # No usable length. Still enforce the streaming limit.
    if declared > max_bytes:
        raise UpstreamBodyTooLarge

    read = resp.read
    sock = None
    if deadline is not None:
        read = getattr(resp, "read1", resp.read)
        sock = _upstream_socket(resp)
    data = bytearray()
    # Stop at the declared length: older HTTPResponse.read1 does not track it
    # and would block for bytes that are not coming.
    while len(data) != declared:
        want = min(UPSTREAM_READ_CHUNK, max_bytes + 1 - len(data))
        if deadline is not None:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise UpstreamTimeout(TIMEOUT_MESSAGE)
            if sock is not None:
                sock.settimeout(remaining)
        try:
            chunk = read(want)
        except IncompleteRead as exc:
            raise UpstreamBodyTruncated from exc
        if not chunk:
            break
        if len(data) + len(chunk) > max_bytes:
            raise UpstreamBodyTooLarge
        data.extend(chunk)
    # HTTPResponse can return EOF silently on a short fixed-length body.
    if declared >= 0 and len(data) != declared:
        raise UpstreamBodyTruncated
    return bytes(data)


def _bad_gateway(req_id: Any, message: str) -> tuple[int, bytes, str]:
    err = reject_response(req_id, message, JSONRPC_SERVER_ERROR)
    return 502, json.dumps(err).encode(), "application/json"


def _too_large(req_id: Any = None) -> tuple[int, bytes, str]:
    return _bad_gateway(req_id, f"upstream response exceeds max {MAX_RESPONSE_BYTES} bytes")


def _forward(
    body: bytes, content_type: str, req_id: Any, deadline: float
) -> tuple[int, bytes, str]:
    """POST once. A timed-out write may already have executed."""
    try:
        return _forward_once(body, content_type, req_id, deadline)
    except _TIMEOUT_TYPES:
        raise UpstreamTimeout(TIMEOUT_MESSAGE) from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, _TIMEOUT_TYPES):
            raise UpstreamTimeout(TIMEOUT_MESSAGE) from None
        raise


def _forward_once(
    body: bytes, content_type: str, req_id: Any, deadline: float
) -> tuple[int, bytes, str]:
    assert STATE is not None
    req = urllib.request.Request(
        STATE.upstream,
        data=body,
        method="POST",
        headers={
            "Content-Type": content_type or "application/json",
            "User-Agent": "fortel2-rpc-method-filter/1",
        },
    )
    timeout = deadline - time.monotonic()
    if timeout <= 0:
        raise UpstreamTimeout(NOT_EXECUTED)
    try:
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        response = urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as err:
        response = err  # HTTPError is also a response. Bound and close both paths.
    with response:
        try:
            payload = read_upstream_bounded(response, MAX_RESPONSE_BYTES, deadline)
        except UpstreamBodyTooLarge:
            return _too_large(req_id)
        except UpstreamBodyTruncated:
            return _bad_gateway(req_id, "upstream response truncated")
        return response.status, payload, response.headers.get("Content-Type", "application/json")


def _write_json(
    handler: BaseHTTPRequestHandler,
    status: int,
    payload: bytes,
    ctype: str = "application/json",
    close: bool = False,
    retry_after: Optional[int] = None,
) -> None:
    handler.send_response(status)
    if retry_after is not None:
        handler.send_header("Retry-After", str(retry_after))
    if close:
        # RFC 9112 §9.6: a server that does not consume the entire request
        # body MUST close rather than reuse the connection. Keep-alive after
        # an unread oversize/chunked error desyncs the next request (smuggle).
        handler.send_header("Connection", "close")
        handler.close_connection = True
    handler.send_header("Content-Type", ctype)
    handler.send_header("Content-Length", str(len(payload)))
    handler.end_headers()
    # sendall treats the socket timeout as a total. Writing in pieces keeps it
    # an idle limit, so a slow client can still take a full 8 MiB reply.
    view = memoryview(payload)
    for start in range(0, len(view), DOWNSTREAM_WRITE_CHUNK):
        handler.wfile.write(view[start : start + DOWNSTREAM_WRITE_CHUNK])


def _is_fortel2_versions(obj: Any) -> bool:
    """Exact method match. Params are ignored and must not select a file."""
    return isinstance(obj, dict) and obj.get("method") == FORTEL2_VERSIONS_METHOD


def _versions_dir() -> Optional[str]:
    raw = os.environ.get("DATA_DIR", "")
    if not isinstance(raw, str):
        return None
    raw = raw.strip()
    if not raw or any(ch in raw for ch in ("\x00", "\n", "\r")):
        return None
    return os.path.join(raw, "versions")


def _clean_version_text(value: str) -> str:
    """Drop ANSI sequences and C0/DEL controls. The public result is one line."""
    value = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", value)
    value = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?", "", value)
    return "".join(ch for ch in value if ord(ch) >= 32 and ord(ch) != 127)


def _version_text_leaks(value: str) -> bool:
    return ("/" in value) or ("\\" in value) or ("://" in value) or ("@" in value)


def _load_component_record(name: str) -> Optional[dict]:
    """One closed-set record, or None. Never raises and never echoes a path."""
    if name not in VERSION_COMPONENTS:
        return None
    directory = _versions_dir()
    if directory is None:
        return None
    path = os.path.join(directory, name + ".json")
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            return None
        if info.st_size <= 0 or info.st_size > MAX_VERSION_RECORD_BYTES:
            return None
        with open(path, "rb") as handle:
            blob = handle.read(MAX_VERSION_RECORD_BYTES + 1)
    except OSError:
        return None
    if len(blob) > MAX_VERSION_RECORD_BYTES:
        return None
    try:
        data = json.loads(blob.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    version = data.get("version")
    raw = data.get("raw")
    started = data.get("started_at")
    if not isinstance(version, str) or not isinstance(raw, str):
        return None
    if isinstance(started, bool) or not isinstance(started, int):
        return None
    if started < 0 or started > 4_102_444_800:
        return None
    version = _clean_version_text(version).strip()
    raw = _clean_version_text(raw).strip()
    if len(raw) > MAX_VERSION_RAW_CHARS:
        raw = raw[:MAX_VERSION_RAW_CHARS]
    if version != "custom" and not _VERSION_TOKEN.fullmatch(version):
        return None
    if not raw or _version_text_leaks(version) or _version_text_leaks(raw):
        return None
    return {"version": version, "raw": raw, "started_at": started}


def fortel2_versions_result() -> dict:
    # Read at request time. The filter process starts before batcher/proposer.
    try:
        components = {name: _load_component_record(name) for name in VERSION_COMPONENTS}
    except Exception:
        components = {name: None for name in VERSION_COMPONENTS}
    return {"schema": VERSIONS_SCHEMA, "components": components}


def fortel2_versions_response(obj: dict) -> dict:
    return {
        "jsonrpc": "2.0",
        "id": obj.get("id", None),
        "result": fortel2_versions_result(),
    }


def handle_jsonrpc_body(body: bytes, content_type: str) -> tuple[int, bytes, str]:
    """The body is in. Start the shared deadline before parsing or queuing."""
    deadline = time.monotonic() + REQUEST_DEADLINE_SECS
    try:
        parsed = json.loads(body.decode("utf-8") if body else "null")
    except (UnicodeDecodeError, json.JSONDecodeError):
        err = reject_response(None, "parse error", JSONRPC_PARSE_ERROR)
        return 200, json.dumps(err).encode(), "application/json"

    if isinstance(parsed, list) and len(parsed) > MAX_BATCH_ITEMS:
        err = reject_response(
            None, f"batch exceeds max {MAX_BATCH_ITEMS} items", JSONRPC_INVALID_REQUEST
        )
        return 200, json.dumps(err).encode(), "application/json"

    kind, items, decisions = classify_body(parsed)

    if kind == "empty_batch":
        # Do not zip([], [err]) — that silently drops the synthesised error.
        return 200, json.dumps(decisions[0]).encode(), "application/json"

    if kind == "single" and decisions[0] is not None:
        decision = decisions[0]
        if decision is LocalAction.OMIT:
            return 200, b"", "text/plain"
        if decision is LocalAction.VERSIONS:
            decision = fortel2_versions_response(items[0])
        return 200, json.dumps(decision).encode(), "application/json"

    if all(d is not None for d in decisions):
        return _assemble_batch(items, decisions, deadline)

    assert STATE is not None
    gate = STATE.gate
    req_id = items[0]["id"] if kind == "single" else None
    if not gate.acquire():
        raise FilterBusy(req_id)
    try:
        # Only ordinary id-bearing calls take the byte-preserving fast path.
        if all(d is None for d in decisions):
            return _forward(body, content_type, req_id, deadline)
        return _assemble_batch(items, decisions, deadline)
    except UpstreamTimeout as exc:
        return _bad_gateway(req_id, str(exc))
    finally:
        # The caller writes to the client only after we return this slot.
        gate.release()


def _assemble_batch(
    items: list[Any], decisions: list[Decision], deadline: float
) -> tuple[int, bytes, str]:
    # Bound the sum of raw upstream bodies and local replies, then also
    # check the serialized array (escaping and framing can expand it).
    out = bytearray(b"[")
    assembled = 0
    http_status = 200
    stop_sending = False
    for item, decision in zip(items, decisions):
        if decision is LocalAction.OMIT:
            continue
        if decision is None and stop_sending:
            decision = reject_response(item["id"], NOT_EXECUTED, JSONRPC_SERVER_ERROR)
        if decision is LocalAction.VERSIONS:
            result = fortel2_versions_response(item)
        elif decision is not None:
            result = decision
        else:
            try:
                status, payload, _ctype = _forward(
                    json.dumps(item).encode(), "application/json", item["id"], deadline
                )
            except UpstreamTimeout as exc:
                stop_sending = True
                status, payload, _ctype = _bad_gateway(item["id"], str(exc))
            assembled += len(payload)
            if assembled > MAX_RESPONSE_BYTES:
                return _too_large()
            # Keep the first failing status while preserving each response id.
            if not (200 <= status < 300) and http_status == 200:
                http_status = status
            try:
                result = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                result = reject_response(
                    item["id"],
                    f"upstream returned non-JSON (HTTP {status})",
                    JSONRPC_SERVER_ERROR,
                )
        encoded = json.dumps(result).encode()
        if decision is not None:
            assembled += len(encoded)
            if assembled > MAX_RESPONSE_BYTES:
                return _too_large()
        separator = b", " if len(out) > 1 else b""
        if len(out) + len(separator) + len(encoded) + 1 > MAX_RESPONSE_BYTES:
            return _too_large()
        out.extend(separator)
        out.extend(encoded)
    if len(out) == 1:
        return 200, b"", "text/plain"
    out.extend(b"]")
    return http_status, bytes(out), "application/json"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    # Suppress "Server: BaseHTTP/0.6 Python/x.y" on a tunnel-facing door.
    server_version = "fortel2-rpc-filter/1"
    sys_version = ""
    timeout = IDLE_TIMEOUT_SECS

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def do_POST(self) -> None:  # noqa: N802
        reader = DeadlineReader(self.rfile, self.connection, BODY_READ_DEADLINE_SECS)
        try:
            try:
                body = read_http_body(self.headers, reader)
            finally:
                self.connection.settimeout(self.timeout)
        except ValueError as exc:
            msg = reject_response(None, f"bad request body: {exc}", JSONRPC_INVALID_REQUEST)
            _write_json(self, 400, json.dumps(msg).encode(), close=True)
            return
        ctype = self.headers.get("Content-Type", "application/json")
        try:
            status, payload, out_ctype = handle_jsonrpc_body(body, ctype)
        except FilterBusy as exc:
            msg = reject_response(exc.req_id, str(exc), JSONRPC_SERVER_ERROR)
            _write_json(self, 503, json.dumps(msg).encode(), retry_after=1)
            return
        except Exception as exc:  # noqa: BLE001
            msg = reject_response(None, f"filter error: {exc}", JSONRPC_SERVER_ERROR)
            _write_json(self, 502, json.dumps(msg).encode())
            return
        _write_json(self, status, payload, out_ctype)

    def do_GET(self) -> None:  # noqa: N802
        assert STATE is not None
        body = (
            f'{{"ok":true,"upstream":"{STATE.upstream}",'
            f'"allowed":{len(ALLOWED_METHODS)}}}\n'
        ).encode()
        _write_json(self, 200, body)


def self_test() -> None:
    """Property checks for test-helpers.sh (no live op-geth required)."""
    import io
    import json
    import socket
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    assert is_method_allowed("eth_blockNumber") is True
    assert is_method_allowed("eth_sendRawTransaction") is True
    for m in (
        "eth_newFilter",
        "eth_newBlockFilter",
        "eth_getFilterChanges",
        "eth_getFilterLogs",
        "eth_uninstallFilter",
    ):
        assert is_method_allowed(m) is False, m
    assert is_method_allowed("eth_getLogs") is True
    assert is_method_allowed("eth_newPendingTransactionFilter") is False  # mempool
    assert is_method_allowed("eth_newFilterEvil") is False  # prefix trap after #6
    assert is_method_allowed("admin_peers") is False
    assert is_method_allowed("debug_traceBlockByNumber") is False
    assert is_method_allowed("miner_start") is False
    assert is_method_allowed("txpool_status") is False
    assert is_method_allowed("foo_bar") is False
    assert is_method_allowed("eth_evilMustFail") is False  # prefix trap
    assert is_method_allowed("Eth_blockNumber") is False  # case
    assert is_method_allowed("eth_blockNumber ") is False  # whitespace
    assert is_method_allowed(None) is False
    # Local method. Allowing it would forward it to the EL, which does not know it.
    assert is_method_allowed(FORTEL2_VERSIONS_METHOD) is False
    assert is_method_allowed("fortel2_versions_extra") is False
    assert is_method_allowed("Fortel2_versions") is False

    kind, _items, rejects = classify_body(
        [
            {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []},
            {"jsonrpc": "2.0", "id": 2, "method": "admin_peers", "params": []},
        ]
    )
    assert kind == "batch"
    assert rejects[0] is None
    assert rejects[1] is not None and rejects[1]["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
    assert "admin_peers" in rejects[1]["error"]["message"]

    # Empty batch → single -32600 object (not []).
    kind, items, rejects = classify_body([])
    assert kind == "empty_batch" and items == []
    status, payload, _ctype = handle_jsonrpc_body(b"[]", "application/json")
    assert status == 200
    empty_resp = json.loads(payload)
    assert isinstance(empty_resp, dict)
    assert empty_resp["error"]["code"] == JSONRPC_INVALID_REQUEST

    # Chunked body decoding (unit).
    raw = b'{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}'
    chunked = f"{len(raw):x}\r\n".encode() + raw + b"\r\n0\r\n\r\n"
    assert read_chunked_body(io.BytesIO(chunked)) == raw

    class _Hdr(dict):
        def get(self, k, default=None):  # noqa: A003
            for key, val in self.items():
                if key.lower() == k.lower():
                    return val
            return default

    assert (
        read_http_body(_Hdr({"Transfer-Encoding": "chunked"}), io.BytesIO(chunked)) == raw
    )

    # Unbounded chunk-size line (no newline) must reject without slurping the rest.
    long_line = io.BytesIO(b"a" * (MAX_LINE_BYTES + 64))
    try:
        read_chunked_body(long_line)
        raise AssertionError("oversize chunk-size line should have failed")
    except ValueError as exc:
        assert "header line exceeds" in str(exc)
        assert long_line.tell() <= MAX_LINE_BYTES + 1

    # Trailer flood: many short lines stay under MAX_BODY_BYTES but must still cap.
    flood = b"0\r\n" + b"x:1\r\n" * (MAX_TRAILER_LINES + 5) + b"\r\n"
    try:
        read_chunked_body(io.BytesIO(flood))
        raise AssertionError("trailer flood should have failed")
    except ValueError as exc:
        assert "trailer" in str(exc).lower()

    seen: list[Any] = []
    upstream_status = {"code": 200}

    class Upstream(BaseHTTPRequestHandler):
        server_version = "test-upstream/1"
        sys_version = ""

        def log_message(self, *_args) -> None:  # noqa: A003
            return

        def do_POST(self) -> None:  # noqa: N802
            n = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(n)
            parsed_body = json.loads(body.decode())
            seen.append(parsed_body)
            if isinstance(parsed_body, dict) and "id" in parsed_body:
                req_id = parsed_body["id"]
            else:
                req_id = 1
            id_json = json.dumps(req_id)
            code = upstream_status["code"]
            if code == 200:
                payload = ('{"jsonrpc":"2.0","id":' + id_json + ',"result":"0x1"}').encode()
            else:
                payload = (
                    '{"jsonrpc":"2.0","id":' + id_json + ',"error":{"code":-32000,"message":"busy"}}'
                ).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    up = ThreadingHTTPServer(("127.0.0.1", 0), Upstream)
    up_port = up.server_address[1]
    threading.Thread(target=up.serve_forever, daemon=True).start()

    global STATE
    os.environ["L2_RPC_FILTER_UPSTREAM"] = f"http://127.0.0.1:{up_port}"
    STATE = FilterState()

    status, payload, _ctype = handle_jsonrpc_body(
        b'{"jsonrpc":"2.0","id":9,"method":"foo_bar","params":[]}',
        "application/json",
    )
    assert status == 200
    assert json.loads(payload)["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
    assert seen == []

    status, payload, _ctype = handle_jsonrpc_body(
        json.dumps(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []},
                {"jsonrpc": "2.0", "id": 2, "method": "admin_peers", "params": []},
            ]
        ).encode(),
        "application/json",
    )
    resp = json.loads(payload)
    assert status == 200
    assert isinstance(resp, list) and len(resp) == 2
    assert resp[0].get("result") == "0x1"
    assert resp[1]["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
    assert len(seen) == 1
    assert seen[0]["method"] == "eth_blockNumber"

    # Mixed batch must surface upstream non-2xx (not collapse to HTTP 200).
    seen.clear()
    upstream_status["code"] = 503
    status, payload, _ctype = handle_jsonrpc_body(
        json.dumps(
            [
                {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []},
                {"jsonrpc": "2.0", "id": 2, "method": "admin_peers", "params": []},
            ]
        ).encode(),
        "application/json",
    )
    assert status == 503, status
    mixed = json.loads(payload)
    assert mixed[1]["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
    upstream_status["code"] = 200

    try:
        require_loopback_listen("0.0.0.0")
        raise AssertionError("require_loopback_listen should have exited")
    except SystemExit as exc:
        assert "loopback" in str(exc).lower() or "127.0.0.1" in str(exc)

    # End-to-end: chunked allowed reaches upstream; chunked denied is filtered.
    filt = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    filt_port = filt.server_address[1]
    threading.Thread(target=filt.serve_forever, daemon=True).start()

    def _recv_http_response(sock: socket.socket) -> bytes:
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                return buf
            buf += chunk
        hdr, body = buf.split(b"\r\n\r\n", 1)
        cl = None
        for line in hdr.split(b"\r\n"):
            if line.lower().startswith(b"content-length:"):
                cl = int(line.split(b":", 1)[1].strip())
                break
        if cl is None:
            return buf
        while len(body) < cl:
            chunk = sock.recv(4096)
            if not chunk:
                break
            body += chunk
        return hdr + b"\r\n\r\n" + body[:cl]

    def _raw_post(port: int, headers: bytes, body_payload: bytes) -> tuple[bytes, bytes]:
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(
            b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
            + headers
            + b"\r\n"
            + body_payload
        )
        data = _recv_http_response(s)
        s.close()
        hdr, body = data.split(b"\r\n\r\n", 1)
        return hdr, body

    seen.clear()
    allow_body = b'{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}'
    allow_chunk = f"{len(allow_body):x}\r\n".encode() + allow_body + b"\r\n0\r\n\r\n"
    hdr, body = _raw_post(filt_port, b"Transfer-Encoding: chunked\r\n", allow_chunk)
    assert b"Python/" not in hdr  # banner suppressed
    assert b"BaseHTTP/" not in hdr
    assert json.loads(body).get("result") == "0x1"
    assert len(seen) == 1 and seen[0]["method"] == "eth_blockNumber"

    seen.clear()
    deny_body = b'{"jsonrpc":"2.0","id":1,"method":"admin_peers","params":[]}'
    deny_chunk = f"{len(deny_body):x}\r\n".encode() + deny_body + b"\r\n0\r\n\r\n"
    _hdr, body = _raw_post(filt_port, b"Transfer-Encoding: chunked\r\n", deny_chunk)
    assert json.loads(body)["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
    assert seen == []  # must still filter after reading chunked body

    # Write door must still allow eth_sendRawTransaction (do not copy replica deny).
    seen.clear()
    send_body = b'{"jsonrpc":"2.0","id":1,"method":"eth_sendRawTransaction","params":["0x00"]}'
    send_chunk = f"{len(send_body):x}\r\n".encode() + send_body + b"\r\n0\r\n\r\n"
    _hdr, body = _raw_post(filt_port, b"Transfer-Encoding: chunked\r\n", send_chunk)
    assert json.loads(body).get("result") == "0x1"
    assert len(seen) == 1 and seen[0]["method"] == "eth_sendRawTransaction"

    # Two successful POSTs on one socket still keep-alive.
    ka_body = b'{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}'
    ka_req = (
        b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
        + f"Content-Length: {len(ka_body)}\r\n\r\n".encode()
        + ka_body
    )
    seen.clear()
    ka = socket.create_connection(("127.0.0.1", filt_port), timeout=5)
    ka.sendall(ka_req)
    r1 = _recv_http_response(ka)
    assert b"200" in r1.split(b"\r\n", 1)[0]
    assert b"Connection: close" not in r1
    assert json.loads(r1.split(b"\r\n\r\n", 1)[1]).get("result") == "0x1"
    ka.sendall(ka_req)
    r2 = _recv_http_response(ka)
    assert b"200" in r2.split(b"\r\n", 1)[0]
    assert json.loads(r2.split(b"\r\n\r\n", 1)[1]).get("result") == "0x1"
    assert len(seen) == 2
    ka.close()

    # Keep-alive desync: oversize Content-Length 400 must close; a pipelined
    # second POST on the same socket must not be handled as another request.
    seen.clear()
    second = b'{"jsonrpc":"2.0","id":1,"method":"eth_blockNumber","params":[]}'
    smuggle = socket.create_connection(("127.0.0.1", filt_port), timeout=5)
    smuggle.sendall(
        b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
        + f"Content-Length: {MAX_BODY_BYTES + 1}\r\n\r\n".encode()
        + b"POST / HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
        + f"Content-Length: {len(second)}\r\n\r\n".encode()
        + second
    )
    smuggled = b""
    while True:
        chunk = smuggle.recv(4096)
        if not chunk:
            break
        smuggled += chunk
    smuggle.close()
    assert smuggled.count(b"HTTP/1.1 ") == 1, smuggled[:200]
    assert b"400" in smuggled.split(b"\r\n", 1)[0]
    assert b"Connection: close" in smuggled
    assert seen == []  # second POST must not reach upstream

    # fortel2_versions is answered here. Zero upstream calls, including when
    # no record exists. Records are read per request, not at startup.
    import shutil
    import tempfile

    saved_data_dir = os.environ.get("DATA_DIR")
    version_root = tempfile.mkdtemp(prefix="fortel2-ver1-")
    try:
        os.environ["DATA_DIR"] = version_root
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            b'{"jsonrpc":"2.0","id":0,"method":"fortel2_versions","params":["/etc/passwd"]}',
            "application/json",
        )
        alone = json.loads(payload)
        assert status == 200
        assert seen == []
        assert alone["id"] == 0
        assert "error" not in alone
        assert alone["result"]["schema"] == 1
        assert alone["result"]["components"] == {
            "op-reth": None,
            "op-node": None,
            "op-batcher": None,
            "op-proposer": None,
        }
        assert "/etc/passwd" not in payload.decode()

        # Case / whitespace / prefix traps stay rejected and unforwarded.
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            b'{"jsonrpc":"2.0","id":4,"method":"fortel2_versions_extra","params":[]}',
            "application/json",
        )
        assert json.loads(payload)["error"]["code"] == JSONRPC_METHOD_NOT_FOUND
        assert seen == []
        status, payload, _ctype = handle_jsonrpc_body(
            b'{"jsonrpc":"2.0","id":1,"method":"eth_evilMustFail","params":[]}',
            "application/json",
        )
        assert json.loads(payload)["error"]["message"].startswith("method not allowed:")
        assert seen == []

        record_dir = os.path.join(version_root, "versions")
        os.makedirs(record_dir)
        started = 1_700_000_000
        clean_records = {
            "op-reth": {
                "version": "v2.10.0",
                "raw": "op-reth Version: 2.10.0 Commit SHA: 65e803329acd2bfd6fca0b3ff2012f7c55aa1bdf",
                "started_at": started,
            },
            "op-node": {
                "version": "v1.21.0",
                "raw": "op-node version v1.21.0-2ad37990-1795437234",
                "started_at": started + 1,
            },
            "op-batcher": {
                "version": "v1.18.1",
                "raw": "op-batcher version v1.18.1-f73158e5-1793585300",
                "started_at": started + 2,
            },
            "op-proposer": {
                "version": "v1.18.0",
                "raw": "op-proposer version v1.18.0-cc9e7187-1795615638",
                "started_at": started + 3,
            },
        }
        for name, record in clean_records.items():
            with open(os.path.join(record_dir, name + ".json"), "w", encoding="utf-8") as handle:
                json.dump(record, handle)
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            json.dumps(
                {"jsonrpc": "2.0", "id": "abc", "method": "fortel2_versions", "params": []}
            ).encode(),
            "application/json",
        )
        sample = json.loads(payload)
        assert status == 200 and seen == []
        assert sample["id"] == "abc"
        assert sample["result"] == {"schema": 1, "components": clean_records}
        assert version_root not in payload.decode()
        print("fortel2_versions sample " + json.dumps(sample["result"]), flush=True)

        # Newline, ANSI, and 10 kB come back capped and without controls.
        dirty_raw = (
            "op-node version v1.21.0-2ad37990-1795437234\n\x1b[31mRED\x1b[0m" + ("A" * 10000)
        )
        with open(os.path.join(record_dir, "op-node.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {"version": "v1.21.0", "raw": dirty_raw, "started_at": started + 1},
                handle,
            )
        status, payload, _ctype = handle_jsonrpc_body(
            b'{"jsonrpc":"2.0","id":3,"method":"fortel2_versions","params":[]}',
            "application/json",
        )
        dirty = json.loads(payload)["result"]["components"]["op-node"]
        assert dirty is not None
        assert "\n" not in dirty["raw"] and "\x1b" not in dirty["raw"] and "[31m" not in dirty["raw"]
        assert len(dirty["raw"]) <= MAX_VERSION_RAW_CHARS
        assert dirty["raw"].startswith("op-node version v1.21.0-2ad37990-1795437234")
        assert dirty["version"] == "v1.21.0"
        assert seen == []

        # Oversized, malformed, path-bearing, unreadable, and wrong-typed records are null.
        with open(os.path.join(record_dir, "op-batcher.json"), "wb") as handle:
            handle.write(b"x" * (MAX_VERSION_RECORD_BYTES + 50))
        with open(os.path.join(record_dir, "op-proposer.json"), "w", encoding="utf-8") as handle:
            json.dump(
                {
                    "version": "v1.18.0",
                    "raw": "/Users/notshown/op-proposer",
                    "started_at": started,
                },
                handle,
            )
        body_text = json.loads(
            handle_jsonrpc_body(
                b'{"jsonrpc":"2.0","id":3,"method":"fortel2_versions","params":[]}',
                "application/json",
            )[1].decode()
        )
        assert body_text["result"]["components"]["op-batcher"] is None
        assert body_text["result"]["components"]["op-proposer"] is None
        assert "/Users/notshown" not in json.dumps(body_text)
        assert body_text["result"]["components"]["op-reth"]["version"] == "v2.10.0"

        with open(os.path.join(record_dir, "op-node.json"), "w", encoding="utf-8") as handle:
            handle.write("{")
        with open(os.path.join(record_dir, "op-reth.json"), "w", encoding="utf-8") as handle:
            json.dump({"version": "v2.10.0", "raw": "op-reth", "started_at": True}, handle)
        os.chmod(os.path.join(record_dir, "op-proposer.json"), 0)
        body_text = json.loads(
            handle_jsonrpc_body(
                b'{"jsonrpc":"2.0","id":3,"method":"fortel2_versions","params":[]}',
                "application/json",
            )[1].decode()
        )
        assert body_text["result"]["components"]["op-node"] is None
        assert body_text["result"]["components"]["op-reth"] is None
        assert body_text["result"]["components"]["op-proposer"] is None
        os.chmod(os.path.join(record_dir, "op-proposer.json"), 0o644)

        # Batch forwards the allowlisted call once and keeps both ids.
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            json.dumps(
                [
                    {"jsonrpc": "2.0", "id": 11, "method": "eth_blockNumber", "params": []},
                    {
                        "jsonrpc": "2.0",
                        "id": 22,
                        "method": "fortel2_versions",
                        "params": [{"pick": "/etc/passwd"}],
                    },
                ]
            ).encode(),
            "application/json",
        )
        batch = json.loads(payload)
        assert status == 200
        assert isinstance(batch, list) and len(batch) == 2
        assert len(seen) == 1 and seen[0]["method"] == "eth_blockNumber" and seen[0]["id"] == 11
        assert batch[0]["id"] == 11 and batch[0]["result"] == "0x1"
        assert batch[1]["id"] == 22 and batch[1]["result"]["schema"] == 1
        assert "/etc/passwd" not in payload.decode()

        # The local call first still forwards exactly the one allowlisted method.
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            json.dumps(
                [
                    {"jsonrpc": "2.0", "id": 5, "method": "fortel2_versions", "params": []},
                    {"jsonrpc": "2.0", "id": 6, "method": "eth_chainId", "params": []},
                ]
            ).encode(),
            "application/json",
        )
        ordered = json.loads(payload)
        assert status == 200 and len(seen) == 1 and seen[0]["method"] == "eth_chainId"
        assert ordered[0]["id"] == 5 and ordered[1]["id"] == 6 and ordered[1]["result"] == "0x1"

        # Unset DATA_DIR is an empty answer, not an error.
        os.environ.pop("DATA_DIR", None)
        seen.clear()
        status, payload, _ctype = handle_jsonrpc_body(
            b'{"jsonrpc":"2.0","id":9,"method":"fortel2_versions","params":[]}',
            "application/json",
        )
        empty = json.loads(payload)
        assert status == 200 and seen == []
        assert all(value is None for value in empty["result"]["components"].values())
    finally:
        shutil.rmtree(version_root, ignore_errors=True)
        if saved_data_dir is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = saved_data_dir

    filt.shutdown()
    up.shutdown()
    print("rpc-method-filter self-test ok", flush=True)


def main() -> int:
    global STATE
    if len(sys.argv) > 1 and sys.argv[1] == "--self-test":
        self_test()
        return 0

    listen = _env("L2_RPC_FILTER_LISTEN", "127.0.0.1:9555")
    if ":" not in listen:
        raise SystemExit(f"ERROR: L2_RPC_FILTER_LISTEN must be host:port (got {listen!r})")
    host, port_s = listen.rsplit(":", 1)
    host = require_loopback_listen(host)
    try:
        port = int(port_s)
    except ValueError as exc:
        raise SystemExit(f"ERROR: bad L2_RPC_FILTER_LISTEN port in {listen!r}") from exc
    if port < 1 or port > 65535:
        raise SystemExit(f"ERROR: L2_RPC_FILTER_LISTEN port out of range: {port}")

    STATE = FilterState()
    print(
        f"rpc-method-filter: listening on http://{host}:{port} "
        f"upstream={STATE.upstream} allowlist={len(ALLOWED_METHODS)} methods "
        f"max_inflight={STATE.gate.limit}",
        flush=True,
    )
    server = ThreadingHTTPServer((host, port), Handler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
