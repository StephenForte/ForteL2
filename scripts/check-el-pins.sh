#!/usr/bin/env bash
# Assert the documented sequencer / op-reth pin against local binaries.
# Mini-only for a green live run (darwin/arm64 builds). CI covers the red
# path via stubs in scripts/test-helpers.sh — GitHub runners have no pin.
#
# Sequencer pins span four commits. Release tag objects peel as follows:
#   op-node/v1.22.0      0452c554 -> f3c48c1da1119dcacdd824798737b26e3998a1e2
#   op-node/v1.22.0-rc.2 361e1e14 -> same commit
#   op-reth/v2.12.0      4f5cb465 -> 1f6ece6047a088756618670394508505591cfcc6
#   op-reth/v2.12.0-rc.1 d1e71744 -> same commit
#   op-proposer/v1.18.0      4939b2ab -> cc9e7187bc839ffcef2adbebc88bdbe806daa76a
#   op-proposer/v1.18.0-rc.2 ae1268e1 -> same commit cc9e7187bc839ffcef2adbebc88bdbe806daa76a
#   op-batcher/v1.19.1       tag object 05856b9f -> 9d19e7e98e98cd1eec32587a302d974f20c450bc
#   op-batcher/v1.19.1-rc.1  tag object b13b1e34 -> same commit 9d19e7e98e98cd1eec32587a302d974f20c450bc
#   op-batcher/v1.19.0       tag object 08afadbd -> 2ad37990e12cc9d023008aeab2c036427157efdd (skipped; must fail)
# Measured --version lines:
#   op-node version v1.22.0-f3c48c1d-1795708719
#   op-batcher version v1.19.1-9d19e7e9-1796063181
#   op-proposer version v1.18.0-cc9e7187-1795615638
#   op-reth Version: 2.12.0
#   Commit SHA: 1f6ece6047a088756618670394508505591cfcc6
#   Build Timestamp: 2026-12-07T21:18:44Z
#   Build Features: unknown
#   Build Profile: release
# Each Go release version must immediately precede its own commit.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
source "$SCRIPT_DIR/lib.sh"

# Pin measured version/commit pairs, not annotated tag objects.
PIN_OP_NODE_VERSION='v1.22.0'
PIN_OP_NODE_COMMIT='f3c48c1d'
PIN_OP_BATCHER_VERSION='v1.19.1'
PIN_OP_BATCHER_COMMIT='9d19e7e9'
PIN_OP_PROPOSER_VERSION='v1.18.0'
PIN_OP_PROPOSER_COMMIT='cc9e7187'
PIN_RETH_VERSION='2.12.0'
PIN_RETH_COMMIT='1f6ece6047a088756618670394508505591cfcc6'

FORTEL2_EL="${FORTEL2_EL:-geth}"
OP_NODE_BIN="${OP_NODE_BIN:-$BIN_DIR/op-node}"
OP_BATCHER_BIN="${OP_BATCHER_BIN:-$BIN_DIR/op-batcher}"
OP_PROPOSER_BIN="${OP_PROPOSER_BIN:-$BIN_DIR/op-proposer}"
OP_RETH_BIN="${OP_RETH_BIN:-$BIN_DIR/op-reth}"

fail_mismatch() {
  local name="$1" expected="$2" got="$3"
  echo "ERROR: $name pin mismatch" >&2
  echo "  expected: $expected" >&2
  echo "  got: $got" >&2
  exit 1
}

# Collapse --version to a single line for the "got:" message (no env dump).
oneline() {
  printf '%s' "$1" | tr '\n' ' ' | sed 's/[[:space:]]\{1,\}/ /g' | sed 's/[[:space:]]*$//'
}

require_executable() {
  local label="$1" path="$2"
  if [[ ! -e "$path" ]]; then
    fail_mismatch "$label" "executable at $path" "missing"
  fi
  if [[ ! -x "$path" ]]; then
    fail_mismatch "$label" "executable at $path" "not executable"
  fi
}

version_of() {
  local path="$1"
  # Some wrappers accept `node --version`; pin is `--version` as measured.
  "$path" --version 2>&1 || true
}

looks_like_geth() {
  local out="$1" path="$2"
  local base
  base="$(basename "$path")"
  if [[ "$base" == *geth* ]]; then
    return 0
  fi
  if echo "$out" | grep -qiE 'op-geth|[[:space:]]geth[[:space:]]|geth version' \
    && ! echo "$out" | grep -q 'Reth Version'; then
    return 0
  fi
  return 1
}

assert_macho_arm64_if_macho() {
  local label="$1" path="$2"
  command -v file >/dev/null 2>&1 || return 0
  local ft
  # -L: follow BIN_DIR symlinks. GNU file otherwise reports the link and
  # skips the Mach-O arm64 check (macOS file follows by default).
  ft="$(file -L "$path" 2>/dev/null || true)"
  if echo "$ft" | grep -q 'Mach-O'; then
    if ! echo "$ft" | grep -q 'arm64'; then
      fail_mismatch "$label architecture" "Mach-O arm64" "$(oneline "$ft")"
    fi
  fi
}

case "$FORTEL2_EL" in
  geth|reth) ;;
  *)
    fail_mismatch "FORTEL2_EL" "geth|reth" "$FORTEL2_EL"
    ;;
esac

require_executable "op-node" "$OP_NODE_BIN"
require_executable "op-batcher" "$OP_BATCHER_BIN"
require_executable "op-proposer" "$OP_PROPOSER_BIN"
require_executable "op-reth" "$OP_RETH_BIN"

NODE_VER="$(version_of "$OP_NODE_BIN")"
BATCHER_VER="$(version_of "$OP_BATCHER_BIN")"
PROPOSER_VER="$(version_of "$OP_PROPOSER_BIN")"
RETH_VER="$(version_of "$OP_RETH_BIN")"

assert_macho_arm64_if_macho "op-node" "$OP_NODE_BIN"
assert_macho_arm64_if_macho "op-batcher" "$OP_BATCHER_BIN"
assert_macho_arm64_if_macho "op-proposer" "$OP_PROPOSER_BIN"
assert_macho_arm64_if_macho "op-reth" "$OP_RETH_BIN"

if [[ "$FORTEL2_EL" == "reth" ]] && looks_like_geth "$RETH_VER" "$OP_RETH_BIN"; then
  fail_mismatch "op-reth (FORTEL2_EL=reth)" \
    "op-reth reporting op-reth Version: ${PIN_RETH_VERSION} commit ${PIN_RETH_COMMIT}" \
    "op-geth binary ($OP_RETH_BIN): $(oneline "$RETH_VER")"
fi

if ! echo "$NODE_VER" | grep -qE "v1\\.22\\.0-${PIN_OP_NODE_COMMIT}([^0-9A-Za-z]|\$)"; then
  fail_mismatch "op-node" \
    "${PIN_OP_NODE_VERSION} (${PIN_OP_NODE_COMMIT})" \
    "$(oneline "$NODE_VER")"
fi

# v1.19.1-<commit> as one adjacent match, not v1.19.10 and not v1.19.1-rc.1.
# The rc tag is on 9d19e7e9, so a version prefix plus a separate commit grep
# would accept "v1.19.1-rc.1-9d19e7e9-…". The measured line is
# v1.19.1-9d19e7e9-<unix>. The version is written here, next to the commit,
# because PIN_OP_BATCHER_VERSION alone does not drive this match.
if ! echo "$BATCHER_VER" | grep -qE "v1\\.19\\.1-${PIN_OP_BATCHER_COMMIT}([^0-9A-Za-z]|\$)"; then
  fail_mismatch "op-batcher" \
    "${PIN_OP_BATCHER_VERSION} (${PIN_OP_BATCHER_COMMIT})" \
    "$(oneline "$BATCHER_VER")"
fi

# v1.18.0-<commit> as one adjacent match. The rc.2 tag is on cc9e7187, so a
# version prefix plus a separate commit grep would accept
# "v1.18.0-rc.2-cc9e7187-…". The same match rejects v1.18.00, v1.18.1 and
# v1.1.80. The measured line is v1.18.0-cc9e7187-<unix>.
if ! echo "$PROPOSER_VER" | grep -qE "v1\\.18\\.0-${PIN_OP_PROPOSER_COMMIT}([^0-9A-Za-z]|\$)"; then
  fail_mismatch "op-proposer" \
    "${PIN_OP_PROPOSER_VERSION} (${PIN_OP_PROPOSER_COMMIT})" \
    "$(oneline "$PROPOSER_VER")"
fi

# Match both whole lines to reject rc suffixes, longer versions and partial SHAs.
if ! echo "$RETH_VER" | grep -Fqx "op-reth Version: ${PIN_RETH_VERSION}" \
  || ! echo "$RETH_VER" | grep -Fqx "Commit SHA: ${PIN_RETH_COMMIT}"; then
  fail_mismatch "op-reth" \
    "op-reth Version: ${PIN_RETH_VERSION} / Commit SHA: ${PIN_RETH_COMMIT}" \
    "$(oneline "$RETH_VER")"
fi

echo "ok op-node ${PIN_OP_NODE_VERSION} (${PIN_OP_NODE_COMMIT})"
echo "ok op-batcher ${PIN_OP_BATCHER_VERSION} (${PIN_OP_BATCHER_COMMIT})"
echo "ok op-proposer ${PIN_OP_PROPOSER_VERSION} (${PIN_OP_PROPOSER_COMMIT})"
echo "ok op-reth tag op-reth/v${PIN_RETH_VERSION} reports op-reth Version: ${PIN_RETH_VERSION} commit ${PIN_RETH_COMMIT}"
echo "ok FORTEL2_EL=${FORTEL2_EL}"
