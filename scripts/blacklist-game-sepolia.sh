#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/set-respected-game-type-sepolia.sh"
audit_block=latest
execute=0
game=
for arg in "$@"; do
  if [[ "$arg" == --execute && "$execute" == 0 ]]; then execute=1
  elif [[ -z "$game" ]] && sec1_address "$arg"; then game="$arg"
  else echo "Usage: $0 <game address> [--execute]" >&2; exit 2; fi
done
sec1_address "$game" || { echo "Expected a game address" >&2; exit 2; }
sec1_init
registered="$(sec1_call "$registry" 'isGameRegistered(address)(bool)' "$game")"
[[ "$registered" == true ]] || { echo "Game is unknown to the factory" >&2; exit 1; }
creator="$(sec1_call "$game" 'gameCreator()(address)')"
sec1_address "$creator" || { echo "Unreadable game creator" >&2; exit 1; }
if sec1_equal "$creator" "$PROPOSER_ADDRESS"; then echo "Refusing proposer-created game" >&2; exit 1; fi
if [[ "$execute" == 0 ]]; then echo "Dry-run passed for game $game"; exit 0; fi
sec1_send "$registry" 'blacklistDisputeGame(address)' "$game"
[[ "$(sec1_call "$registry" 'isGameBlacklisted(address)(bool)' "$game")" == true ]] || { echo "Blacklist postcondition failed" >&2; exit 1; }
echo "Blacklisted $game"
