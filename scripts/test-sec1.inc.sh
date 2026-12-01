# Sourced from test-helpers after the stock proposer fixtures are built.
sec1_proposer_checks() (
  source "$OPU3A_FIX/proposer-fns.sh"
  PROPOSER_GAME_TYPE=5
  L1_RPC_URL=http://127.0.0.1:1
  L2_NODE_RPC_URL=http://127.0.0.1:2
  PROPOSER_PRIVATE_KEY=fixture
  PROPOSER_INTERVAL=8h PROPOSER_POLL=120s PROPOSER_RESUBMISSION=72s
  PROPOSER_RECEIPT_QUERY=36s PROPOSER_REBROADCAST=36s PROPOSER_RPC_PORT=18560
  build_stock_proposer_cmd factory
  printf '%s\n' "${proposer_cmd[@]}" | grep -qx -- "--superroot-rpcs=$L2_NODE_RPC_URL" || return 1
  printf '%s\n' "${proposer_cmd[@]}" | grep -qx -- '--game-type=5' || return 1
  if printf '%s\n' "${proposer_cmd[@]}" | grep -q -- '--rollup-rpc'; then return 1; fi
  if PROPOSER_ROLLUP_RPC="$L2_NODE_RPC_URL" refuse_type9_rollup_rpc; then return 1; fi
  if USE_CUSTOM_PROPOSER=1 refuse_custom_proposer_type9; then return 1; fi
  cast() { [[ "$4" == 5 ]] || return 1; printf '%s\n' "$fixture_impl"; }
  fixture_impl=0x0000000000000000000000000000000000000000
  if assert_game_impl_for_type9 factory "$L1_RPC_URL"; then return 1; fi
  fixture_impl=0x1111111111111111111111111111111111111111
  assert_game_impl_for_type9 factory "$L1_RPC_URL"
)
assert_true "SEC-1 stock proposer type 5 arguments and guards" sec1_proposer_checks

python3 - "$OPU3A_RES" "$SCRIPT_DIR/alert-watch.sh" <<'PYSEC' || fail=1
import pathlib, re, sys
resolver = pathlib.Path(sys.argv[1]).read_text().split("<<'PY'\n", 1)[1].split("\nPY\n", 1)[0]
ns = {"__name__": "offline"}
exec(resolver, ns)
creator, other = ["0x%040x" % i for i in (1, 2)]
for respected in (1, 5, 8, 9):
    for kind in (1, 5, 8, 9):
        seen = []
        def cast(rpc, addr, sig, *args):
            seen.append(sig)
            if sig.startswith("gameAtIndex"):
                return [kind, 1, other]
            if sig.startswith("gameCreator"):
                return [creator]
            if sig.startswith("wasRespected"):
                return ["true"]
            if sig.startswith("withdrawals"):
                return ["0", "0"]
            return ["1" if sig.startswith(("maxClockDuration", "claimDataLen")) else "0"]
        ns["cast_call"] = cast
        game = ns["fetch_one_game"]("rpc", "factory", "weth", creator, 0, respected)
        assert seen.count("gameCreator()(address)") == 1
        assert len(seen) == ns["per_game_l1_read_count"](respected, kind)
        def decide():
            return ns["decide_game"](game, 100, 2, 2, respected, 0, creator)
        if kind == 5:
            assert seen == ["gameAtIndex(uint256)(uint32,uint64,address)", "gameCreator()(address)"]
            assert decide()["reason"] == "resolved_at_creation_no_credit" and not decide()["actions"]
        if respected == 5 and kind in (8, 9):
            assert decide()["selected"]
            game["was_respected_when_created"] = False
            assert decide()["reason"] == "not_respected_type"
        game.update(creator=other, blacklisted=True)
        assert decide()["reason"] == "foreign_game_creator" and not decide()["actions"]
        del game["creator"]
        assert decide()["reason"] == "unreadable_game_creator" and not decide()["actions"]
print("PASS SEC-1 resolver decisions and actual read counts for 16 type pairs")

source = pathlib.Path(sys.argv[2]).read_text()
start = source.index("def foreign_game_probe(")
end = source.index('\nif os.environ.get("L2_CHAIN_ID")', start)
ns = {"re": re}
exec(source[start:end], ns)
factory, registry, proposer, game = ["0x%040x" % i for i in range(1, 5)]
seen = []
def word(n):
    return "%064x" % n
def call(data, target):
    seen.append((data, target))
    if data == "0x4d1975b4":
        return "0x" + word(1)
    if data.startswith("0xbb8aa1fc"):
        return "0x" + word(9) + word(10) + word(4)
    if data == "0x37b1b229":
        return "0x" + word(signer)
    assert data.startswith("0x34a346ea") and target == registry
    return flag
def scan():
    return ns["foreign_game_probe"](factory, registry, proposer, cache, call)
cache, signer, flag = {}, 3, "0x"+word(0)
assert scan() == []
seen.clear()
assert scan() == [] and seen == [("0x4d1975b4", factory)]
cache, signer = {}, 5
assert "blacklist-game-sepolia.sh" in scan()[0]
flag = "0x"
assert "cannot verify" in scan()[0]
flag = "0x"+word(1)
assert scan() == [] and cache["pending"] == {}
print("PASS SEC-1 incremental creator alert and blacklist read handling")
PYSEC
