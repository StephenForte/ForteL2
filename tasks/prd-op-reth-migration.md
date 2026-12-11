# PRD: ForteL2 op-geth → op-reth migration (and thin friend node)

**Status:** Tasks 1–7 and Task 9 executed. Chain 852 sequences on op-reth since 2026-09-02 (promoted D-0122). **Task 7 CLOSED (D-0129, 2026-09-12):** Render replica `fortel2-replica-reth` is op-reth archive and serves public read + SettlementOS private read. **Task 8 engineering landed** (R-0018, #53/#55/#56, #58 / R-0020); **clean-room deploy still unrun** (no docker host in the loop) — do not read Task 8 as verified. **Task 9 executed 2026-09-14 (fortel2-replica R-0019, #56/#57):** geth EL files deleted from that repo; operator deleted the geth pserv `fortel2-replica` (`srv-d9fsgi3rjlhs73ceh6tg`, 50 GB disk `dsk-d9g1mmsm0tmc73degtrg`) and staging gateway `fortel2-replica-reth-rpc` (`srv-dagr42tbedkc73c5mp80`) that had been suspended since 2026-09-12. Re-verified after: public read `reth/v2.3.0-9384bc5`; SettlementOS `/api/networks` 200. **That check was wrong about liveness** — the recorded `tip 982723` was a *stalled* head and the Render replica was down 12.7 h (§ Task 9, *Post-delete verification was wrong*). **There is no geth rollback resource** — files return from git; the Render disk does not; recovery is a new disk and a full resync. **Task 9's friend-sync gate was skipped, not met:** Instructions required at least one friend clean sync; none has happened; two candidates expected the week of 2026-09-21; the operator chose to proceed. **R-0017 disk follow-up CLOSED:** reth disk resized 10 → 50 GB the same day (Render offers fixed sizes; 25 is not one). Learning oracles (`derivation-check.sh`, `sequencer-stub-demo.sh`) still start isolated `op-geth` — keep-on-geth vs follow-up is an operator decision, not a silent live-path leftover.

**Date:** 2026-08-29  
**Owner:** ForteL2 operator  
**Spike evidence:** `tasks/spike-op-reth.md` (Mini `--blocks 5` PASS 2026-08-29)  
**Parent roadmap:** `tasks/prd-l2-learning-chain.md` (parallel EL track; not a phase number)  
**Repositories:** `StephenForte/ForteL2`, `StephenForte/fortel2-replica`. A third `fortel2-node` was proposed and **rejected** (2026-09-14, fortel2-replica R-0018) — both repos are already public, so a third hides nothing and only adds a third copy of `genesis.json` / `rollup.json` to drift.

This is an **execution-client migration**, not a new chain launch and **not** a Phase 7 wipe. It must not require an L1 contract redeploy, a new L2 genesis, a chain-ID change, or `karst_time`. The original holds (do not cut over the sequencer, swap the Render replica image, or publish a friend node) applied until the matching task was explicitly asked for. Cutover (Task 5), Render swap (Task 7), friend-path hardening (Task 8), and Task 9 deletes have since been executed.

## 0. Spike evidence (P:0 — done)

`scripts/spike-op-reth.sh` is a throwaway sidecar. It does not replace `04-start-sequencer*.sh`. Mini darwin/arm64, 2026-08-29:

| Fact | Value |
|---|---|
| Pair that worked | Live `op-node` v1.19.2 + source-built `op-reth/v2.3.3` reporting `Reth Version: 2.3.0-dev` commit `9384bc53d8c0c77e59cac83fdaaf3b372c6d2216` (upstream reth pin inside that tag) |
| Engine | `--l2.enginekind=reth` attached; FCU to genesis accepted |
| L1 | QuickNode + `--l1.rpckind=quicknode`. PublicNode + `standard` is a **known FAIL** for a from-genesis derive (`got 0 receipts but expected N`; pruned history). Tip-follow from a snapshot with `standard` is an explicit opt-in (D-0124, #210) |
| Genesis | replica = sidecar = `0xe242b1a3312b509e7df1496847f0bd0b115cb66676b1e973a355296c99e2386d` |
| Block 5 | replica = sidecar = sequencer-tip = `0xd9fd2a33ebadd2a734924d8f76bac945709ba4a1df352a7d4fd50383dee209e9` |
| Isolation | Sidecar ports `:19845/:19846/:19851/:19847/:30329`. Live `$DATA_DIR/l2/op-geth` and `:9545/:9546/:9547/:9551` untouched |
| RPC | `net_version`, `web3_clientVersion`, debug (some method), `txpool_status`, `eth_getProof` PASS |
| `debug_setHead` | **Answered.** Do not use on a keeper datadir. Derivation mid-chain needs another path |
| 901 trap | Mini `$DEPLOY_DIR/genesis.json` was chain **901**. Spike ignored it and fetched 852 genesis from fortel2-replica |

P:0 proved genesis + the first five L2 blocks hash-match on a sidecar. It did **not** prove sync-to-tip, safe/finalized sampled parity, fault-proof/historical proofs, sequencer cutover, Render, or a friend image.

## 1. Executive decision

Migrate maintained code and deployment paths to **op-reth before publishing a new friend-operated node**. The live sequencer must **not** be the first op-reth workload cut over.

Safe order:

1. **Done (P:0).** Sidecar verifier on Mini; first-N hash-match. Evidence: `tasks/spike-op-reth.md`.
2. Add opt-in op-reth support and migration checks to `ForteL2` (Task 2). Keep `op-geth` the default until Task 5.
3. Parallel Sepolia op-reth verifier: derive chain 852 from L1 to the **safe head**; sampled hash/state-root parity vs live op-geth + replica (Task 3). P:0 is a door, not this task.
4. Prove challenger / SafeDB / withdrawal-proof / proposer output-root needs against the candidate archive profile (Task 4).
5. Cut the Mac sequencer from op-geth to op-reth during a controlled write pause. Retain the op-geth datadir as the rollback asset (Task 5). **Operator-owned. Do not start unless asked.**
6. Observe (Task 6), then migrate the Render replica on a **new** service/disk (Task 7).
7. Harden the proven minimal verifier **in `fortel2-replica`** for friends (Task 8) — not a new repo (R-0018). Remove op-geth compatibility after the rollback window (Task 9).

The op-geth and op-reth databases are **not** interchangeable. op-reth uses a new datadir and reconstructs canonical L2 from the committed 852 genesis and Sepolia data.

**Karst is a separate decision.** Superchain Karst is active; ForteL2 `deployments/sepolia/rollup.json` has forks through `jovian_time: 0` and **no `karst_time`**. op-geth sequenced until 2026-09-02 for that reason; **op-reth** does now. This PRD does **not** set `karst_time`. EL swap first; Karst only if a later, explicit task asks.

## 2. Background

ForteL2 after Task 9 (2026-09-14):

- **Since 2026-12-10 07:06 PT (D-0181) the repository sequencer EL pin and running binary is `op-reth/v2.12.0` (`op-reth Version: 2.12.0`, commit `1f6ece6047a088756618670394508505591cfcc6`; tag object `4f5cb465`), built in `~/src/fortel2/optimism-op-reth-v2.12.0`. `~/src/fortel2/optimism-op-reth-v2.11.0` is the Mac rollback binary; the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.12.0` (2026-12-10) is the backstop. op-node stays v1.22.0 / `f3c48c1d`. The Render replica runs the same op-reth v2.12.0 / op-node v1.22.0 since fortel2-replica R-0038 (2026-12-10 08:31 PT). The rest of this bullet is the previous state.** **Since 2026-12-04 08:47 PT (D-0180) the repository sequencer EL pin and running binary was `op-reth/v2.11.0` (`op-reth Version: 2.11.0`, commit `f3c48c1da1119dcacdd824798737b26e3998a1e2`), built in `~/src/fortel2/optimism-op-reth-v2.11.0`. `~/src/fortel2/optimism-op-reth-v2.10.0` is the Mac rollback binary; the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.11.0` (2026-12-04) is the backstop. The Render replica runs the same op-reth v2.11.0 / op-node v1.22.0 since fortel2-replica R-0037 (2026-12-04). The rest of this bullet is the previous state.** **Since 2026-11-30 15:36 PT (D-0175) the repository sequencer EL pin and running binary was `op-reth/v2.10.0` (`op-reth Version: 2.10.0`, commit `65e803329acd2bfd6fca0b3ff2012f7c55aa1bdf`), built in `~/src/fortel2/optimism-op-reth-v2.10.0`. `~/src/fortel2/optimism-op-reth-v2.9.0` is the Mac rollback binary; its datadir clone `$DATA_DIR/l2/op-reth.pre-v2.10.0` was deleted 2026-12-03 (disk space). The Render replica runs the same op-reth v2.10.0 / op-node v1.21.0 since fortel2-replica R-0036 (2026-11-30). The rest of this bullet is the previous state.** `op-reth/v2.9.0` (`op-reth Version: 2.9.0`, commit `72fcf9479ea7ee1105b823d23da8bf58ba58136d`) was the repository sequencer EL pin (D-0173; previously D-0168 `op-reth/v2.8.2` / `969931cd`, D-0165 `op-reth/v2.8.1` / `72207294` and D-0155 `op-reth/v2.8.0` / `d6620202`). Built in `~/src/fortel2/optimism-op-reth-v2.9.0`; the sequencer passes `--rpc.gascap=60000000`. The running sequencer is this pin since 2026-11-17 08:45 PT. `~/src/fortel2/optimism-op-reth-v2.8.2` is the Mac rollback binary (no datadir clone since D-0174); `~/src/fortel2/optimism-op-reth-v2.8.1` stays on disk (its datadir clone `op-reth.pre-v2.8.2` was deleted 2026-11-19, D-0174); `~/src/fortel2/optimism-op-reth-v2.8.0` stays on disk (its datadir clone was deleted 2026-11-13, D-0171); `~/src/fortel2/optimism-op-reth-v2.6.1` stays on disk (its datadir clone was deleted 2026-11-06, D-0164); `~/src/fortel2/optimism-op-reth-v2.6.0` (datadir clone `$DATA_DIR/l2/op-reth.pre-v2.6.1`) stays on disk; `~/src/fortel2/optimism-op-reth-v2.5.0` (`2.5.0` `9f76a9d2`) stays on disk. `~/src/fortel2/optimism-op-reth` was the v2.3.3 binary (`Reth Version: 2.3.0-dev` `9384bc53`). **2026-12-03 (operator, disk space):** deleted from `~/src/fortel2`: `optimism-op-reth` (v2.3.3), `optimism-op-reth-v2.5.0`, `-v2.6.0`, `-v2.6.1`, `-v2.8.1`, `-v2.8.2`, `optimism-v1.19.8`, `optimism-v1.19.9`, `optimism-v1.19.11`, `op-deployer-v0.8.1`, and the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.6.1`. The only rollback trees left are `optimism-op-reth-v2.9.0`, `optimism-op-reth-v2.8.0` and `optimism-op-proposer-v1.17.0`; any mention of the deleted trees as on disk or as a rollback is history. The Render replica EL is `op-reth/v2.8.1` (`72207294`, behind the sequencer since D-0168; one minor behind since D-0173) on the Wolfi base since fortel2-replica R-0032 (2026-11-06, D-0166), with op-node v1.20.1 (`f73158e5`, same record); before that op-reth v2.8.0 (R-0030), op-node v1.20.0 (R-0031) and v1.19.11 (R-0029), and v2.6.1 (R-0028) and v2.6.0 from 2026-10-07 (D-0152 / R-0023).
- **Since 2026-12-04 08:47 PT (D-0180) the rollup-client pin is `op-node` v1.22.0 commit `f3c48c1d` (tree `~/src/fortel2/optimism-op-reth-v2.11.0`, go1.26.11). op-node and op-reth share a commit again. `scripts/check-el-pins.sh` on the live symlinks exits 0. The op-node statements below are the previous state.** **Since 2026-12-03 08:27 PT (D-0178) op-proposer is `v1.18.0` at commit `cc9e7187` (clone `~/src/fortel2/optimism-op-proposer-v1.18.0`, go1.26.11); the op-proposer statements below are the previous state.** **Since 2026-11-30 15:36 PT (D-0175) the rollup-client pin is `op-node` v1.21.0 commit `2ad37990` (tree `~/src/fortel2/optimism-op-node-v1.21.0`, go1.26.11), with op-proposer `v1.17.1` at commit `5080a8cd` (clone `~/src/fortel2/optimism-op-proposer-v1.17.1`, go1.26.11). op-node and op-reth no longer share a commit. `scripts/check-el-pins.sh` on the live symlinks exits 0. The rest of this bullet is the previous state.** The previous rollup-client pin was `op-node` v1.20.2 commit `72fcf947` (tree `~/src/fortel2/optimism-op-reth-v2.9.0`, go1.26.11; D-0173; previously v1.20.1 / `f73158e5`, D-0165, now the rollback binary in `~/src/fortel2/optimism-op-batcher-v1.18.1`), with op-proposer `v1.17.0` at commit `0130abb2` (clone `~/src/fortel2/optimism-op-proposer-v1.17.0`). Previously op-node v1.19.11 / op-proposer untagged at `43c071cb` (D-0154), now the rollback tree `~/src/fortel2/optimism-v1.19.11`. The running sequencer is this pin since 2026-11-17 08:45 PT, and `scripts/check-el-pins.sh` on the live symlinks exits 0. `--l2.enginekind=reth`. `scripts/check-el-pins.sh` enforces the repository set and rejects v1.19.9 / `da6d3252` and v1.19.8 / `9f76a9d2`. The `~/src/fortel2/optimism` tree at `da197e45` still backs cannon, op-challenger, and kona-host; it is not the sequencer build.
- **No geth rollback resource.** fortel2-replica deleted the geth image/entrypoint and the operator deleted the Render geth pserv + 50 GB disk. Files return from git; that disk does not. A leftover Mac `$DATA_DIR/l2/op-geth` directory, if still on disk, is leftover files — not a supported recovery.
- Working `cannon-kona` challenger path (Phase 7 demonstration complete; no wipe from this PRD). `op-challenger` is intentionally STOPPED since 2026-09-13 (D-0132).
- Friend runbook `replica/FRIENDS.md` points at `fortel2-replica` compose (`op-reth --full`) and routes Render friends to that repo's `RUNNING.md` § *On Render* (fortel2-replica #58). Do not publish a **new** friend node on op-geth.

OP Labs treats op-reth as the primary supported EL. op-geth EOS was 2026-05-31 for Karst-era public networks. ForteL2 is a custom chain, so EOS is **upgrade debt**, not an immediate halt. New friend distributions must not be built on op-geth.

The P:0 floor and the live sequencer pin are not the same pair:

- **P:0 floor (historical, 2026-08-29):** `op-node` v1.19.2 (`da197e45`) + `op-reth/v2.3.3` → `Reth 2.3.0-dev` `9384bc53`. That is what the sidecar hash-match proved. Do not `git checkout` `~/src/fortel2/optimism`; that tree still backs cannon, op-challenger, and kona-host.
- **Current pin (op-reth D-0181, live 2026-12-10 07:06 PT; op-node D-0180, live 2026-12-04 08:47 PT; op-proposer D-0178, live 2026-12-03 08:27 PT): op-node `v1.22.0` / `f3c48c1d`, op-reth `2.12.0` / `1f6ece6047a088756618670394508505591cfcc6`, op-proposer `v1.18.0` / `cc9e7187`, op-batcher `v1.19.1` / `9d19e7e9` (D-0182, live 2026-12-10 17:46 PT; previously `v1.18.1` / `f73158e5`, D-0163). Four commits; `scripts/check-el-pins.sh` enforces this set; op-reth `2.11.0` / `f3c48c1d` (D-0180), the D-0175 pair (op-node `v1.21.0` / `2ad37990`, op-reth `2.10.0` / `65e80332`), op-proposer `v1.17.1` / `5080a8cd` and the D-0173 set below now fail it.**
- **Previous repository sequencer pin (D-0173 op-reth + op-node, D-0163 op-batcher, D-0158 op-proposer; previously D-0168 / D-0165 / D-0155 / D-0154 / D-0150 / D-0147 / D-0149):** op-node `v1.20.2`, commit `72fcf947`, built with go1.26.11 in `~/src/fortel2/optimism-op-reth-v2.9.0` (v1.20.1 at `f73158e5` and v1.20.0 at `d6620202` now fail the check); op-proposer `v1.17.0`, commit `0130abb2`, built with go1.26.10 in `~/src/fortel2/optimism-op-proposer-v1.17.0` (v1.19.11 and untagged at `43c071cb` now fail the check). op-batcher `v1.18.1`, commit `f73158e5`, built with go1.26.10 in `~/src/fortel2/optimism-op-batcher-v1.18.1` (D-0163; v1.18.0 at `d6620202` and v1.17.4 at `43c071cb` now fail the check). op-reth tag `op-reth/v2.9.0` reports `op-reth Version: 2.9.0` commit `72fcf9479ea7ee1105b823d23da8bf58ba58136d`, built in the same `~/src/fortel2/optimism-op-reth-v2.9.0` clone (D-0173; previously `op-reth/v2.8.2` / `969931cd`, D-0168, and `op-reth/v2.8.1` / `72207294`, D-0165, which now fail the check, and `op-reth/v2.8.0` / `d6620202`, D-0155). op-node and op-reth now share one commit; op-batcher and op-proposer are on their own commits. This is the pin `scripts/check-el-pins.sh` enforces. It goes red on the D-0150 set (v1.19.9 / v1.17.2 / untagged at `da6d3252`, `2.6.0` / `da6d3252…`), on v1.19.8 / `9f76a9d2`, on v1.19.2 / `da197e45`, and on the previous reth pins `2.5.0` / `9f76a9d216f2d9aa99c5f45d7aad674acde93c14` and `2.3.0-dev` / `9384bc53`, and on op-reth `2.6.1` / `e16bffa1`. The running binaries are this set since 2026-11-17 08:45 PT (op-reth and op-node; op-batcher since 2026-11-06, op-proposer since 2026-10-29), and the check exits 0 on the live symlinks. Do not build the sequencer from the v1.19.2 tree; that binary cannot hash a post-Glamsterdam L1 header. Do not `git checkout` `~/src/fortel2/optimism-op-reth`, `~/src/fortel2/optimism-op-reth-v2.5.0`, `~/src/fortel2/optimism-op-reth-v2.6.0`, `~/src/fortel2/optimism-op-reth-v2.6.1`, `~/src/fortel2/optimism-op-reth-v2.8.0`, `~/src/fortel2/optimism-op-reth-v2.8.1`, or `~/src/fortel2/optimism-op-reth-v2.8.2` (Mac rollback). (All but `optimism-op-reth-v2.8.0` were deleted 2026-12-03.)

## 3. Goals

- Remove op-geth from every **actively maintained** ForteL2 runtime after the rollback window.
- Preserve chain **852**, current L1 contracts, genesis, rollup config, balances, contract state, and history.
- Keep a tested rollback path until the op-reth sequencer completes observation.
- Preserve batcher, proposer, deposit, withdrawal, public-read, authenticated-write, and challenger behavior.
- Give friends a small, auditable verifier repo: `op-node` + `op-reth --full` and the required artifacts only.
- Role-appropriate storage:
  - Mac sequencer / fault-proof: archive plus historical proofs the challenger/withdrawal path needs.
  - Ordinary friend verifier: `--full`, not archive.

## 4. Non-goals

- No Sepolia L1 contract redeploy. No `FORCE_SEPOLIA_REDEPLOY`. No Phase 7 Operator-sequence wipe.
- No new L2 genesis or chain ID. No `karst_time`.
- No change to sequencer ownership, sequencing decentralization, or P2P policy.
- No migration from `op-node` to `kona-node`.
- No batcher/proposer rewrite except RPC-surface compatibility.
- No public challenger in the first friend-node release.
- No deletion of op-geth datadirs during the rollback window.
- No in-place convert of an op-geth database.
- No Docker / OrbStack / Kurtosis on the Mini (Phase 0). Containers stay OK on Render and friend machines.
- No `lib.sh` `start_bg` / `stop_bg` edits without human review (CODEOWNERS).
- No `FORTEL2_ENV=.env.sepolia` on verifier/spike paths (do not load role keys).
- P:0 does **not** authorize Task 5.

## 5. Architecture after completion

| Role | Consensus | Execution | Storage |
|---|---|---|---|
| Mac sequencer | `op-node` | `op-reth` | Archive + historical proofs |
| Render replica / RPC | `op-node` | `op-reth` | Archive only if public RPC requires it; else `--full` |
| Friend verifier | `op-node` | `op-reth` | `--full` |
| Challenger | Existing `op-challenger` / Kona | Reads the candidate pair | SafeDB + historical proofs preserved |

## 6. Highest-impact findings

### P0 — Maintained runtime still depends on op-geth

**Evidence (at PRD write):** `scripts/04-start-sequencer.sh` and `04-start-sequencer-sepolia.sh` start `op-geth`; pins in `.env.example`; `fortel2-replica` still ships op-geth.

**Closed on the live/Render path (Task 9, 2026-09-14):** the sequencer has been op-reth since 2026-09-02; fortel2-replica no longer ships a geth image; the Render geth disk is deleted. Local 901 still defaults `FORTEL2_EL=geth`. Learning oracles still start isolated op-geth (operator decision, not a live-path leftover).

**Consequence:** Publishing another op-geth friend image creates upgrade debt. Do not recruit onto a new op-geth distribution after this PRD is accepted.

### P0 — L1 receipt fetch is a derivation hard stop

**Evidence:** Mini first run (`tasks/spike-op-reth.md`): PublicNode + `--l1.rpckind=standard` looped `got 0 receipts but expected 105`. Head stayed 0. Same binary PASSed after QuickNode + `quicknode`. Phase 1 `.env` Anvil `L1_RPC_URL` clobbers an exported QuickNode URL unless the script snapshots the caller value before sourcing `lib.sh`.

**Consequence:** Every Sepolia verifier/sequencer path in this migration must use a receipts-capable L1 (live default: QuickNode) and `--l1.rpckind=quicknode` (override `SEPOLIA_L1_RPC_KIND` / `SPIKE_L1_RPC_KIND`). PublicNode is refused for derivation. Caller `L1_RPC_URL` must survive `.env` load. **Amended by D-0124:** the `got 0 receipts` loop was pruned history on a from-genesis derive; near the tip PublicNode serves `eth_getBlockReceipts` (measured) and never `debug_getRawReceipts`. The verifier profile accepts PublicNode for **tip-follow from a restored snapshot only**, via `FORTEL2_ALLOW_PUBLICNODE_L1=1` + explicit `SEPOLIA_L1_RPC_KIND=standard|basic` (#210); default refusal and the sequencer refusal are unchanged.

### P0 — Sequencer/challenger storage ≠ friend verifier

**Evidence:** Mac EL is archive; challenger uses operator node, SafeDB, debug/archive, Kona. Friends only need canonical derivation.

**Consequence:** One generic op-reth command is unsafe. `--full` everywhere can break proofs; archive for friends is waste.

### P1 — Sequencer-first cutover is the highest-value experiment

**Evidence:** The Mac sequencer is the only producer and feeds batcher, proposer, write path, viewer, SettlementOS.

**Consequence:** Task 5 stays last among P0 tasks and operator-owned.

### P1 — Tooling assumes geth names and `debug_setHead`

**Evidence:** Scripts use `require_bin op-geth`, `$DATA_DIR/l2/op-geth`, `--l2.enginekind=geth`, geth log names. Spike: `debug_setHead` **answered** on op-reth.

**Consequence:** Replacing only the binary leaves health/status/reset inconsistent. **Never** rewind a keeper (live or candidate-to-keep) with `debug_setHead`. Mid-chain derivation uses a fresh datadir or a documented non-destructive path.

### P1 — 901 genesis is sitting next to 852 artifacts

**Evidence:** Spike ignored `$DEPLOY_DIR/genesis.json` (chainId 901) and fetched replica genesis.

**Consequence:** Task 2/3 must require chainId **852** genesis (`deployments/sepolia/` or the packed replica file). Refuse 901.

### P1 — `fortel2-replica` is not a thin friend distribution

**Evidence:** Gateways, SettlementOS routing, Access, provider schedule, Render IDs, disk recovery.

**Consequence:** Harden the friend path in `fortel2-replica` only after the op-reth verifier config is proven (Task 8). The `fortel2-node` extraction this originally called for was rejected (R-0018).

## 7. Migration invariants

1. L1 chain ID `11155111`; L2 chain ID `852`.
2. Existing `genesis.json`, `rollup.json`, L1 addresses, and `rail-interface.json` addresses unchanged. No `karst_time`.
3. The rollback window **ended at Task 9 (2026-09-14)**. There is no geth rollback resource: fortel2-replica files return from git; the Render geth disk was deleted and cannot be reattached. Recovery is a new disk and a full resync. Do not read a leftover Mac `$DATA_DIR/l2/op-geth` as a rollback asset.
4. op-reth datadir is a different explicit path (`$DATA_DIR/l2/op-reth` or `$DATA_DIR/l2/spike-op-reth` for throwaway). Never `$DATA_DIR/l2/op-geth`.
5. No operator key, JWT, provider token, or Cloudflare credential committed or printed.
6. op-node and EL remain a 1:1 pair over a shared JWT Engine API.
7. Operator RPC and op-node admin RPC stay loopback. Public reads stay the two named diskless gateways (D-0047).
8. No cutover while the sequencer has unsafe blocks not yet at the safe head.
9. Rollback never deletes or rewrites either EL datadir.
10. Sepolia L1 for derivation is receipts-capable; `--l1.rpckind` defaults to `quicknode`.
11. Genesis used to init op-reth is chain **852**.
12. This work is **not** a Phase 7 redeploy gate. Do not edit the four wipe-precondition documents to add an EL-swap step.

## 8. Implementation tasks

### Task 1 — P0: Pin a coordinated supported OP release

**Objective:** Record the `op-node` / `op-reth` pair used for all later tasks.

**Why:** Mixing tags can break Engine API or hardfork alignment.

**Already true:** Mini P:0 ran live `op-node` v1.19.2 against `op-reth/v2.3.3` (`Reth 2.3.0-dev` `9384bc53`) for first-N blocks. That pair is the **proven floor**. Task 1 may keep it or replace it with a later coordinated pair after reading current release notes — a bump still needs a Mini re-run of the sidecar hash-match before Task 3.

**Scope:** Build/setup docs, `.env.example`, `.env.sepolia.example`, version assertions, replica image pins (no live image swap).

**Instructions:**

1. Review current Optimism coordinated releases. Default to the proven floor unless a newer pair is explicitly supported together.
2. Record exact tags and, where images are used later, immutable digests.
3. Native arm64 binaries; op-reth in `~/src/fortel2/optimism-op-reth-v2.12.0` (D-0181), op-node in `~/src/fortel2/optimism-op-reth-v2.11.0` (D-0180). Do not `git checkout` the shallow `op-node/v1.19.2` tree (`~/src/fortel2/optimism`). That tree is the prestate tree (cannon, op-challenger, kona-host). Sequencer binaries are `~/src/fortel2/optimism-v1.19.11` (D-0154); `check-el-pins.sh` rejects v1.19.9, v1.19.8 and v1.19.2.
4. Confirm the pin supports the current rollup (through Jovian; **no** Karst required).
5. Scriptable version check that fails on `op-geth` when the selector is `reth`, and fails on mismatched pins.

**Out of scope:** Starting or stopping the live chain; setting `karst_time`.

**Success:** Exact versions documented; arm64 `--version` matches; assertion fails on a wrong input (must be able to go red).

**Dependencies:** None. P:0 already supplies the floor.

### Task 2 — P0: Role-specific op-reth configuration in ForteL2

**Objective:** Main repo can start op-reth as a shadow verifier (and later the sequencer) **without** changing the op-geth default.

**Why:** Exercise config before the live sequencer depends on it.

**Learn from P:0 (do not promote the spike script to production):**

- Datadir `$DATA_DIR/l2/op-reth` (production) vs `$DATA_DIR/l2/spike-op-reth` (throwaway). Guard: refuse `$DATA_DIR/l2/op-geth`.
- Flags that worked: `--http.addr=127.0.0.1`, `--authrpc.jwtsecret`, `--http.api=eth,net,web3,debug,txpool`, `--chain` + `op-reth init --chain`.
- op-node: `--l2.enginekind=reth`, `--l1.rpckind` from `SEPOLIA_L1_RPC_KIND` / `SPIKE_L1_RPC_KIND` (default `quicknode` when L1 is QuickNode), `--l1.trustrpc=true`, `--l1.beacon.ignore=true` (same class as live Sepolia).
- Snapshot caller `L1_RPC_URL` before `source lib.sh`.
- Storage: default archive prune gave `eth_getProof` on the sidecar (not a Task 4 proof).

**Scope:** Init/start/stop/status/reset helpers, env examples, process/log/datadir **and pid** names, helper tests. Prefer extending `scripts/lib.sh` helpers. **`start_bg` / `stop_bg` edits need human review.**

**Phase 7 lesson:** after the wipe, launchd **sleep/wake** failed because start/stop/status still assumed the old process set and port occupancy. An EL rename that updates `04-start-sequencer-sepolia.sh` but not `stop-all-sepolia.sh`, `status.sh`, `alert-watch.sh`, `demo-checklist.sh`, and `dev-sleep.sh` will fail the same way. Decide the pid name in this task (`op-reth` vs a neutral `l2-el`) and treat §10 stray-surface list as the closed update set.

**Instructions:**

1. Explicit EL selector; `op-geth` remains default until Task 5.
2. New datadir; never open the geth path.
3. Init from **852** genesis only; refuse 901.
4. Replace geth-specific flags; include `--rollup.disable-tx-pool-gossip` where appropriate for a verifier.
5. Set `--l2.enginekind=reth` when paired with op-reth. Do not drop the flag unless a test proves the selected op-node default is reth.
6. Two storage profiles: `sequencer_faultproof` (archive + historical proofs) and `verifier` (`--full`).
7. Neutral process names or dual-client handling during migration.
8. Tests: stale geth-only path or `enginekind=geth` under the reth selector fails; pointing reth datadir at geth refuses.

**Out of scope:** Live cutover; removing the geth rollback path; Docker on Mini.

**Success:** Fresh op-reth EL from current 852 artifacts; op-node attaches with `reth`; geth datadir never opened; storage mode explicit.

**Verification:** Helper tests (can go red). Disposable start (local 901 **or** isolated 852 sidecar — do not require a 901 op-reth path if 852 sidecar is the chosen proof). Deliberate geth-path refuse.

**Dependencies:** Task 1 (or explicit “use P:0 floor”).

### Task 3 — P0: Parallel Sepolia verifier to safe head

**Objective:** Derive existing chain 852 into a fresh op-reth database without touching the live sequencer.

**Why:** Lowest-risk proof that clients, 852 genesis, rollup, and hardforks agree with the live chain **beyond block 5**.

**P:0 is not this task.** First-N match is necessary and already done. This task requires catching the **current safe head** and sampled parity.

**Instructions:**

1. `op-reth` + `op-node` verifier-only; committed 852 genesis + `deployments/sepolia/rollup.json`.
2. Separate datadir, ports, JWT, names, logs. Reserved sequencer ports (`9545 9546 9547 9551`) stay untouched.
3. Derive from Sepolia. Default L1 is the live QuickNode URL with `--l1.rpckind=quicknode` (`SEPOLIA_L1_RPC_KIND`). Refuse PublicNode (receipts return 0 on a from-genesis derive; the D-0124 tip-follow opt-in does not apply to this instruction). If a different receipts-capable provider is used, set `SEPOLIA_L1_RPC_KIND` / `SPIKE_L1_RPC_KIND` to **that** provider (`alchemy`, `infura`, `standard`, …). Do not force `quicknode` on a non-QuickNode URL — a mismatched kind breaks derivation (D-0105 Finding 3).
4. Wait until the verifier’s safe head matches live safe (or a documented lag bound).
5. Compare ≥20 sampled safe blocks (recent + older checkpoints): number, hash, parent hash, state root, receipts root, tx count.
6. Compare contract storage, balances, receipts, deposits, withdrawal-related state.
7. Restart and resume without re-init or diverge.
8. Record versions, configs, sample heights, results in a dated evidence file under `tasks/` (not a rewrite of this PRD).

**Out of scope:** Sequencing on op-reth; public RPC routing; `karst_time`.

**Success:** Safe-head catch-up; every sample matches; restart OK; live geth + Render replica untouched.

**Verification:** A parity script exits 0 only on full match and exits nonzero when a fixture field is deliberately altered.

**Dependencies:** Tasks 1–2.

### Task 4 — P0: Fault-proof and historical workflows

**Objective:** Prove challenger, proposer, and withdrawal-proof needs against the candidate sequencer storage profile.

**Why:** Block-hash parity does not prove archive/debug/historical endpoints.

**P:0 gap:** `eth_getProof` PASSed on default archive prune. Historical-proof store, SafeDB, challenger judge, and withdrawal prove were **not** run.

**Instructions:**

1. Enable the historical-proof store from **first** start of the candidate datadir; do not assume retroactive fill.
2. New explicit SafeDB path; `optimism_safeHeadAtL1Block` for newly recorded L1 heads.
3. Non-signing / isolated challenger validation against candidate endpoints.
4. Known-valid claim judged, not attacked.
5. Withdrawal prove/finalize appropriate to the current shortened Sepolia learning clocks.
6. Proposer output root identical to live at the same L2 block.
7. Document RPC namespace differences; do not silently widen the public surface.
8. **`debug_setHead` is not a rewind tool** on this datadir.

**Out of scope:** Posting a deliberately false claim as migration prep (that stays a Phase 7 operator action).

**Success:** Matching output roots; SafeDB queries work for post-enable heads; valid game judged correctly; withdrawal path succeeds or a named blocker is resolved before Task 5.

**Verification:** Redacted commands/outputs; negative check when SafeDB or historical endpoint is missing (must be able to fail).

**Dependencies:** Task 3.

### Task 5 — P0: Cut over the Mac Sepolia sequencer

**Objective:** op-reth becomes the live chain 852 sequencer with a non-destructive rollback.

**Operator-owned. Do not execute this task unless explicitly asked.**

**Why:** Removes the producer from op-geth only after verifier + fault-proof parity.

**Instructions:**

1. Announce a maintenance window. No genesis-wipe notice (chain config unchanged). This is **not** a Phase 7 reset announcement.
2. Disable the authenticated external write path (Access / write filter). That does **not** stop block production.
3. Pause sequencing through op-node admin (`admin_stopSequencer` on loopback `--rpc.enable-admin`). The live start path is `--sequencer.enabled=true --sequencer.stopped=false` (`scripts/04-start-sequencer-sepolia.sh`). Until admin-stopped, op-node keeps producing empty unsafe blocks every `L2_BLOCK_TIME` (2s), so the batcher can never make `safe` catch `unsafe`.
4. Wait until the latest sequenced block is safe/L1-derived. Force or wait for the batcher to publish remaining channels. Verify `unsafe == safe` at the intended cutover height **after** sequencing is paused.
5. Record cutover number/hash, safe/finalized, output root, versions, batcher/proposer L1 tx state.
6. Stop in documented order. Preserve the complete op-geth datadir and logs.
7. Candidate op-reth already at the recorded safe point (from Task 3/4).
8. Start op-reth (`sequencer_faultproof`), then op-node sequencer + `--l2.enginekind=reth`.
9. Start write filter, batcher, proposer, challenger in the existing dependency order.
10. Re-enable writes only after block production, batch submission, proposals, and challenger health.
11. Immediate rollback (§9) if it cannot produce, changes the expected state root, breaks batch/propose, or cannot support fault-proof checks.

**Out of scope:** Deleting op-geth; changing L1 contracts or public URLs; `karst_time`.

**Success:** First op-reth block extends the recorded parent; no accepted tx lost; batcher posts; proposer root expected; challenger healthy; deposit / L2 transfer / authenticated write / withdrawal pass.

**Verification:** Existing status, smoke-transfer, bridge, viewer, batcher, proposer, challenger checks plus parity at the cutover boundary. Each check must be able to fail.

**Dependencies:** Tasks 1–4.

### Task 6 — P1: Observe and keep rollback ready

**Objective:** Stability through restarts, nightly sleep/wake, L1 derivation, and one proposer/challenger lifecycle.

**Instructions:** ≥72 hours, ≥2 **launchd** sleep/wake cycles (`com.steve.fortel2-sleep` / `com.steve.fortel2-wake` via `run_dev_{sleep,wake}.sh` → `dev-sleep.sh`). After Phase 7 the jobs failed because start/stop still assumed the pre-wipe process set — treat a missed 03:00 wake or a `status.sh` / `alert-watch.sh` “op-geth stopped” false-negative as a Task 6 fail, not a footnote. Also: health snapshot (`com.steve.fortel2-health`), alerts (`com.steve.fortel2-alerts`), resolve-games (`com.steve.fortel2-resolve-games`), one controlled `stop-all-sepolia` / `start-all-sepolia` restart, keep geth binary/selector/datadir, dated promote / extend / rollback decision.

**Success:** No unexplained divergence or missed wake; `alert-watch` expected-stack names match the running EL pid; resources fit the Mac; dated decision before Task 7.

**Dependencies:** Task 5.

### Task 7 — P1: Render replica on a new service/disk

**Objective:** Replace the operated replica EL without destroying the geth rollback disk.

**Instructions:** New private service + new disk + distinct hostname; sync from Sepolia; sampled parity vs op-reth sequencer; load-test the existing read allowlist; measure memory/disk before plan size; repoint diskless public replica gateway and SOS private read only after health/parity; keep old service recoverable. Do not convert the replica Private Service to Web or publish the Access write hostname.

**Out of scope:** Changing sequencer-tip or authenticated write unless a concrete incompatibility appears.

**Success:** Independent derive; hashes match; public read restrictions unchanged; routing rollback without disk mutation.

**Dependencies:** Task 6.

### Task 8 — P1: Harden the friend node path in `fortel2-replica`

> **Scope corrected (2026-09-14, fortel2-replica R-0018).** The separate-repo extraction was rejected: both repos are already public, so a third hides nothing and only adds a third copy of `genesis.json` / `rollup.json` to drift. `docker compose up -d` in `fortel2-replica` already *is* the thin friend node, and `tasks/prd-l2-learning-chain.md:499` settled in August that friends use "stock `fortel2-replica` compose either way" — this section predates that and was never reconciled with it. Task 8 is hardening that path. Landed so far: loopback-only host publishes, matched L1 provider pair, published artifact hashes, healthy-vs-stalled guidance (fortel2-replica #53), and this runbook. The objective, instructions and success criteria below are rewritten against the single-repo shape.

**Objective:** A friend can stand up a verifier for chain 852 from the published artifacts alone, without operator secrets, without exposing an unauthenticated RPC, and without being able to mistake a stalled node for a healthy one. (The original objective — "deploy without *seeing* operator RPC infrastructure" — does not survive contact with the facts: both repos are public, so nothing is hidden from anyone. What matters is that the friend path cannot be run *wrongly*, not what they can read.)

**Instructions:** Harden `fortel2-replica`'s default compose path — do **not** create a new repository.

- **Done (fortel2-replica #53, #55, R-0018):** loopback-only host publishes with the opt-in documented rather than knob-ified; `L1_RPC_KIND` matched to the shipped `L1_RPC_URL`; 852 genesis/rollup digests published in README §Chain identity and made **fail-closed** via `config/SHA256SUMS`; healthy-vs-stalled guidance so `Up` is not mistaken for working; auto-generated JWT, never an operator JWT. `replica/FRIENDS.md` updated to op-reth (ForteL2 #227).
- **Done (fortel2-replica #56):** compose `${L1_RPC_KIND:-quicknode}` aligned with `.env.example` `standard` and tested so a friend who writes their own `.env` without that key no longer gets the mismatch back.
- **Done (fortel2-replica #58 / R-0020):** friend Render path in `RUNNING.md` § *On Render* (the friend's **own** Private Service, not a Blueprint and not the operator replica) plus `./scripts/check-friend-parity.sh` against an untrusted reference. Numbers (plan, disk) live only in that repo — do not copy them here. `replica/FRIENDS.md` routes to that section.
- **Still unrun:** the clean-room deploy itself — no host in the loop has docker. Two friend candidates expected the week of 2026-09-21; none has synced.

**Out of scope:** Challenger, public RPC commitment, sequencer, batcher, proposer, rewards, staking.

**Success:** A clean clone plus an L1 endpoint and disk yields exactly one op-node and one op-reth, holding no operator secret, whose `safe_l2` hash matches the operator at the same number. Verification of the published artifacts fails closed. The operator-only Render/SOS material stays clearly marked as such — it is not hidden, since the repo is public, but it must not read as friend instructions.

**Verification:** Clean-room deploy. Missing L1, bad genesis hash, or absent disk fails closed (not a fake healthy). The bad-genesis half is covered by `config/SHA256SUMS` (fortel2-replica #55); the clean-room deploy itself has **not** been run — no host in the loop has docker.

**Dependencies:** Tasks 1–7.

### Task 9 — P2: Remove op-geth after the rollback window

**Status: executed 2026-09-14 (fortel2-replica R-0019, #56/#57, then operator dashboard deletes). The friend-sync gate was skipped, not satisfied.**

**Objective:** op-reth is the only supported EL in actively maintained replica/Render paths.

**What ran (repo + Render, 2026-09-14):**

- fortel2-replica #56 deleted `Dockerfile`, `entrypoint.sh`, `healthcheck.sh`, and the geth service/disk blocks from `render.yaml`, and replaced the R-0013 interlock with four broader guards (`test_no_op_geth_image_pin_in_active_paths`, `test_no_service_points_at_retired_root_dockerfile`, `test_retired_geth_files_are_absent`, `test_render_yaml_service_set`).
- The operator then deleted both suspended Render services by hand: geth pserv `fortel2-replica` (`srv-d9fsgi3rjlhs73ceh6tg`) with its 50 GB disk (`dsk-d9g1mmsm0tmc73degtrg`), and staging gateway `fortel2-replica-reth-rpc` (`srv-dagr42tbedkc73c5mp80`).
- Re-verified after: public read `https://fortel2-replica-rpc.onrender.com` answers `web3_clientVersion = reth/v2.3.0-9384bc5`; SettlementOS `/api/networks` 200. The tip reading taken at the same time (982723) **was not a liveness check** — see below.
- The reth disk was resized 10 → 50 GB the same day. **The R-0017 disk follow-up (grow to ≈25 GB before 2026-10-20) is CLOSED** — Render offers fixed sizes and 25 is not one.

**Post-delete verification was wrong, and the replica was down 12.7 h (2026-09-14).** The closeout recorded `tip 982723` as evidence the reth path was healthy. It was a bare `eth_blockNumber` with no staleness test, and 982723 was the block the Render replica had **stopped** at. Found while reviewing this PR at 20:52 PDT: the replica had not derived since 08:12:14 PDT while the sequencer ran normally (`safe_l2` 190 s old). Block 982723 hashed identically on both sides — stalled, not forked.

**Cause: a corrupt header on PublicNode, not anything Task 9 did.** op-node requested Sepolia L1 header `11703708`; PublicNode returned `11703707`'s header. op-node correctly refuses a header whose ID does not match the request, and retried every ~10 s for 12.7 h. Reproduced directly: 11703706 ok, 11703707 ok, **11703708 → returns 11703707**, 11703709 ok — on both `ethereum-sepolia-rpc.publicnode.com` and `ethereum-sepolia.publicnode.com`. The same host serves 162 receipts at that height, so it is their by-number header index, not missing data. The service ran continuously throughout (same instance; last deploy 2026-09-10), so the 08:12 proximity to the Task 9 deletes is coincidence, not cause. Restarts do not help: a fresh process walked 11703588 → 11703707 cleanly and wedged again at 11703708.

**Recovery (2026-09-14 21:38 PDT).** Moved L1 off PublicNode via `L1_RPC_FORCE=metered`. The first attempt failed closed: the stored `L1_RPC_URL` was a free Chainstack endpoint that 403s the L1 genesis check (*"Archive, Debug and Trace requests are not available on your current plan"*), so op-node exited and Render rolled back to the public-mode image. With `L1_RPC_URL` on QuickNode it crossed 11703708 at once and caught up ~25,000 L2 blocks in ~41 min; block 1008000 hash-matched the sequencer at 22:22 PDT. **Resolved (D-0136): `L1_RPC_FORCE` stays `metered`.** It was briefly returned to `public` on 2026-09-15 and the replica immediately fell behind at 0.35 L1 blocks/min against Sepolia's ~5/min — tip frozen 3 h+, gap widening, no errors. Restored to `metered` the same morning (~$0.19/day). Do not treat `public` as the steady state for this service.

**Two things this leaves.** `L1_RPC_FORCE=public` trades liveness for QuickNode credits, and that trade cost 12.7 h of replica downtime on a path whose rollback had been deleted the same morning — the steady-state endpoint choice deserves a decision record. And nothing alerted: `scripts/alert-watch.sh` covers the Mac stack, so a Render replica frozen for 12.7 h while answering RPC normally is invisible to it.

**Deviation — do not read “executed” as “gate met”.** Task 9 Instructions required ending the window only after Mac + Render observation **and at least one friend clean sync**. No friend has synced. Two candidates are expected the week of 2026-09-21. The operator chose to proceed.

**Rollback is gone, and it is asymmetric.** Deleted files are recoverable from git (fortel2-replica `3ffd56f`). The Render service and its 50 GB disk are not: if a later friend sync exposes a reth-path problem, recovery means a new disk and a full resync from genesis or a snapshot, not reattaching what was there. `scripts/rollback-to-geth-sepolia.sh` is a leftover Mac procedure; it is **not** a supported live path and cannot restore the deleted Render disk.

**Learning oracles — not settled here.** `scripts/derivation-check.sh` still `require_bin op-geth` and starts `$DATA_DIR/l2/derivation-op-geth` / `derivation-anchor-op-geth`. `scripts/sequencer-stub-demo.sh` still `require_bin op-geth` and starts `$DATA_DIR/l2/sequencer-stub-op-geth`. They are isolated learning artifacts, not the live sequencer. Keep-on-geth exception vs a follow-up to retarget them is an operator decision.

**Dependencies:** Tasks 5–8 and expiry of the declared window. The friend-sync half of that dependency was waived by the operator.

## 9. Cutover rollback triggers

**Historical (Task 5 / early Task 6 window). Not executable after Task 9 (2026-09-14).** The Render geth pserv and its 50 GB disk were deleted. Files return from git; that disk does not. Do not run this procedure expecting a geth rollback resource to exist.

Rollback the Mac sequencer to preserved op-geth if any of these occur in Task 5 or early Task 6:

- op-reth cannot extend the recorded safe parent.
- A block or output root differs for the same canonical inputs.
- Batcher cannot publish or repeatedly rejects EL data.
- Proposer root inconsistent with the verifier.
- Challenger attacks a supposedly valid op-reth-derived proposal.
- Deposit/withdrawal proof fails for missing historical data/RPC.
- Authenticated writes accepted but txs disappear across restart/cutover.
- Memory, disk, or restart exceeds the declared envelope.

Procedure (do **not** run stock `04-start-sequencer-sepolia.sh` as the first rollback step — it sets `--sequencer.enabled=true --sequencer.stopped=false`):

1. Stop authenticated writes.
2. Stop the op-reth pair. Leave the op-reth datadir untouched for diagnosis.
3. Start the preserved op-geth + op-node in **verifier-only** mode (`--sequencer.enabled=false`, or start then `admin_stopSequencer`). The preserved geth database ends at the **original cutover height**. If Task 6 already published op-reth blocks to L1, enabling sequencing immediately builds an alternate unsafe branch instead of deriving those blocks.
4. Wait until the rollback pair’s **safe** number and hash match the current canonical safe head (L1-derived, including post-cutover op-reth blocks that were batched).
5. Only then enable sequencing (`admin_startSequencer`).
6. Verify hash continuity, then re-enable writes.

Do not delete or mutate either datadir during rollback.

## 10. Final QA checklist

This section is the **closed list** for “did we forget a file.” The Phase 7 failure class was launchd sleep/wake still assuming the old process set. An EL swap that updates only `04-start-sequencer-sepolia.sh` will fail the same way. Search active files for `op-geth`, `enginekind=geth`, and the pid name `op-geth` before calling Task 5 or Task 9 done.

Walked at Task 9 closeout (2026-09-14). Tick = verified in repo or by a prior closed decision. Items that remain open are named, not silently checked.

### Chain continuity

- [x] L1 11155111, L2 852. (unchanged; no `karst_time`)
- [x] Genesis, rollup, L1 contracts unchanged. No `karst_time`.
- [x] Sampled safe/finalized hashes and state roots match across candidate verifier, sequencer, and Render replica (Tasks 3, 6, 7). **Friend node: not yet** — no friend has clean-synced; that was Task 9's skipped gate.
- [x] First post-cutover block extends the recorded parent. (D-0120: 473031→473032)
- [x] No unsafe/unbatched tx discarded at cutover. (D-0120)
- [x] Cutover used `admin_stopSequencer` before `unsafe == safe`. (D-0120)
- [x] Rollback after op-reth-on-L1 **did not run.** After Task 9 it cannot: there is no geth rollback resource.

### Core services

- [x] Sequencer produces before and after restart. (Task 6)
- [x] Batcher posts new channel data to Sepolia.
- [x] Proposer posts the expected output root / game type.
- [x] Challenger judges valid games without attacking them. (Task 4 / D-0082–D-0083; challenger STOPPED since 2026-09-13, D-0132 — not a Task 9 reopen)
- [x] SafeDB queries succeed. (Task 4)
- [x] Historical proof / withdrawal requirements satisfied. (Task 4 / D-0121)

### End-to-end

- [x] Ordinary L2 transfer (`scripts/smoke-transfer.sh`). (D-0121)
- [x] L1→L2 deposit (`deposit-eth-sepolia.sh`).
- [x] L2→L1 initiate/prove/finalize. (D-0121)
- [x] Authenticated SettlementOS submit + receipt poll. (D-0121)
- [x] Pipeline viewer (`serve-viewer.sh`) and block viewer (`blocks/`) correct. (D-0121 CORS on reth)
- [x] Public read gateways still reject writes. (re-verified 2026-09-14 after Task 9 deletes. Write-rejection only — the tip reading taken alongside it was a stalled head; see § Task 9.)
- [x] Guestbook dApp still reads via loopback `JsonRpcProvider`.

### Security

- [x] No role key, provider token, Cloudflare secret, or JWT committed or logged.
- [x] EL and op-node admin RPC loopback/private.
- [x] Friend nodes receive no operator key.
- [x] New Render and friend services use independent JWTs (and preferably independent L1 credentials). Friend Render path is the friend's own Private Service (fortel2-replica #58).
- [x] Write filter still proxies loopback EL (`rpc-method-filter.py` → `:9545`); cloudflared still dials `:9555`, never the raw EL.

### Operations — launchd / sleep / wake (P7 miss)

These jobs do not name `op-geth` in the plists; they call scripts that do. A pid-name change that misses one of them is a silent overnight fail.

- [x] `FORTEL2_ENV=.env.sepolia ./scripts/dev-sleep.sh sleep` stops the new EL (and the rest of the Sepolia set). (Task 6)
- [x] `dev-sleep.sh wake` starts it again (funds preflight + orphan cleanup still work). (Task 6)
- [x] `launchd/com.steve.fortel2-sleep.plist` → `run_dev_sleep.sh` still matches repo (`check-launchd.sh`).
- [x] `launchd/com.steve.fortel2-wake.plist` → `run_dev_wake.sh` — **two scheduled 03:00 wakes** after Task 5. (D-0120 / D-0122)
- [x] `launchd/com.steve.fortel2-health.plist` → `refresh_health.sh` writes `data/pipeline-health.json`.
- [x] `launchd/com.steve.fortel2-alerts.plist` → `alert-watch.sh` expected-stack list includes the **new** EL pid (`op-reth` when `FORTEL2_EL=reth`; selector-driven, not a leftover `op-geth` expect).
- [x] `launchd/com.steve.fortel2-resolve-games.plist` still recovers bonds through the sleep window.
- [x] `scripts/check-launchd.sh` is green after the pid/script change.
- [x] No leftover crontab double-start (`launchd/README.md`).

### Stray surfaces — Mac start/stop/status (must match pid + enginekind)

- [x] `scripts/03-init-l2.sh` — 852 genesis only; op-reth init path; refuse 901 / `$DATA_DIR/l2/op-geth` when selector is reth.
- [x] `scripts/04-start-sequencer.sh` (local 901) — selector, datadir, `--l2.enginekind`. Local 901 still defaults geth (no 901 reth path).
- [x] `scripts/04-start-sequencer-sepolia.sh` — `require_bin`, `$DATA_DIR/l2/op-reth`, `--l2.enginekind=reth`, `--l1.rpckind` from `SEPOLIA_L1_RPC_KIND` (not hardcoded).
- [x] `scripts/start-all.sh` / `start-all-sepolia.sh` — still start EL + node + filter + batcher + proposer (+ optional challenger/proxy).
- [x] `scripts/stop-all.sh` / `stop-all-sepolia.sh` — `stop_bg` name matches `start_bg` name.
- [x] `scripts/status.sh` — `procs=(…)` includes the new EL (selector-driven).
- [x] `scripts/reset.sh` / `reset-sepolia.sh` — wipe the **reth** datadir when that is the live EL; do not treat a leftover geth dir as a rollback asset (there is no rollback resource after Task 9).
- [x] `scripts/07-start-rpc-filter-sepolia.sh` — `wait_for_rpc` label/upstream still the live EL HTTP port.
- [x] Log path: `data/logs/op-reth.log`. README “known-good log lines” names op-reth as live EL; op-geth log row is leftover-not-running, not a rollback keep.

### Stray surfaces — monitors, checklists, helpers

- [x] `scripts/alert-watch.sh` expected list is selector-driven (`op-reth` when `FORTEL2_EL=reth`).
- [x] `scripts/demo-checklist.sh` process arrays (local + Sepolia).
- [x] `scripts/demo-live.sh` talk-track / health if it names the EL.
- [ ] `scripts/test-helpers.sh` — `STK_CORE`, start/stop symbol lists, any `STOP=… op-geth` greps. Dual-client tests remain (local 901 still defaults geth). **Not done in this closeout:** making a geth-only live Sepolia path go red. Out of scope for the docs task; report, do not weaken the suite.
- [x] `.env.example` pin comment still records `op-geth v1.101702.2` as the local-901 / learning-oracle pin (not a live Sepolia EL claim). Unchanged in this closeout (scripts/env out of scope).
- [x] `AGENTS.md` / `README.md` process tables, architecture diagram, sequencer-restart paragraph — updated in the Task 9 closeout so they do not imply a geth rollback or that Task 9 is outstanding.
- [x] `.cursor/rules/fortel2.mdc` does **not** say the live EL is only op-geth. It forbids binding the EL off loopback and names the migration PRD. Left as-is (not in this task's freely-changeable set).

### Stray surfaces — keep-on-geth unless a follow-up says otherwise

Learning oracles. Do not silently break them at Task 5, and do not treat them as the live sequencer.

- [x] `scripts/derivation-check.sh` + `$DATA_DIR/l2/derivation-op-geth` / `derivation-anchor-op-geth` — still `require_bin op-geth` and start those isolated datadirs. Inspected; not changed.
- [x] `scripts/sequencer-stub-demo.sh` + `$DATA_DIR/l2/sequencer-stub-op-geth` — still `require_bin op-geth`. Inspected; not changed.
- [ ] Document the exception in the Task 9 closeout, or file a follow-up to retarget them. **Raised, not settled:** this closeout records that they still start isolated geth. Keep-on-geth vs follow-up is an operator decision (see Task 9 and DECISIONS NEEDED).

### Stray surfaces — replica / friends / rail (Task 7–8)

- [x] `replica/FRIENDS.md` describes `op-reth --full` + op-node, loopback-by-default ports, and clone verification against the published artifact hashes (2026-09-14). Routes friends with a Render account to fortel2-replica `RUNNING.md` § *On Render* (fortel2-replica #58) without duplicating plan/disk numbers. Continues to point at `fortel2-replica`: the `fortel2-node` extraction was **rejected** — see fortel2-replica R-0018.
- [x] `scripts/pack-replica-artifacts.sh` — artifacts unchanged (no new genesis).
- [x] `fortel2-replica` geth `Dockerfile` retired (Task 9 / R-0019, #56). Live image is `Dockerfile.reth`.
- [ ] `deployments/rail-interface.json` notes that mention op-geth bind (URLs stay; wording). **Not edited** — `deployments/` is out of scope for this docs task. Notes still say “op-geth itself never leaves 127.0.0.1” (loopback policy, still true of the EL) and still name `http://fortel2-replica:10000` for SOS in-Render (the deleted geth slug; live is `fortel2-replica-reth`). Report, do not change.
- [x] `config/cloudflared-write.yml.example` still forbids pointing at raw EL admin ports (`:9545` / `:9546` / `:9551` / `:9547`).

### Operations (other)

- [x] Mac: controlled `stop-all-sepolia` / `start-all-sepolia` restart on the new datadir. (Task 6)
- [x] Render: restart on the **new** disk (Task 7). Disk later resized 10 → 50 GB (R-0019); follow-up closed.
- [x] Resource use within declared limits. (D-0122 / D-0128 Q5)
- [x] Rollback was **not** rehearsed as a live restore after Task 9, because the resource was removed. Verifier-first procedure remains in git as history (§9); it is not a supported recovery.
- [x] `./scripts/status.sh` and logs say the live EL name (`op-reth` when `FORTEL2_EL=reth`).

### Repository boundaries

- [x] `ForteL2` owns sequencing, fault proofs, canonical artifacts.
- [x] `fortel2-replica` owns operated Render RPC.
- [x] The friend verifier is `fortel2-replica`'s default `docker compose` path, not a third repo (R-0018). Friend Render is the same repo's `RUNNING.md` § *On Render* (#58), not a Blueprint.
- [x] One source of truth for published config + hash check. (`config/SHA256SUMS` in fortel2-replica)

## 11. Open questions

Answer during Task 1 or 2 unless noted.

| # | Question | Status after P:0 |
|---|---|---|
| 1 | Exact coordinated `op-node` / `op-reth` pin? | **Closed (Task 1, #176, D-0109), then moved (D-0147, D-0149, D-0150, D-0154, D-0155, D-0156, D-0158, D-0163, D-0165).** Task 1 recorded v1.19.2 (`da197e45`) + `op-reth/v2.3.3` (`2.3.0-dev` `9384bc53`). D-0147 moved the sequencer binaries to commit `9f76a9d2` (op-node `v1.19.8`, op-batcher `v1.17.1`, op-proposer `untagged`) because v1.19.2 cannot hash Glamsterdam L1 headers. D-0149 moved op-reth to tag `op-reth/v2.5.0`, which reports `op-reth Version: 2.5.0` commit `9f76a9d216f2d9aa99c5f45d7aad674acde93c14`. D-0150 moved the repository pin for all four to monorepo commit `da6d3252491754837a778061db0cc47236ec13c6`: op-node `v1.19.9`, op-batcher `v1.17.2`, op-proposer `untagged`, op-reth tag `op-reth/v2.6.0` which reports `op-reth Version: 2.6.0` (the tag string is not the version line). `scripts/check-el-pins.sh` enforces that set and goes red on v1.19.8 / `9f76a9d2`, on v1.19.2 / `da197e45`, and on `2.5.0` / `9f76a9d2` and `2.3.0-dev` / `9384bc53`. D-0154 (CVE-2026-111943) moved the pin to two commits: op-node `v1.19.11` / op-batcher `v1.17.4` / op-proposer `untagged` at `43c071cb` (go1.26.10), and op-reth tag `op-reth/v2.6.1` reporting `op-reth Version: 2.6.1` commit `e16bffa18420c86dbab693097bc33117f74a5f7d`; the D-0150 set now fails the check. The running sequencer is the D-0154 pair since 2026-10-22 09:08 PT, and the check exits 0 on the live symlinks. D-0155 moved op-reth to tag `op-reth/v2.8.0` reporting `op-reth Version: 2.8.0` commit `d6620202d4e563957830e688007a0cab29bd80f3` (running since 2026-10-28 10:59 PT; v2.6.1 now fails the check and is the Mac rollback). D-0156 moved op-batcher alone to `v1.18.0` at `d6620202` (version-only release; running since 2026-10-29 07:55 PT). The v2.6.0 / v1.19.9 trees also stay on disk. The `da197e45` tree remains the prestate tree only. The v2.5.0 clone stays on disk. The v2.3.3 clone remains. |
| 2 | Does 852 hardfork config need adjustment for that pin (without changing genesis)? | **No change needed for first-N.** Rollup has no `karst_time`; Task 1 research: Jovian minimums far older, no getPayloadV5 required. **Reconfirmed at safe-head (Task 3, D-0114):** full 20-block three-way parity genesis→394470. |
| 3 | Which historical-proof flags/retention does `cannon-kona` + shortened withdrawal window need? | **Closed (Task 4, #189, D-0116):** `--proofs-history` with `op-reth proofs init --proofs-history.skip-backfill` before FIRST start of the datadir (store fills forward; no retroactive backfill). Judge + withdrawal-prove + deep `eth_getProof` all ran against this profile. |
| 4 | Does Render public RPC need archive, or is `--full` enough? | **Answered — needs archive-class retention (D-0126).** The consumer sweep: SettlementExplorer requires historical `eth_getLogs`/receipts/`getTransactionByHash` from the replica (it is the explorer's only reachable endpoint in prod); SettlementOS needs only latest-block balance reads. `--full` prunes receipts (D-0125) and breaks the explorer, so the reth replica must retain receipts+tx-lookup+logs across history (full archive, or a state-pruned/receipt-retaining config). `entrypoint-reth.sh` gained `RETH_ARCHIVE=1` (fortel2-replica #47) and, because a prior `--full` boot persists prune segments in `reth.toml`, the archive path also deletes that file (#48 / R-0015); the Render replica is archive as of D-0127. |
| 5 | Disk/RAM of a clean 852 op-reth sync on Render under current RPC load? | **Answered (D-0128).** Archive datadir 1.2 GB at ~857k blocks, growing ≈170 MB/day (rocksdb is the biggest mover); RSS peak 724 MB / avg 451 MB of 2 GiB, CPU 5-min peak 9.8 %. Plan stays Standard. **Disk follow-up CLOSED (R-0019, 2026-09-14):** operator resized `fortel2-replica-reth-data` 10 → **50 GB** (same disk id, resized not replaced). R-0017 asked for ≈25 GB before 2026-10-20; Render offers fixed sizes and 25 is not one, so 50 is the next step up. Do not re-open a 2026-10-20 grow task. |
| 6 | Mid-chain rewind without `debug_setHead` on a keeper? | **Settled (Task 2, D-0110):** wipe the reth datadir + re-derive from 852 genesis; `debug_setHead` never. Task 3 may revisit only with evidence. |
| 7 | Beacon requirement for friends if `--l1.beacon.ignore=true` stays operator-only? | **Open.** Live Sepolia and the spike ignore beacon (calldata DA). Task 8 must not require a beacon unless a later pin does. |

## 12. Inspection limits

- **Done:** Mini P:0 sidecar (first-N hash-match; `tasks/spike-op-reth.md`). Task 1 pin + assertion (#176, D-0109). Task 2 selector/guards + 852 sidecar start (#178, D-0110). Task 3 safe-head catch-up (lag 0) and 20-sample three-way parity + restart/resume (#184, D-0114; `tasks/task3-op-reth-safe-head-parity.md`).
- **Done (Task 4, #189, D-0116):** SafeDB post-enable, historical proofs, output-root parity, judged-valid claim, withdrawal initiate+prove from candidate artifacts. Finalize tail = Task 5 gate (D-0116).
- **Done (Task 5 Phase B, D-0120):** live cutover to op-reth at 473031→473032, two launchd cycles clean on the renamed process set; unsafe-tip behavior now proven by production (reth is the producer).
- **Done (Task 5 closeout, #200/#203, D-0121):** L2 transfer, authenticated write, reth-era withdrawal initiate→prove→finalize on real clocks, viewer CORS on reth.
- **Done (Task 6, D-0122):** ~134 h observation, 8 launchd cycles (one partial wake root-caused and fixed by #207, then three clean scheduled), replica parity, resources measured; PROMOTE.
- **Task 7 (Render replica):** CLOSED (D-0129, 2026-09-12). Phase A (#44/#45), snapshot bootstrap (D-0124, #46), archive restore (D-0127, #47/#48), Phase B (R-0016, #50), Phase C env repoint (D-0128, R-0017 #51), 24 h window clean, geth + staging gateway suspended 2026-09-12 and **deleted in Task 9**. Render hostnames are slugs; rename-swap does not move traffic.
- **Task 8 (friend path in fortel2-replica):** engineering landed (R-0018 #53/#55, compose L1_RPC_KIND #56, friend Render + untrusted-reference parity #58 / R-0020). Clean-room deploy still unrun (no docker host in the loop). Recruiting is operator-owned; two candidates expected the week of 2026-09-21.
- **Task 9 (geth removal):** executed 2026-09-14 (R-0019). Geth files deleted from fortel2-replica; operator deleted the geth pserv + 50 GB disk and the staging gateway. **Friend-sync gate skipped, not met.** **No geth rollback resource remains.** R-0017 disk follow-up CLOSED (10 → 50 GB; Render has no 25 GB size).
- **Not done / not settled:** friend clean sync (the skipped Task 9 gate); clean-room deploy; learning-oracles keep-on-geth vs follow-up (`derivation-check.sh` / `sequencer-stub-demo.sh` still start isolated op-geth). Sidecar `--wipe` / `reset.sh` live-datadir guard landed: `wipe_reth_datadir` refuses `$DATA_DIR/l2/op-reth` when live op-reth evidence is present; `start-op-reth-verifier.sh` refuses to start on that slot under the same evidence. A sidecar on a reth-live host must set `FORTEL2_RETH_DATADIR=$DATA_DIR/l2/spike-op-reth`.
- Codex review on `a00920d` (pause sequencing before `unsafe == safe`; verifier-first rollback; rpckind matches provider) is incorporated here. The `admin_stopSequencer` / `admin_startSequencer` helper that review asked for is `scripts/sequencer-admin.sh` (Task 5 Phase A, #192) and was used live at cutover (D-0120).
- Mac live datadir internals, `.env.sepolia` values, and Render dashboard state were not copied into git.
- Do not paste provider URLs or tokens into this file.

## 13. References

- Spike: `tasks/spike-op-reth.md`
- Script: `scripts/spike-op-reth.sh`
- Live Sepolia sequencer L1 kind: `scripts/04-start-sequencer-sepolia.sh` (`SEPOLIA_L1_RPC_KIND:-quicknode`)
- Roadmap: `tasks/prd-l2-learning-chain.md`
- Phase 7 (do not wipe from here): `tasks/prd-phase-7-fault-proofs.md`
- Friend runbook (op-reth since 2026-09-14; Render path routes to fortel2-replica `RUNNING.md`): `replica/FRIENDS.md`
- ForteL2: <https://github.com/StephenForte/ForteL2>
- Operated replica: <https://github.com/StephenForte/fortel2-replica>
- OP node selection: <https://docs.optimism.io/use-cases/choose-your-node-stack>
- OP op-reth sequencer setup: <https://docs.optimism.io/chain-operators/tutorials/create-l2-rollup/op-reth-setup>
- OP op-reth run: <https://docs.optimism.io/node-operators/op-reth/run/opstack>
