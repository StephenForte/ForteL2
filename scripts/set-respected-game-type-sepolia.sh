#!/usr/bin/env bash
# Switch the registry to the permissioned super-root game after a creator audit.
set -euo pipefail

sec1_init() {
  local fork="${FORTEL2_FORK_L1_RPC_URL:-}" deployments guardian signer
  [[ "${FORTEL2_ENV:-}" == .env.sepolia ]] || { echo "FORTEL2_ENV=.env.sepolia required" >&2; return 1; }
  source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
  require_sepolia_env
  require_bin cast
  if [[ -n "$fork" ]]; then
    [[ "$fork" =~ ^http://(127[.]0[.]0[.]1|localhost):[0-9]+/?$ ]] || { echo "Expected a loopback fork port" >&2; return 1; }
    assert_loopback_url "$fork" FORTEL2_FORK_L1_RPC_URL
    restore_caller_l1_rpc_url "$fork"
  fi
  local chain
  chain="$(cast chain-id --rpc-url "$L1_RPC_URL")"
  if [[ -n "$fork" ]]; then
    [[ "$chain" == 900852 ]] || { echo "Wrong fork chain ID" >&2; return 1; }
  else
    [[ "$chain" == 11155111 ]] || { echo "Wrong Sepolia chain ID" >&2; return 1; }
  fi
  require_bin jq
  deployments="$(deployments_json_path)"
  factory="$(jq -er .DisputeGameFactoryProxy "$deployments")"
  registry="$(jq -er .AnchorStateRegistryProxy "$deployments")"
  local config
  config="$(jq -er .SuperchainConfigProxy "$deployments")"
  local address
  for address in "$registry" "$factory" "$config" "$ADMIN_ADDRESS" "$PROPOSER_ADDRESS"; do
    sec1_address "$address" || { echo "Invalid configured address" >&2; return 1; }
  done
  if [[ -z "${audit_block:-}" ]]; then
    audit_block="$(cast block-number --rpc-url "$L1_RPC_URL")"
    sec1_uint "$audit_block" || { echo "Invalid audit block" >&2; return 1; }
  fi
  guardian="$(sec1_call "$config" 'guardian()(address)')"
  sec1_equal "$guardian" "$ADMIN_ADDRESS" || { echo "Guardian differs from ADMIN_ADDRESS" >&2; return 1; }
  if [[ "$execute" == 1 ]]; then
    refuse_foundry_defaults_unless_local_l2 "$ADMIN_PRIVATE_KEY" ADMIN_PRIVATE_KEY
    signer="$(cast wallet address --private-key "$ADMIN_PRIVATE_KEY")"
    sec1_equal "$signer" "$ADMIN_ADDRESS" || { echo "ADMIN signer mismatch" >&2; return 1; }
  fi
}

sec1_call() {
  cast call "$@" --block "${audit_block:-latest}" --rpc-url "$L1_RPC_URL"
}
sec1_send() {
  local receipt
  receipt="$(cast send "$@" --rpc-url "$L1_RPC_URL" --private-key "$ADMIN_PRIVATE_KEY" --json)" || return 1
  jq -er 'select(.status == "0x1" or .status == 1) | .blockNumber' <<<"$receipt"
}
sec1_address() { [[ "$1" =~ ^0x[[:xdigit:]]{40}$ && ! "$1" =~ ^0x0{40}$ ]]; }
sec1_lower() { printf '%s' "$1" | tr '[:upper:]' '[:lower:]'; }
sec1_equal() { [[ "$(sec1_lower "$1")" == "$(sec1_lower "$2")" ]]; }

sec1_uint() { [[ "$1" =~ ^(0|[1-9][0-9]{0,17})$ ]]; }

sec1_count() {
  local raw
  raw="$(sec1_call "$factory" 'gameCount()(uint256)')" || return 1
  local value="${raw%% *}"
  sec1_uint "$value" || { echo "Invalid game count at block $audit_block" >&2; return 1; }
  printf '%s\n' "$value"
}

# Factory indexes are append-only. Locate the first block containing this index
# when a late registration must be reported, including on a read-only retry.
sec1_registration_block() {
  local index="$1" low="${2:-0}" high="$audit_block" audit_block count
  while (( low < high )); do
    audit_block=$((low + (high - low) / 2))
    count="$(sec1_count)" || return 1
    if (( count > index )); then high="$audit_block"; else low=$((audit_block + 1)); fi
  done
  printf '%s\n' "$low"
}

# Audit [from, upper) as of audit_block. Status 2 means a confirmed foreign game.
sec1_scan() {
  local from="$1" upper="$2" scope="${3:-type9}" i meta game kind creator found=0
  (( from <= upper )) || { echo "Invalid audit range" >&2; return 1; }
  for ((i=from; i<upper; i++)); do
    meta="$(sec1_call "$factory" 'gameAtIndex(uint256)(uint32,uint64,address)' "$i")" || return 1
    kind="$(awk 'NR==1{print $1}' <<<"$meta")"
    game="$(awk 'NR==3{print $1}' <<<"$meta")"
    [[ "$kind" =~ ^[0-9]+$ ]] && sec1_address "$game" || { echo "Invalid game at index $i" >&2; return 1; }
    [[ "$scope" == all || "$kind" == 9 ]] || continue
    creator="$(sec1_call "$game" 'gameCreator()(address)')" || return 1
    sec1_address "$creator" || { echo "Unreadable creator at index $i ($game)" >&2; return 1; }
    sec1_equal "$creator" "$PROPOSER_ADDRESS" && continue
    local flag
    flag="$(audit_block="${blacklist_block:-$audit_block}" sec1_call "$registry" 'isGameBlacklisted(address)(bool)' "$game")" || flag=unreadable
    if [[ "$flag" == true ]]; then
      echo "Neutralised game at index $i: $game"
    else
      echo "Foreign game at index $i: $game (audit block $audit_block, blacklist=$flag). Review scripts/blacklist-game-sepolia.sh $game" >&2
      if [[ "$scope" == all && -n "${pinned_block:-}" ]]; then
        local created_block
        created_block="$(sec1_registration_block "$i" "$pinned_block")" || return 1
        echo "Registration block=$created_block index=$i address=$game" >&2
      fi
      if [[ "$flag" != false ]]; then return 1; fi
      found=1
    fi
  done
  if (( found )); then return 2; fi
}

sec1_reconcile() {
  local from="$1" audit_block="$2" upper rc=0
  echo "Reconcile from gameCount=$from through block=$audit_block (inclusive)"
  upper="$(sec1_count)" && sec1_scan "$from" "$upper" all || rc=$?
  if (( rc == 1 )); then
    echo "switch sent, reconciliation unverified: --reconcile-only $from $audit_block" >&2
  elif (( rc == 2 )); then
    echo "Switch remains in effect. Re-audit range: --reconcile-only $from $audit_block" >&2
  fi
  return "$rc"
}

sec1_switch() {
  local execute=0 audit_block="" pinned_block="" blacklist_block="" pinned_count current impl args receipt_block
  case "$#:${1:-}" in
    0:) ;;
    1:--execute) execute=1 ;;
    3:--reconcile-only)
      sec1_uint "$2" && sec1_uint "$3" || { echo "Expected decimal gameCount and block" >&2; return 2; }
      audit_block="$3"
      sec1_init
      blacklist_block="$(cast block-number --rpc-url "$L1_RPC_URL")" || blacklist_block=""
      if ! sec1_uint "$blacklist_block" || (( blacklist_block < audit_block )); then
        echo "switch sent, reconciliation unverified: --reconcile-only $2 $3" >&2
        return 1
      fi
      echo "Blacklist remediation checked at block=$blacklist_block"
      sec1_reconcile "$2" "$3"
      return ;;
    *) echo "Usage: $0 [--execute | --reconcile-only <from-gameCount> <to-block>] (target fixed at 5)" >&2; return 2 ;;
  esac
  sec1_init
  current="$(sec1_call "$registry" 'respectedGameType()(uint32)')"
  case "$current" in 5) echo "nothing to do"; return ;; 9) ;; *) echo "Expected respected type 9, got $current" >&2; return 1 ;; esac
  impl="$(sec1_call "$factory" 'gameImpls(uint32)(address)' 5)"
  sec1_address "$impl" || { echo "Invalid type-5 implementation" >&2; return 1; }
  args="$(sec1_call "$factory" 'gameArgs(uint32)(bytes)' 5)"
  sec1_equal "$args" "${registry}${PROPOSER_ADDRESS#0x}" || { echo "Type-5 registry or proposer mismatch" >&2; return 1; }
  pinned_block="$audit_block"
  pinned_count="$(sec1_count)"
  echo "Pinned audit block=$audit_block gameCount=$pinned_count"
  sec1_scan 0 "$pinned_count"
  if [[ "$execute" == 0 ]]; then echo "Dry-run passed for respected game type 5"; return; fi
  receipt_block="$(sec1_send "$registry" 'setRespectedGameType(uint32)' 5)" || {
    echo "Switch receipt unavailable or unsuccessful; check transaction before retrying. Audit from gameCount=$pinned_count." >&2
    return 1
  }
  if [[ "$receipt_block" =~ ^0x[[:xdigit:]]{1,15}$ ]]; then receipt_block=$((receipt_block)); fi
  sec1_uint "$receipt_block" || { echo "switch sent, reconciliation unverified: from gameCount=$pinned_count through receipt block" >&2; return 1; }
  audit_block="$receipt_block"
  sec1_reconcile "$pinned_count" "$receipt_block"
  [[ "$(sec1_call "$registry" 'respectedGameType()(uint32)')" == 5 ]] || { echo "Switch postcondition failed at block $receipt_block" >&2; return 1; }
  echo "Respected game type is 5; reconciliation passed through block $receipt_block"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then sec1_switch "$@"; fi
