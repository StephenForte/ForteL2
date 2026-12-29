"""Use only disposable children and private PID/log paths. No live RPCs."""
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import stop_bg


HERE = Path(__file__).resolve().parent
CHILD = """
import signal, sys, time
def on_term(*_):
    print('term', flush=True)
    time.sleep(float(sys.argv[1]))
    sys.exit(0)
signal.signal(signal.SIGTERM, signal.SIG_IGN if sys.argv[1]=='ignore' else on_term)
print('ready', flush=True)
time.sleep(40)
"""


class ShutdownTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pidfile = self.root / "op-reth.pid"
        self.log = self.root / "op-reth.log"

    def child(self, delay, other=False):
        log = self.root / "unrelated.log" if other else self.log
        with log.open("wb") as out:
            p = subprocess.Popen([sys.executable, "-c", CHILD, str(delay)],
                                 stdout=out, stderr=out, stdin=subprocess.DEVNULL)
        def cleanup():
            if p.poll() is None:
                p.kill()
            p.wait(timeout=5)
        self.addCleanup(cleanup)
        self.pidfile.write_text(str(p.pid))
        until = time.monotonic() + 5
        while "ready" not in log.read_text():
            self.assertIsNone(p.poll())
            self.assertLess(time.monotonic(), until)
            time.sleep(.02)
        return p

    def stop(self):
        stop_bg.stop("op-reth", self.root, self.root)

    def test_graceful_exit(self):
        for delay in (0, .3, 3, 10):
            with self.subTest(delay=delay):
                p = self.child(delay)
                with patch.object(os, "kill", wraps=os.kill) as signals:
                    self.stop()
                self.assertEqual([call.args[1] for call in signals.call_args_list
                                  if call.args[1]], [signal.SIGTERM])
                self.assertEqual(p.wait(timeout=2), 0)
                self.assertFalse(self.pidfile.exists())

    def test_ignores_term(self):
        p = self.child("ignore")
        start = time.monotonic()
        with patch.dict(stop_bg.GRACE, {"op-reth": .3}):
            self.stop()
        self.assertGreaterEqual(time.monotonic() - start, .3)
        self.assertEqual(p.wait(timeout=2), -signal.SIGKILL)
        self.assertFalse(self.pidfile.exists())

    def test_wrong_process(self):
        p = self.child(0, other=True)
        self.log.touch()
        with self.assertRaisesRegex(RuntimeError, "service log"):
            self.stop()
        self.assertIsNone(p.poll())
        self.assertTrue(self.pidfile.exists())

    def test_missing_stale_and_invalid(self):
        self.stop()
        p = self.child(0)
        p.terminate()
        p.wait(timeout=5)
        self.stop()
        self.assertFalse(self.pidfile.exists())
        for raw in ("", "0", "1", "-1", "-42", "2 3", "4\n5", "abc", "9"*32):
            self.pidfile.write_text(raw)
            with patch.object(os, "kill") as signals, self.assertRaises(RuntimeError):
                self.stop()
            signals.assert_not_called()
            self.assertEqual(self.pidfile.read_text(), raw)
        self.pidfile.unlink()
        self.pidfile.symlink_to(self.log)
        with self.assertRaises(OSError):
            self.stop()

    def test_replacement_before_escalation_or_cleanup(self):
        for dies in (False, True):
            self.pidfile.write_text("9876")
            def replace(*_):
                other = self.root / "replacement"
                other.write_text("9876")
                other.replace(self.pidfile)
                if dies:
                    current.return_value = None
            with patch.object(stop_bg, "identity", return_value=("start1", "process")) as current, \
                 patch.object(stop_bg, "owns_log", return_value=True), \
                 patch.object(os, "kill", side_effect=replace) as signals, \
                 self.assertRaisesRegex(RuntimeError, "pidfile changed"):
                self.stop()
            signals.assert_called_once_with(9876, signal.SIGTERM)
            self.assertTrue(self.pidfile.exists())

    def test_exiting_name_change_can_outlast_one_poll(self):
        self.pidfile.write_text("9876")
        original = ("started", "python")
        exiting = ("started", "(python)")
        with patch.object(stop_bg, "identity", return_value=original) as current, \
             patch.object(stop_bg, "owns_log", return_value=True), \
             patch.object(os, "kill") as signals:
            def on_term(pid, sig):
                current.side_effect = [exiting, exiting, exiting, None]
            signals.side_effect = on_term
            self.stop()
        signals.assert_called_once_with(9876, signal.SIGTERM)
        self.assertFalse(self.pidfile.exists())

    def test_changed_command_blocks_escalation(self):
        self.pidfile.write_text("9876")
        with patch.object(stop_bg, "identity", return_value=("started", "first")) as current, \
             patch.object(stop_bg, "owns_log", return_value=True), \
             patch.dict(stop_bg.GRACE, {"op-reth": 0}), \
             patch.object(os, "kill") as signals, self.assertRaisesRegex(RuntimeError, "identity"):
            def on_term(pid, sig):
                current.return_value = ("started", "different")
            signals.side_effect = on_term
            self.stop()
        signals.assert_called_once_with(9876, signal.SIGTERM)
        self.assertTrue(self.pidfile.exists())

    def test_reused_pid_and_unconfirmed_kill(self):
        for reused in (True, False):
            self.pidfile.write_text("9876")
            def deliver(pid, sig):
                if reused:
                    current.return_value = ("start2", "process")
            with patch.object(stop_bg, "identity", return_value=("start1", "process")) as current, \
                 patch.object(stop_bg, "owns_log", return_value=True), \
                 patch.object(os, "kill", side_effect=deliver) as signals, \
                 patch.dict(stop_bg.GRACE, {"op-reth": 0}), \
                 patch.object(stop_bg, "KILL_WAIT", 0), \
                 self.assertRaisesRegex(RuntimeError, "identity" if reused else "still alive"):
                self.stop()
            self.assertEqual(signals.call_count, 1 if reused else 2)
            self.assertTrue(self.pidfile.exists())

    def test_sidecar_cannot_switch_pid_after_port_check(self):
        self.pidfile.write_text("9876")
        with patch.object(os, "kill") as signals, self.assertRaisesRegex(RuntimeError, "sidecar"):
            stop_bg.stop("op-reth", self.root, self.root, "9875")
        signals.assert_not_called()
        self.assertTrue(self.pidfile.exists())

    def test_refuse_escalation_after_log_owner_changes(self):
        self.pidfile.write_text("9876")
        with patch.object(stop_bg, "identity", return_value=("started", "original")), \
             patch.object(stop_bg, "owns_log", side_effect=[True, False]), \
             patch.dict(stop_bg.GRACE, {"op-reth": 0}), \
             patch.object(os, "kill") as signals, self.assertRaisesRegex(RuntimeError, "service log"):
            self.stop()
        signals.assert_called_once_with(9876, signal.SIGTERM)
        self.assertTrue(self.pidfile.exists())

    def test_service_deadlines(self):
        for name, seconds in (("op-node", 15), ("op-reth", 15), ("op-batcher", 30),
                              ("op-proposer", 30), ("l2-rpc-filter", 5)):
            self.assertEqual(stop_bg.GRACE[name], seconds)

    def test_real_shell_launcher_and_stop(self):
        scripts = self.root / "scripts"
        scripts.mkdir()
        for name in ("lib.sh", "stop_bg.py"):
            shutil.copy(HERE / name, scripts)
        (self.root / ".env").write_text("DATA_DIR=$ROOT/data\n")
        result = subprocess.run(
            ["bash", "-c", 'source scripts/lib.sh; start_bg fixture sleep 30; stop_bg fixture'],
            cwd=self.root, env={"PATH": os.environ["PATH"], "HOME": str(self.root)},
            capture_output=True, text=True, timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("graceful", result.stdout)
        self.assertFalse((self.root / "data/pids/fixture.pid").exists())

    def test_wake_aborts_on_failed_cleanup(self):
        # Copy only the wrapper. Even a regression cannot invoke the real scripts.
        shutil.copy(HERE / "dev-sleep.sh", self.root)
        (self.root / "lib.sh").write_text("L2_CHAIN_ID=852\nrequire_sepolia_env() { :; }\n")
        for name, body in (("stop", "exit 7"), ("start", "touch started")):
            path = self.root / (name + "-all-sepolia.sh")
            path.write_text("#!/bin/sh\n" + body + "\n")
            path.chmod(0o700)
        result = subprocess.run(["bash", "./dev-sleep.sh", "wake"], cwd=self.root,
                                capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 7)
        self.assertFalse((self.root / "started").exists())


if __name__ == "__main__":
    unittest.main()
