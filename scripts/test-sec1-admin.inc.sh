# Offline entry-point tests for the two guardian commands.
sec1_admin_tests() (
  local base
  base="$(mktemp -d "$TMPDIR/guardian.XXXXXX")"
  base="$(cd "$base" && pwd)"
  mkdir -p "$base/scripts"
  cp "$SCRIPT_DIR"/{lib,set-respected-game-type-sepolia,blacklist-game-sepolia}.sh "$base/scripts/"
  export FORTEL2_ROOT="$base" FORTEL2_ENV=.env.sepolia
  export SEC1_TEST="$base"
  local game=0x0000000000000000000000000000000000000006
  cat > "$base/.env.sepolia" <<ENV
FORTEL2_ROOT=$base
DATA_DIR=$base/data
BIN_DIR=$base/bin
DEPLOY_DIR=$base/deployments/sepolia/.deployer
SEPOLIA_DEPLOYMENTS_JSON=$base/contracts.json
L1_CHAIN_ID=11155111
L2_CHAIN_ID=852
L1_RPC_URL=http://127.0.0.1:1
L2_RPC_URL=http://127.0.0.1:2
L2_NODE_RPC_URL=http://127.0.0.1:3
ADMIN_ADDRESS=0x0000000000000000000000000000000000000001
PROPOSER_ADDRESS=0x0000000000000000000000000000000000000002
ADMIN_PRIVATE_KEY=offline-fixture
ENV
  cat > "$base/contracts.json" <<'JSON'
{"DisputeGameFactoryProxy":"0x0000000000000000000000000000000000000003","AnchorStateRegistryProxy":"0x0000000000000000000000000000000000000004","SuperchainConfigProxy":"0x0000000000000000000000000000000000000005"}
JSON
  cat > "$base/cast-fixture" <<'MOCK'
cast() {
  local scenario="${CASE:-ok}" block= arg last="" addr
  for arg in "$@"; do
    if [[ "$last" == --block ]]; then block="$arg"; fi
    last="$arg"
  done
  case "$1" in
    chain-id) echo 11155111 ;;
    block-number) echo "${HEAD_BLOCK:-100}" ;;
    wallet) echo "$ADMIN_ADDRESS" ;;
    send) echo "$3" >> "$SEC1_TEST/sends"; echo '{"status":"0x1","blockNumber":"0x65"}' ;;
    call)
      case "$3" in
        guardian*) [[ "$scenario" == bad_guardian ]] && echo "$PROPOSER_ADDRESS" || echo "$ADMIN_ADDRESS" ;;
        respectedGameType*) case "$scenario:$block" in wrong:*) echo 8;; done:*|*:101) echo 5;; *) echo 9;; esac ;;
        gameImpls*) [[ "$scenario" == no_impl ]] && printf '0x%040x\n' 0 || printf '0x%040x\n' 7 ;;
        gameArgs*) [[ "$scenario" == bad_args ]] && echo 0x || printf '%s%s\n' "$registry" "${PROPOSER_ADDRESS#0x}" ;;
        gameCount*) case "$block:$scenario" in 101:read_error) return 1;; 101:late|101:remediated) echo 2;; *) echo 1;; esac ;;
        gameAtIndex*) printf '9\n100\n0x%040x\n' "$((6 + $4))" ;;
        gameCreator*) case "$scenario:$2" in foreign:*|neutral:*|flag_error:*|late:*7|remediated:*7) printf '0x%040x\n' 8;; *) echo "$PROPOSER_ADDRESS";; esac ;;
        isGameBlacklisted*) case "$scenario:$block" in neutral:*|remediated:102) echo true;; flag_error:*) return 1;; *) echo false;; esac ;;
        isGameRegistered*) [[ "$scenario" == unknown ]] && echo false || echo true ;;
        *) return 1 ;;
      esac ;;
    *) return 1 ;;
  esac
}
MOCK
  export BASH_ENV="$base/cast-fixture"
  local switch="$base/scripts/set-respected-game-type-sepolia.sh" blacklist="$base/scripts/blacklist-game-sepolia.sh"
  local out rc scenario
  "$switch" >/dev/null || return 1
  for scenario in bad_guardian wrong no_impl bad_args foreign flag_error; do
    if CASE="$scenario" "$switch" >/dev/null 2>&1; then echo "accepted $scenario"; return 1; fi
  done
  if "$switch" 9 >/dev/null 2>&1 || FORTEL2_ENV=other "$switch" >/dev/null 2>&1; then return 1; fi
  if FORTEL2_FORK_L1_RPC_URL=https://example.invalid "$switch" >/dev/null 2>&1; then return 1; fi
  out="$(CASE=neutral "$switch")" && [[ "$out" == *Neutralised* ]] || return 1
  out="$(CASE=done "$switch" --execute)" && [[ "$out" == *"nothing to do"* ]] || return 1
  if "$blacklist" "$game" >/dev/null 2>&1 || CASE=unknown "$blacklist" "$game" >/dev/null 2>&1; then return 1; fi
  [[ ! -e "$base/sends" ]] || return 1
  for scenario in late read_error; do
    rc=0
    out="$(CASE="$scenario" "$switch" --execute 2>&1)" || rc=$?
    [[ "$rc" -ne 0 ]] || return 1
    case "$scenario" in
      late) [[ "$out" == *"index 1:"*"block 101"*"blacklist-game-sepolia.sh"* ]] || return 1 ;;
      read_error) [[ "$out" == *"switch sent, reconciliation unverified: --reconcile-only 1 101"* ]] || return 1 ;;
    esac
  done
  if HEAD_BLOCK=102 CASE=late "$switch" --reconcile-only 1 101 >/dev/null 2>&1; then return 1; fi
  out="$(HEAD_BLOCK=102 CASE=remediated "$switch" --reconcile-only 1 101)" || return 1
  [[ "$out" == *"Neutralised game at index 1"* ]] || return 1
  [[ "$(wc -l < "$base/sends" | tr -d ' ')" == 2 ]]
)
assert_true "SEC-1 guardian guards, pinned audit, late registration and receipt read failure" sec1_admin_tests
