"""Stop a start_bg daemon. Its double fork rules out shell wait(1)."""
import fcntl
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time


GRACE = {
    "op-reth": 15, "op-reth-verifier": 15,
    "op-node": 15, "op-reth-node": 15, "op-reth-verifier-node": 15,
    "op-batcher": 30, "op-proposer": 30, "l2-rpc-filter": 5,
}
POLL = 0.2
KILL_WAIT = 5


def identity(pid):
    """Return a stable fingerprint, or None for a dead process. Never log argv."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    result = subprocess.run(
        ["/bin/ps", "-p", str(pid), "-o", "uid=,stat=,lstart=,comm="],
        capture_output=True, timeout=2, env={"LC_ALL": "C"},
    )
    if result.returncode:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return None
        raise RuntimeError("cannot verify process identity")
    fields = result.stdout.split(None, 7)
    if len(fields) >= 2 and fields[1].startswith(b"Z"):
        return None
    if len(fields) != 8 or int(fields[0]) != os.getuid():
        raise RuntimeError("unexpected process owner or ps output")
    return tuple(fields[2:7]), fields[7].strip()


def owns_log(pid, logfile):
    """start_bg redirects both descriptors before exec, including custom binaries."""
    target = logfile.stat()
    if not stat.S_ISREG(target.st_mode):
        return False
    if sys.platform == "darwin":
        result = subprocess.run(
            ["/usr/sbin/lsof", "-nP", "-a", "-p", str(pid), "-d", "1,2", "-FfDi"],
            capture_output=True, text=True, timeout=3,
        )
        records = re.findall(r"^f([12])\nD(0x[0-9a-fA-F]+)\ni(\d+)$", result.stdout, re.M)
        return result.returncode == 0 and {
            (fd, int(dev, 16), int(ino)) for fd, dev, ino in records
        } == {(fd, target.st_dev, target.st_ino) for fd in ("1", "2")}
    return all(os.path.samestat(target, os.stat(f"/proc/{pid}/fd/{fd}")) for fd in (1, 2))


def read_pidfile(path):
    # Keep replacement files, even if they happen to contain the same PID.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise RuntimeError("unsafe pidfile")
        raw = os.read(fd, 32)
        if not re.fullmatch(rb"[1-9][0-9]{0,9}\n?", raw) or not 1 < int(raw) < 2**31:
            raise RuntimeError("invalid pidfile")
        return int(raw), info.st_dev, info.st_ino, info.st_mtime_ns
    finally:
        os.close(fd)


def stop(name, pid_dir, log_dir, expected_pid=""):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
        raise RuntimeError("invalid service name")
    path = pid_dir / (name + ".pid")
    logfile = log_dir / (name + ".log")
    try:
        original = read_pidfile(path)
    except FileNotFoundError:
        print(f"{name} not running (no pidfile)")
        return
    pid = original[0]
    if expected_pid and str(pid) != expected_pid:
        raise RuntimeError("pidfile changed after sidecar checks")
    initial = identity(pid)

    def unchanged():
        if read_pidfile(path) != original:
            raise RuntimeError("pidfile changed during shutdown")

    def alive(*, before_signal=False):
        current = identity(pid)
        if current is None:
            return False
        # macOS can shorten comm during exit. Allow the entire grace
        # period for teardown, but never signal a changed executable.
        if current[0] != initial[0] or (before_signal and current != initial):
            raise RuntimeError("process identity changed during shutdown")
        return True

    def send(sig):
        if not alive(before_signal=True):
            return False
        try:
            matches = owns_log(pid, logfile)
        except OSError:
            if not alive(before_signal=True):
                return False
            raise
        if not alive(before_signal=True):
            return False
        if not matches:
            raise RuntimeError("process does not own the expected service log")
        unchanged()
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            return False
        return True

    def exited(timeout):
        deadline = time.monotonic() + timeout
        while alive():
            unchanged()
            left = deadline - time.monotonic()
            if left <= 0:
                return False
            time.sleep(min(POLL, left))
        return True

    started = time.monotonic()
    outcome = "stale pidfile"
    if initial is not None:
        grace = GRACE.get(name, 10)
        print(f"Stopping {name} (pid {pid}, grace {grace}s)", flush=True)
        send(signal.SIGTERM)
        outcome = "graceful"
        if not exited(grace):
            print(f"WARN: {name} pid {pid} exceeded {grace}s, attempting SIGKILL",
                  file=sys.stderr, flush=True)
            if send(signal.SIGKILL):
                if not exited(KILL_WAIT):
                    raise RuntimeError(f"pid {pid} still alive after SIGKILL")
                outcome = "forced"

    # Serialize the final check + unlink with start_bg publishing a new PID.
    directory = os.open(pid_dir, os.O_RDONLY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        unchanged()
        path.unlink()
    finally:
        os.close(directory)
    print(f"Stopped {name} (pid {pid}, {outcome}, {time.monotonic() - started:.3f}s)")


if __name__ == "__main__":
    try:
        stop(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]), sys.argv[4])
    except (OSError, RuntimeError, subprocess.TimeoutExpired, ValueError) as exc:
        sys.exit(f"ERROR: cannot confirm shutdown of {sys.argv[1]}: {exc}")
