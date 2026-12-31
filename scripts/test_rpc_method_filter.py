"""Sequencer filter regressions. All submissions use a local fake execution client."""

import importlib.util
import http.client
import io
import json
import os
import select
import socket
import sys
import threading
import time
import unittest
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("rpc_filter", Path(__file__).with_name("rpc-method-filter.py"))
rpc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rpc)

JSON = "application/json"
LIMIT = 8 * 1024 * 1024
FILTERS = (
    "eth_newFilter", "eth_newBlockFilter", "eth_getFilterChanges",
    "eth_getFilterLogs", "eth_uninstallFilter",
)


def call(method, ident=1):
    return {"jsonrpc": "2.0", "id": ident, "method": method, "params": []}


TX = dict(call("eth_sendRawTransaction", "write"), params=["0x00"])
CHAIN = call("eth_chainId", 2)
VERSION = call("fortel2_versions", 3)
DENIED = call("eth_newFilter", 4)


def notification(request):
    return {k: v for k, v in request.items() if k != "id"}


def send(request):
    return rpc.handle_jsonrpc_body(json.dumps(request).encode(), JSON)


class Stream(io.BytesIO):
    def __init__(self, data, length=None):
        super().__init__(data)
        self.headers = {} if length is None else {"Content-Length": str(length)}
        self.reads = []

    def read(self, n=-1):
        self.reads.append(n)
        return super().read(n)


class ReaderTests(unittest.TestCase):
    def test_rejects_large_declaration_before_read(self):
        stream = Stream(b"", LIMIT + 1)
        with self.assertRaises(rpc.UpstreamBodyTooLarge):
            rpc.read_upstream_bounded(stream)
        self.assertEqual(stream.reads, [])

    def test_no_length_stops_at_budget_plus_one(self):
        stream = Stream(b"x" * 200000)
        with self.assertRaises(rpc.UpstreamBodyTooLarge):
            rpc.read_upstream_bounded(stream, 70000)
        self.assertEqual(stream.tell(), 70001)
        self.assertTrue(all(0 < n <= 65536 for n in stream.reads))

    def test_invalid_length_still_bounded(self):
        for length in ("bad", -1):
            with self.subTest(length=length), self.assertRaises(rpc.UpstreamBodyTooLarge):
                rpc.read_upstream_bounded(Stream(b"12345", length), 4)

    def test_chunked_incomplete_read(self):
        stream = Stream(b"")
        with patch.object(stream, "read", side_effect=http.client.IncompleteRead(b"short")):
            with self.assertRaises(rpc.UpstreamBodyTruncated):
                rpc.read_upstream_bounded(stream)

    def test_oversize_http_error_closed_without_reading(self):
        stream = Stream(b"ignored", LIMIT + 1)
        err = urllib.error.HTTPError("http://127.0.0.1/", 503, "busy", stream.headers, stream)
        with patch.dict(os.environ, {"L2_RPC_FILTER_UPSTREAM": "http://127.0.0.1/"}):
            state = rpc.FilterState()
        with patch.object(rpc, "STATE", state), patch.object(
            rpc.urllib.request, "urlopen", side_effect=err
        ):
            status, body, _ = send(CHAIN)
        self.assertTrue(stream.closed)
        self.assertEqual(stream.reads, [])
        self.assertEqual((status, json.loads(body)["id"]), (502, 2))


class FakeEL(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.seen.append(body)
        status, data, framing = self.server.replies.pop(0)
        self.send_response(status)
        self.send_header("Content-Type", JSON)
        if framing == "chunked":
            self.send_header("Transfer-Encoding", "chunked")
            data = b"%x\r\n" % len(data) + data + b"\r\n0\r\n\r\n"
        elif framing != "eof":
            length = len(data) if framing is None else framing
            self.send_header("Content-Length", str(length))
        self.end_headers()
        self.wfile.write(data)


class FilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.el = ThreadingHTTPServer(("127.0.0.1", 0), FakeEL)
        cls.addClassCleanup(cls.el.server_close)
        thread = threading.Thread(target=cls.el.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(cls.el.shutdown)

    def setUp(self):
        self.el.seen = []
        self.el.replies = []
        url = "http://127.0.0.1:%d" % self.el.server_port
        env = patch.dict(os.environ, {"L2_RPC_FILTER_UPSTREAM": url, "DATA_DIR": "",
                                     "no_proxy": "127.0.0.1"})
        env.start()
        self.addCleanup(env.stop)
        state = patch.object(rpc, "STATE", rpc.FilterState())
        state.start()
        self.addCleanup(state.stop)

    def reply(self, ident, result="ok", *, status=200, framing=None):
        response = {"jsonrpc": "2.0", "id": ident, "result": result}
        self.el.replies.append((status, json.dumps(response).encode(), framing))
        return response

    def assert_failure(self, response, ident, message):
        status, body, ctype = response
        self.assertEqual((status, ctype), (502, JSON))
        result = json.loads(body)
        self.assertEqual(result["id"], ident)
        self.assertEqual(result["error"]["code"], -32000)
        self.assertIn(message, result["error"]["message"])
        self.assertNotIn("result", result)

    def test_exact_limit_and_unchanged_inbound_limit(self):
        self.assertEqual(rpc.MAX_BODY_BYTES, 1024 * 1024)
        self.assertEqual(rpc.MAX_RESPONSE_BYTES, LIMIT)
        data = b'{"id":2,"result":"ok"}'.ljust(LIMIT)
        for framing in (None, "eof"):
            self.el.replies.append((200, data, framing))
            self.assertEqual(send(CHAIN), (200, data, JSON))

    def test_oversize_success_and_http_error(self):
        for status in (200, 503):
            for framing in (LIMIT + 1, "chunked", "eof"):
                with self.subTest(status=status, framing=framing):
                    data = b"" if isinstance(framing, int) else b"x" * (LIMIT + 1)
                    self.el.replies.append((status, data, framing))
                    self.assert_failure(send(CHAIN), 2, "exceeds max")

    def test_short_body_even_if_valid_json(self):
        for status in (200, 429):
            with self.subTest(status=status):
                self.el.replies.append((status, b'{"id":2,"result":1}', 41))
                self.assert_failure(send(CHAIN), 2, "upstream response truncated")

    def test_all_forwarded_batch_fails_as_a_unit(self):
        for size, reason in ((41, "truncated"), (LIMIT + 1, "exceeds max")):
            self.el.replies.append((200, b"[]", size))
            self.assert_failure(send([CHAIN, TX]), None, reason)
        self.assertEqual([json.loads(b) for b in self.el.seen], [[CHAIN, TX]] * 2)

    def test_write_and_all_allowed_batch_sent_verbatim_once(self):
        for request in (TX, [TX, CHAIN]):
            raw = json.dumps(request, indent=2).encode()
            result = b'{"jsonrpc":"2.0","id":"write","result":"0xabc"}'
            if isinstance(request, list):
                result = b'[' + result + b',{"jsonrpc":"2.0","id":2,"result":"0x354"}]'
            self.el.replies.append((200, result, None))
            self.assertEqual(rpc.handle_jsonrpc_body(raw, JSON), (200, result, JSON))
            self.assertEqual(self.el.seen, [raw])
            self.el.seen.clear()

    def test_write_error_preserved_without_retry(self):
        data = b'{"jsonrpc":"2.0","id":"write","error":{"code":-32000,"message":"busy"}}'
        self.el.replies.append((429, data, None))
        self.assertEqual(send(TX), (429, data, JSON))
        self.assertEqual([json.loads(b) for b in self.el.seen], [TX])

    def test_filter_family_never_forwarded(self):
        items = [call(m, i) for i, m in enumerate(FILTERS + ("eth_newPendingTransactionFilter",))]
        with patch.object(rpc, "_forward") as forward:
            for item in items:
                self.assertEqual(json.loads(send(item)[1])["error"]["code"], -32601)
            status, body, _ = send(items)
            self.assertEqual(status, 200)
            self.assertEqual([(r["id"], r["error"]["code"]) for r in json.loads(body)],
                             [(x["id"], -32601) for x in items])
            forward.assert_not_called()

    def test_notifications_skip_local_and_upstream_work(self):
        notes = [notification(x) for x in (CHAIN, TX, VERSION, DENIED, call("admin_peers"))]
        with patch.object(rpc, "_forward") as forward, patch.object(rpc, "fortel2_versions_result") as read:
            for request in notes + [notes]:
                self.assertEqual(send(request), (200, b"", "text/plain"))
            forward.assert_not_called()
            read.assert_not_called()

    def test_missing_id_without_a_string_method_is_invalid(self):
        with patch.object(rpc, "_forward") as forward:
            for bad in ({}, {"jsonrpc": "2.0", "method": 42}):
                with self.subTest(bad=bad):
                    status, body, _ = send(bad)
                    self.assertEqual(status, 200)
                    response = json.loads(body)
                    self.assertIsNone(response["id"])
                    self.assertEqual(response["error"]["code"], -32600)
            forward.assert_not_called()

    def test_batch_retains_invalid_item_but_omits_notification(self):
        with patch.object(rpc, "_forward") as forward:
            status, body, _ = send([{}, notification(TX), DENIED])
            self.assertEqual(status, 200)
            self.assertEqual(
                [(r["id"], r["error"]["code"]) for r in json.loads(body)],
                [(None, -32600), (4, -32601)],
            )
            forward.assert_not_called()

    def test_null_id_is_a_request(self):
        logs = call("eth_getLogs", None)
        self.reply(None, [])
        self.assertEqual(json.loads(send(logs)[1])["result"], [])
        self.assertEqual([json.loads(b) for b in self.el.seen], [logs])
        result = json.loads(send(call("fortel2_versions", None))[1])
        self.assertIsNone(result["id"])
        self.assertEqual(result["result"]["schema"], 1)
        self.assertEqual(len(self.el.seen), 1)

    def test_mixed_local_read_write_and_omissions_in_order(self):
        logs = call("eth_getLogs", 5)
        tx_result = self.reply("write", "0xabc")
        log_result = self.reply(5, [])
        status, body, _ = send([notification(CHAIN), TX, DENIED, VERSION,
                                notification(VERSION), notification(TX), logs])
        self.assertEqual(status, 200)
        self.assertEqual([json.loads(b) for b in self.el.seen], [TX, logs])
        tx, error, versions, events = json.loads(body)
        self.assertEqual((tx, events), (tx_result, log_result))
        self.assertEqual((error["id"], error["error"]["code"]), (4, -32601))
        self.assertEqual(versions["id"], 3)
        self.assertEqual(versions["result"], {"schema": 1, "components": {
            "op-reth": None, "op-node": None, "op-batcher": None, "op-proposer": None,
        }})

    def test_mixed_per_item_failure_preserves_write(self):
        for length, reason in ((999, "truncated"), (LIMIT + 1, "exceeds max")):
            self.el.replies.append((503, b"", length))
            expected = self.reply("write", "0xabc")
            status, body, _ = send([CHAIN, VERSION, TX])
            self.assertEqual(status, 502)
            error, versions, tx = json.loads(body)
            self.assertEqual((error["id"], error["error"]["code"]), (2, -32000))
            self.assertIn(reason, error["error"]["message"])
            self.assertEqual(versions["id"], 3)
            self.assertEqual(tx, expected)
        self.assertEqual([json.loads(b) for b in self.el.seen], [CHAIN, TX] * 2)

    def test_mixed_first_error_and_non_json(self):
        self.el.replies.extend([(429, b"busy", None), (200, b"{}", 41)])
        status, body, _ = send([TX, VERSION, CHAIN])
        self.assertEqual(status, 429)
        first, _, last = json.loads(body)
        self.assertEqual((first["id"], first["error"]["code"]), ("write", -32000))
        self.assertIn("non-JSON", first["error"]["message"])
        self.assertEqual((last["id"], last["error"]["message"]), (2, "upstream response truncated"))

    def test_mixed_counts_raw_bytes_before_normalizing(self):
        self.el.replies.extend([(200, b'{"id":2}'.ljust(300), None)] * 2)
        with patch.object(rpc, "MAX_RESPONSE_BYTES", 512):
            self.assert_failure(send([CHAIN, DENIED, CHAIN]), None, "exceeds max")

    def test_raw_and_local_share_the_budget(self):
        self.el.replies.append((200, b'{"id":2}'.ljust(480), None))
        with patch.object(rpc, "MAX_RESPONSE_BYTES", 512):
            self.assert_failure(send([VERSION, CHAIN]), None, "exceeds max")

    def test_assembly_counts_versions_errors_and_json_framing(self):
        batch = [VERSION, DENIED, notification(TX)]
        status, body, _ = send(batch)
        self.assertEqual((status, len(json.loads(body))), (200, 2))
        with patch.object(rpc, "MAX_RESPONSE_BYTES", len(body)):
            self.assertEqual(send(batch)[1], body)
        with patch.object(rpc, "MAX_RESPONSE_BYTES", len(body) - 1):
            self.assert_failure(send(batch), None, "exceeds max")
        self.assertEqual(self.el.seen, [])

    def test_assembly_counts_expanded_json(self):
        data = json.dumps({"id": 2, "result": "é" * 80}, ensure_ascii=False).encode()
        self.el.replies.append((200, data, None))
        with patch.object(rpc, "MAX_RESPONSE_BYTES", 400):
            self.assert_failure(send([CHAIN, DENIED]), None, "exceeds max")

    def test_wire_empty_notification_then_short_write_on_same_connection(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), rpc.Handler) as server:
            thread = threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            conn = http.client.HTTPConnection(*server.server_address, timeout=5)
            try:
                conn.request("POST", "/", json.dumps(notification(TX)), {"Content-Type": JSON})
                reply = conn.getresponse()
                self.assertEqual((reply.status, reply.getheader("Content-Length"), reply.read()),
                                 (200, "0", b""))
                self.assertEqual(self.el.seen, [])
                sock = conn.sock
                self.el.replies.append((200, b'{"result":"0xabc"}', 41))
                conn.request("POST", "/", json.dumps(TX), {"Content-Type": JSON})
                self.assertIs(conn.sock, sock)
                reply = conn.getresponse()
                self.assert_failure((reply.status, reply.read(), reply.getheader("Content-Type")),
                                    "write", "upstream response truncated")
                self.assertEqual([json.loads(b) for b in self.el.seen], [TX])
            finally:
                conn.close()
                server.shutdown()
                thread.join()

    def test_mixed_overflow_after_write_leaves_later_items_unprocessed(self):
        # A mixed batch can exceed the reply budget after a write has already
        # reached the execution client. Later items may remain unprocessed.
        # HTTP 502 cannot establish whether the first write executed; reconcile
        # by transaction hash before retrying.
        read = call("eth_getLogs", 5)
        second_write = dict(call("eth_sendRawTransaction", "write2"), params=["0x01"])
        self.reply("write", "0xabc")
        self.reply(5, "x" * 365)
        with patch.object(rpc, "MAX_RESPONSE_BYTES", 512):
            self.assert_failure(
                send([TX, VERSION, read, second_write]), None, "exceeds max"
            )
        self.assertEqual(
            [json.loads(body) for body in self.el.seen],
            [TX, read],
        )

    def test_loopback_only(self):
        with self.assertRaises(SystemExit):
            rpc.require_loopback_listen("0.0.0.0")
        with self.assertRaises(SystemExit):
            rpc.require_loopback_upstream("https://example.invalid/")


class LimitServer(ThreadingHTTPServer):
    request_queue_size = 64

    def handle_error(self, request, client_address):
        # Some tests deliberately disconnect during a reply.
        if not isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            super().handle_error(request, client_address)


class RecordingEL(BaseHTTPRequestHandler):
    """Record work at the EL, including requests whose clients go away."""

    def log_message(self, *args):
        pass

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        el = self.server
        with el.lock:
            el.seen.append(request)
            el.active += 1
            el.peak = max(el.peak, el.active)
        try:
            if el.respond and el.respond(self, request):
                return  # The test supplied a custom reply.
        finally:
            # End the operation before the next request can see its reply.
            with el.lock:
                el.active -= 1

        def result(item):
            return {"jsonrpc": "2.0", "id": item["id"], "result": "ok"}

        out = [result(item) for item in request] if isinstance(request, list) else result(request)
        self.reply(200, json.dumps(out).encode())

    def reply(self, status, data, length=None):
        self.send_response(status)
        self.send_header("Content-Type", JSON)
        self.send_header("Content-Length", str(len(data) if length is None else length))
        self.end_headers()
        self.wfile.write(data)
        return True


class LimitTests(unittest.TestCase):
    """D-0188 origin limits. Both HTTP hops use ephemeral loopback ports."""

    unknown = {"code": -32000, "message": "upstream timeout; execution unknown"}
    skipped = {"code": -32000, "message": "not executed: request deadline exceeded"}

    def serve(self, handler):
        server = LimitServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        thread = threading.Thread(target=server.serve_forever, args=(0.01,), daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        return server

    def setUp(self):
        self.el = self.serve(RecordingEL)
        self.el.seen = []
        self.el.lock = threading.Lock()
        self.el.active = self.el.peak = 0
        self.el.respond = None
        env = patch.dict(os.environ, {
            "L2_RPC_FILTER_UPSTREAM": "http://127.0.0.1:%d" % self.el.server_port,
            "L2_RPC_FILTER_MAX_INFLIGHT": "1", "DATA_DIR": "", "no_proxy": "127.0.0.1",
        })
        env.start()
        self.addCleanup(env.stop)
        state = patch.object(rpc, "STATE", rpc.FilterState())
        state.start()
        self.addCleanup(state.stop)
        self.gate = rpc.STATE.gate

        class QuietFilter(rpc.Handler):
            def log_message(self, *args):
                pass

        self.addr = self.serve(QuietFilter).server_address

    def post(self, request, timeout=5):
        conn = http.client.HTTPConnection(*self.addr, timeout=timeout)
        try:
            conn.request("POST", "/", json.dumps(request), {"Content-Type": JSON})
            response = conn.getresponse()
            data = response.read()
            return response.status, response.headers, json.loads(data) if data else None
        finally:
            conn.close()

    def raw(self, request):
        sock = socket.create_connection(self.addr, timeout=3)
        self.addCleanup(sock.close)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        data = json.dumps(request).encode()
        sock.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: %d\r\n\r\n" % len(data) + data)
        return sock

    def wait_for_gate(self, active, waiting=0):
        end = time.monotonic() + 2
        while time.monotonic() < end:
            with self.gate._cond:
                if (self.gate._active, self.gate._waiting) == (active, waiting):
                    return
            time.sleep(0.005)
        self.fail(f"expected {active} active and {waiting} waiting")

    def test_limits_and_startup_validation(self):
        key = "L2_RPC_FILTER_MAX_INFLIGHT"
        del os.environ[key]
        self.assertEqual(rpc.FilterState().gate.limit, 12)
        self.assertEqual((rpc.MAX_SLOT_WAITERS, rpc.SLOT_WAIT_SECS), (64, 5))
        self.assertEqual((rpc.REQUEST_DEADLINE_SECS, rpc.MAX_BATCH_ITEMS), (30, 100))
        self.assertEqual((rpc.BODY_READ_DEADLINE_SECS, rpc.Handler.timeout), (15, 120))
        for bad in ("0", "-1", "1.5", "one", "", "1_0", "\u0664"):
            with self.subTest(value=bad), self.assertRaisesRegex(SystemExit, key):
                os.environ[key] = bad
                rpc.FilterState()

    def test_peak_at_el_is_bounded_on_loopback(self):
        os.environ["L2_RPC_FILTER_MAX_INFLIGHT"] = "3"
        rpc.STATE = rpc.FilterState()
        self.gate = rpc.STATE.gate
        self.el.respond = lambda *_: time.sleep(0.04)
        calls = [call("eth_chainId", i) for i in range(15)]
        with ThreadPoolExecutor(max_workers=len(calls)) as pool:
            replies = list(pool.map(self.post, calls))
        self.assertEqual([(s, r["id"]) for s, _, r in replies], [(200, i) for i in range(15)])
        self.assertCountEqual(self.el.seen, calls)
        self.assertEqual(self.el.peak, 3)
        self.wait_for_gate(0)

    def test_mixed_batch_uses_one_slot_for_all_forwards(self):
        active = []
        self.el.respond = lambda *_: active.append(self.gate._active)
        with patch.object(self.gate, "acquire", wraps=self.gate.acquire) as acquire:
            status, _, out = self.post([TX, VERSION, CHAIN, DENIED, TX])
        self.assertEqual(active, [1, 1, 1])
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in out], ["write", 3, 2, 4, "write"])
        self.assertEqual(self.el.seen, [TX, CHAIN, TX])
        self.assertEqual(self.el.peak, 1)
        acquire.assert_called_once()
        self.wait_for_gate(0)

    def test_busy_write_never_forwarded_and_local_answers_need_no_slot(self):
        entered, release = threading.Event(), threading.Event()

        def hold(handler, request):
            entered.set()
            release.wait(5)

        self.el.respond = hold
        with patch.object(rpc, "SLOT_WAIT_SECS", 0.06), ThreadPoolExecutor(1) as pool:
            first = pool.submit(self.post, CHAIN)
            try:
                self.assertTrue(entered.wait(2))
                with patch.object(self.gate, "acquire", wraps=self.gate.acquire) as acquire:
                    self.assertEqual(self.post(VERSION)[2]["result"]["schema"], 1)
                    self.assertEqual(self.post(DENIED)[2]["error"]["code"], -32601)
                    self.assertIsNone(self.post(notification(TX))[2])
                    self.assertEqual(len(self.post([VERSION, DENIED, notification(TX)])[2]), 2)
                    acquire.assert_not_called()
                for request, ident in ((TX, "write"), ([TX, CHAIN], None), ([TX, VERSION], None)):
                    status, headers, out = self.post(request)
                    self.assertEqual((status, headers["Retry-After"], out["id"]), (503, "1", ident))
                    self.assertEqual(out["error"], {
                        "code": -32000, "message": "filter busy; request not forwarded",
                    })
                self.assertEqual(self.el.seen, [CHAIN])
                self.wait_for_gate(1)
            finally:
                release.set()
            self.assertEqual(first.result()[0], 200)
        self.wait_for_gate(0)

    def test_full_queue_refuses_immediately_then_waiter_runs(self):
        with patch.object(rpc, "MAX_SLOT_WAITERS", 1), ThreadPoolExecutor(1) as pool:
            self.assertTrue(self.gate.acquire())
            try:
                queued = pool.submit(self.post, TX)
                self.wait_for_gate(1, 1)
                self.assertEqual(self.post(CHAIN, timeout=1)[0], 503)
                self.assertEqual(self.el.seen, [])
            finally:
                self.gate.release()
            self.assertEqual(queued.result()[0], 200)
        self.assertEqual(self.el.seen, [TX])
        self.wait_for_gate(0)

    def test_client_that_never_reads_does_not_hold_a_slot(self):
        writing, finished = threading.Event(), threading.Event()
        write = rpc._write_json

        def observe(handler, status, payload, *args, **kwargs):
            if len(payload) < 1024 * 1024:
                return write(handler, status, payload, *args, **kwargs)
            handler.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 8192)
            writing.set()
            try:
                return write(handler, status, payload, *args, **kwargs)
            finally:
                finished.set()

        def big_reply(handler, request):
            if request == CHAIN:
                return handler.reply(200, b'{"id":2,"result":"' + b"x" * (4 << 20) + b'"}')

        self.el.respond = big_reply
        with patch.object(rpc, "_write_json", observe), patch.object(rpc, "SLOT_WAIT_SECS", 0.3):
            stalled = self.raw(CHAIN)
            try:
                self.assertTrue(writing.wait(3))
                self.assertEqual(self.post(TX)[0], 200)
                self.assertFalse(finished.is_set())
                self.assertEqual(self.el.seen, [CHAIN, TX])
            finally:
                stalled.close()
                self.assertTrue(finished.wait(2))
        self.wait_for_gate(0)

    def test_slots_return_after_upstream_errors_and_disconnect(self):
        entered, release = threading.Event(), threading.Event()

        def respond(handler, request):
            if request["id"] == "error":
                return handler.reply(503, b'{"id":"error","error":{"code":-32000}}')
            if request["id"] == "large":
                return handler.reply(200, b"", LIMIT + 1)
            if request["id"] == "dropped":
                return True
            if request["id"] == "disconnect":
                entered.set()
                release.wait(5)

        self.el.respond = respond
        expected = []
        for ident, want in (("success", 200), ("error", 503), ("large", 502), ("dropped", 502)):
            request = call("eth_chainId", ident)
            for body in (request, [VERSION, request]):
                with self.subTest(ident=ident, batch=isinstance(body, list)):
                    status, headers, _ = self.post(body)
                    self.assertEqual(status, want)
                    self.assertNotIn("Retry-After", headers)
                    self.wait_for_gate(0)
                    expected.append(request)
                    self.assertEqual(self.el.seen, expected)
        gone = call("eth_chainId", "disconnect")
        sock = self.raw(gone)
        try:
            self.assertTrue(entered.wait(2))
            self.wait_for_gate(1)
        finally:
            sock.close()
            release.set()
        self.wait_for_gate(0)
        self.assertEqual(self.post(TX)[0], 200)
        self.assertEqual(self.el.seen, expected + [gone, TX])

    def test_mixed_deadline_keeps_write_and_only_marks_inflight_unknown(self):
        def slow(handler, item):
            if item in (TX, CHAIN):
                time.sleep(0.4)

        self.el.respond = slow
        later = call("eth_sendRawTransaction", "later")
        batch = [TX, VERSION, CHAIN, later, notification(TX), DENIED, call("eth_call", None)]
        with patch.object(rpc, "REQUEST_DEADLINE_SECS", 0.6):
            status, _, out = self.post(batch)
        self.assertEqual(self.el.seen, [TX, CHAIN])
        self.assertEqual(status, 502)
        self.assertEqual([r["id"] for r in out], ["write", 3, 2, "later", 4, None])
        self.assertEqual(out[0]["result"], "ok")
        self.assertEqual(out[1]["result"]["schema"], 1)
        self.assertEqual(out[2]["error"], self.unknown)
        self.assertEqual(out[3]["error"], self.skipped)
        self.assertEqual(out[4]["error"]["code"], -32601)
        self.assertEqual(out[5]["error"], self.skipped)
        self.wait_for_gate(0)

    def test_expiry_between_items_never_sends_the_next_write(self):
        # Spend the last of the budget on a local item between two forwards.
        clock = SimpleNamespace(now=100.0)
        clock.monotonic = lambda: clock.now

        def versions():
            clock.now += 30
            return {"schema": 1}

        with patch.object(rpc, "time", clock), patch.object(rpc, "fortel2_versions_result", versions):
            status, _, out = self.post([CHAIN, VERSION, TX, CHAIN])
        self.assertEqual((status, self.el.seen), (502, [CHAIN]))
        self.assertEqual(out[0]["result"], "ok")
        self.assertEqual(out[1]["result"], {"schema": 1})
        self.assertEqual([r["error"] for r in out[2:]], [self.skipped, self.skipped])

    def test_slot_wait_counts_against_request_deadline(self):
        # Queue for 0.4 s, then need 0.4 s at the EL. Only 0.2 s should be left.
        self.el.respond = lambda *_: time.sleep(0.4)
        with patch.object(rpc, "REQUEST_DEADLINE_SECS", 0.6), ThreadPoolExecutor(1) as pool:
            self.assertTrue(self.gate.acquire())
            try:
                queued = pool.submit(self.post, TX)
                self.wait_for_gate(1, 1)
                start = time.monotonic()
                time.sleep(0.4)
            finally:
                self.gate.release()
            status, _, out = queued.result()
            elapsed = time.monotonic() - start
        self.assertEqual(self.el.seen, [TX])
        self.assertEqual(status, 502)
        self.assertEqual((out["id"], out["error"]), ("write", self.unknown))
        self.assertLess(elapsed, 0.78)
        self.wait_for_gate(0)

    def test_trickling_upstream_body_times_out_once(self):
        def trickle(handler, request):
            handler.send_response(request["id"])
            handler.send_header("Content-Length", "100")
            handler.end_headers()
            for _ in range(100):
                handler.wfile.write(b" ")
                time.sleep(0.03)
            return True

        self.el.respond = trickle
        with patch.object(rpc, "REQUEST_DEADLINE_SECS", 0.2):
            for code in (200, 503):
                request = call("eth_chainId", code)
                start = time.monotonic()
                status, _, out = self.post(request)
                self.assertLess(time.monotonic() - start, 1)
                self.assertEqual((status, out["id"], out["error"]), (502, code, self.unknown))
                self.wait_for_gate(0)
        self.assertEqual(self.el.seen, [call("eth_chainId", 200), call("eth_chainId", 503)])

    def test_timeout_variants_never_retry_a_write(self):
        for exc in (TimeoutError(), socket.timeout(), urllib.error.URLError(socket.timeout()),
                    urllib.error.URLError(TimeoutError())):
            for body, ident in ((TX, "write"), ([TX, CHAIN], None), ([TX, DENIED, CHAIN], "write")):
                with self.subTest(exc=exc, body=body), patch.object(
                    rpc.urllib.request, "urlopen", side_effect=exc
                ) as opened:
                    status, payload, _ = send(body)
                    opened.assert_called_once()
                    self.assertEqual(status, 502)
                    out = json.loads(payload)
                    if isinstance(out, list):
                        self.assertEqual(out[2]["error"], self.skipped)
                        out = out[0]
                    self.assertEqual(out["id"], ident)
                    self.assertEqual(out["error"], self.unknown)
                    self.wait_for_gate(0)
        self.assertEqual(self.el.seen, [])

    def test_100_pass_and_101_count_every_item_before_filtering(self):
        batch = [call("eth_chainId", i) for i in range(100)]
        status, _, out = self.post(batch)
        self.assertEqual(status, 200)
        self.assertEqual([item["id"] for item in out], list(range(100)))
        self.assertEqual(self.el.seen, [batch])
        self.el.seen.clear()
        for extra in (TX, notification(TX), DENIED, VERSION, None):
            with self.subTest(extra=extra):
                status, _, out = self.post(batch + [extra])
                self.assertEqual(status, 200)
                self.assertEqual(out, {"jsonrpc": "2.0", "id": None, "error": {
                    "code": -32600, "message": "batch exceeds max 100 items",
                }})
        self.assertEqual(self.el.seen, [])

    def test_trickled_body_hits_total_deadline_and_closes(self):
        chunked = b"Transfer-Encoding: chunked\r\n"
        cases = (
            (b"Content-Length: 100\r\n", b""),
            (chunked, b"64\r\n"),
            (chunked, b""),              # Still reading the size line.
            (chunked, b"0\r\nX: "),      # Still reading a trailer.
        )
        with patch.object(rpc, "BODY_READ_DEADLINE_SECS", 0.2):
            for header, prefix in cases:
                with self.subTest(header=header, prefix=prefix), socket.create_connection(
                    self.addr, timeout=2
                ) as sock:
                    sock.sendall(b"POST / HTTP/1.1\r\nHost: x\r\n" + header + b"\r\n" + prefix)
                    start = time.monotonic()
                    for _ in range(50):
                        sock.sendall(b"0")
                        if select.select([sock], [], [], 0.02)[0]:
                            break
                    else:
                        self.fail("trickling kept the connection open")
                    data = bytearray()
                    try:
                        while True:
                            block = sock.recv(4096)
                            if not block:
                                break
                            data.extend(block)
                    except ConnectionResetError:
                        pass
                    elapsed = time.monotonic() - start
                    self.assertGreaterEqual(elapsed, 0.16)
                    self.assertLess(elapsed, 0.9)
                    self.assertIn(b" 400 ", data)
                    self.assertIn(b"Connection: close", data)
                    self.assertIn(b"body not received within 0.2 s", data)
        self.assertEqual(self.el.seen, [])

    def test_incomplete_body_does_not_hold_slot(self):
        waiting = threading.Event()
        read = rpc.DeadlineReader.read

        def observe(reader, size):
            waiting.set()
            return read(reader, size)

        with patch.object(rpc.DeadlineReader, "read", observe), socket.create_connection(
            self.addr, timeout=2
        ) as sock:
            sock.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 100\r\n\r\n{")
            self.assertTrue(waiting.wait(1))
            self.assertEqual(self.post(TX, timeout=1)[0], 200)
            self.assertEqual(self.el.seen, [TX])
            sock.shutdown(socket.SHUT_WR)
            with http.client.HTTPResponse(sock) as response:
                response.begin()
                self.assertEqual(response.status, 400)
                self.assertEqual(response.getheader("Connection"), "close")

    def test_keep_alive_restores_idle_timeout_after_body(self):
        conn = http.client.HTTPConnection(*self.addr, timeout=3)
        self.addCleanup(conn.close)
        with patch.object(rpc, "BODY_READ_DEADLINE_SECS", 0.15):
            conn.request("POST", "/", json.dumps(CHAIN))
            sock = conn.sock
            self.assertEqual(json.loads(conn.getresponse().read())["id"], 2)
            time.sleep(0.3)
            conn.request("POST", "/", json.dumps(TX))
            self.assertIs(conn.sock, sock)
            self.assertEqual(json.loads(conn.getresponse().read())["id"], "write")
        self.assertEqual(self.el.seen, [CHAIN, TX])

    def test_idle_connection_expires(self):
        with patch.object(rpc.Handler, "timeout", 0.2):
            sock = self.raw(CHAIN)
            response = http.client.HTTPResponse(sock)
            response.begin()
            self.assertEqual(json.loads(response.read())["id"], 2)
            self.assertEqual(sock.recv(1), b"")
        self.assertEqual(self.el.seen, [CHAIN])


if __name__ == "__main__":
    unittest.main()
