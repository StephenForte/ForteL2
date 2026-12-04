#!/usr/bin/env bash
# Record the version of a component this invocation actually launched.
#
# Sourced by the Sepolia start scripts. Never sourced for its side effects:
# every function returns 0. A missed record must not stop the chain.
#
# start_bg returns 0 without re-exec when the pidfile is already alive.
# Callers pass the pid from before start_bg; we write only when the pidfile
# afterwards names a different live pid. A rerun that does not launch leaves
# the previous record untouched.
#
# Records live at $DATA_DIR/versions/<component>.json and are read by
# scripts/rpc-method-filter.py at request time. The public door rebuilds its
# answer from a closed set of fields, so this writer stores only a version,
# a one-line raw string, and started_at. op-reth --version is multi-line and
# can carry a build path; only the Version and Commit SHA lines are kept.

component_version_pid() {
  local name="${1:-}" pidfile
  [[ -n "${PID_DIR:-}" && -n "$name" ]] || return 0
  pidfile="$PID_DIR/$name.pid"
  [[ -f "$pidfile" ]] || return 0
  tr -d '[:space:]' <"$pidfile" 2>/dev/null || true
  return 0
}

# record_component_version_if_started COMPONENT PID_NAME BINARY PID_BEFORE [CUSTOM] [STARTED_AT]
# CUSTOM is 1 for a build that may have no --version (fortel2-batcher / fortel2-proposer).
# STARTED_AT is unix seconds captured at launch; default is now.
record_component_version_if_started() {
  local component="${1:-}"
  local pid_name="${2:-}"
  local binary="${3:-}"
  local pid_before="${4:-}"
  local custom="${5:-0}"
  local started_at="${6:-}"
  local pid_after="" dest out

  case "$component" in
    op-reth | op-node | op-batcher | op-proposer) ;;
    *)
      echo "WARN: version record ignored for an unexpected component" >&2
      return 0
      ;;
  esac
  [[ "$component" == "$pid_name" ]] || {
    echo "WARN: version record skipped for ${component}" >&2
    return 0
  }
  if [[ -z "${DATA_DIR:-}" ]]; then
    echo "WARN: version record skipped for ${component} (DATA_DIR unset)" >&2
    return 0
  fi

  if [[ -n "${PID_DIR:-}" && -f "$PID_DIR/$pid_name.pid" ]]; then
    pid_after="$(tr -d '[:space:]' <"$PID_DIR/$pid_name.pid" 2>/dev/null || true)"
  fi
  # Same pid as before start_bg: this invocation did not launch the process.
  if [[ -z "$pid_after" || "$pid_after" == "$pid_before" ]]; then
    return 0
  fi
  if [[ ! "$pid_after" =~ ^[0-9]+$ ]] || ! kill -0 "$pid_after" 2>/dev/null; then
    return 0
  fi

  dest="${DATA_DIR}/versions/${component}.json"
  if [[ -z "$started_at" ]]; then
    started_at="$(date +%s 2>/dev/null || true)"
  fi
  if [[ ! "$started_at" =~ ^[0-9]+$ ]]; then
    rm -f -- "$dest" 2>/dev/null || true
    echo "WARN: version record skipped for ${component}" >&2
    return 0
  fi
  if [[ -z "$binary" || ! -x "$binary" ]]; then
    rm -f -- "$dest" 2>/dev/null || true
    echo "WARN: version record skipped for ${component}" >&2
    return 0
  fi
  if ! mkdir -p "${DATA_DIR}/versions" 2>/dev/null; then
    echo "WARN: version record skipped for ${component}" >&2
    return 0
  fi

  out="$("$binary" --version 2>&1 || true)"
  out="$(printf '%s' "$out" | head -c 16384 || true)"

  if ! FORTEL2_VERSION_TEXT="$out" python3 - "$dest" "$component" "$custom" "$started_at" <<'PY'
import json, os, re, sys, tempfile

dest, component, custom, started_at_s = sys.argv[1:5]
text = os.environ.get("FORTEL2_VERSION_TEXT", "")
allowed = ("op-reth", "op-node", "op-batcher", "op-proposer")


def warn(msg: str) -> None:
    sys.stderr.write(msg + "\n")


def drop() -> None:
    try:
        os.remove(dest)
    except FileNotFoundError:
        return
    except OSError:
        warn("WARN: version record could not be cleared for " + component)


if component not in allowed or os.path.basename(dest) != component + ".json":
    warn("WARN: version record refused for " + component)
    sys.exit(0)

ver_num = r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)"
version_re = re.compile(rf"^v{ver_num}$")


def clean(line: str) -> str:
    line = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", line)
    line = re.sub(r"\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)?", "", line)
    return "".join(ch for ch in line if ord(ch) >= 32 and ord(ch) != 127).strip()


def leaks(value: str) -> bool:
    return ("/" in value) or ("\\" in value) or ("://" in value) or ("@" in value)


lines = [clean(ln) for ln in text.splitlines()]
lines = [ln for ln in lines if ln][:40]
version = None
raw = None

if component == "op-reth":
    ver = None
    commit = None
    for ln in lines:
        matched = re.fullmatch(rf"op-reth Version: ({ver_num})", ln)
        if matched:
            ver = matched.group(1)
        matched = re.fullmatch(r"Commit SHA: ([0-9a-fA-F]{7,64})", ln)
        if matched:
            commit = matched.group(1).lower()
    if ver and commit:
        version = "v" + ver
        raw = f"op-reth Version: {ver} Commit SHA: {commit}"
else:
    for ln in lines:
        matched = re.fullmatch(
            rf"{re.escape(component)} version (v{ver_num})-([0-9a-fA-F]{{7,64}})-([0-9]+)",
            ln,
        )
        if matched and version_re.fullmatch(matched.group(1)):
            version = matched.group(1)
            raw = ln
            break

if version is None and custom == "1":
    version = "custom"
    raw = "custom"

try:
    started_at = int(started_at_s)
except ValueError:
    started_at = -1

if (
    version is None
    or raw is None
    or leaks(version)
    or leaks(raw)
    or (version != "custom" and not version_re.fullmatch(version))
    or started_at < 0
    or started_at > 4_102_444_800
):
    drop()
    warn("WARN: version record skipped for " + component)
    sys.exit(0)

payload = {"version": version, "raw": raw, "started_at": started_at}
parent = os.path.dirname(dest)
try:
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="." + component + ".", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, separators=(",", ":"))
            handle.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, dest)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
except Exception:
    warn("WARN: version record was not written for " + component)
    sys.exit(0)
sys.exit(0)
PY
  then
    echo "WARN: version record was not written for ${component}" >&2
  fi
  return 0
}

# Called after start_proposer_with_retry. The function sets proposer_launched=1
# only on the path that survived grace after start_bg. An already-running
# proposer leaves the flag at 0 so a rerun cannot rewrite the record.
record_launched_proposer_version() {
  local custom=0
  if [[ "${proposer_launched:-0}" != "1" ]]; then
    return 0
  fi
  if [[ "${proposer_version_custom:-0}" == "1" ]]; then
    custom=1
  fi
  record_component_version_if_started \
    op-proposer \
    op-proposer \
    "${proposer_version_bin:-}" \
    "${proposer_launch_pid_before:-}" \
    "$custom" \
    "${proposer_launch_started_at:-}" || true
  return 0
}
