"""Sequencer filter regressions. All submissions use a local fake execution client."""

import importlib.util
import http.client
import io
import json
import os
import threading
import unittest
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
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


if __name__ == "__main__":
    unittest.main()
