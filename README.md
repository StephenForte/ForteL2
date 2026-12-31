# ForteL2

A personal Ethereum Layer 2, built on the [OP Stack](https://docs.optimism.io/) to understand how rollups actually work — by running one, then rebuilding its components from scratch — with a tentative plan to eventually graduate the chain to Ethereum mainnet as a full-fledged L2.

The strategy is **run first, rebuild later**. The early phases stand up the real production OP Stack on a Mac mini against a local L1 devnet, so the full pipeline is observable end to end: L2 block production → batch submission to L1 → state root proposals. Later phases progressively replace individual components (batcher, proposer, derivation pipeline) with from-scratch reimplementations targeting the [OP Stack specs](https://github.com/ethereum-optimism/specs), migrate the L1 to Sepolia, add remote and friend-operated replica nodes, and explore fault proofs and decentralized sequencing.

**Phases 1–8 are learning phases**: no real funds, no external users, no uptime commitments. Mainnet (Phase 9) is a gated, tentative decision — it requires the learning phases to succeed and a geographically distributed set of friend-operated verifier nodes to exist first. The acceptance criteria throughout require explaining concepts in writing, not just keeping processes alive.

## Architecture

Base-style rollups don't have PoS validators. The roles here are:

| Component | Role | Implementation |
|---|---|---|
| **Sequencer** | Orders transactions, builds L2 blocks | op-node + **op-reth** (sequencer mode; live since 2026-09-02, `FORTEL2_EL=reth`). There is no geth rollback: Task 9 (2026-09-14) deleted the Render geth pserv and its disk (fortel2-replica R-0019). |
| **Batcher** | Compresses L2 tx data, posts it to L1 | op-batcher → custom rebuild (Phase 4) |
| **Proposer** | Posts L2 state output roots to L1 | op-proposer → custom rebuild (Phase 5) |
| **Replica / verifier** | Derives the L2 independently from L1 data | stock op-node + EL (verifier mode); remote on Render, then friend-operated |
| **Pipeline viewer** | Loopback-only UI showing sequencer / batcher / proposer / mempool activity | DIY static UI polling RPC — ops dashboard, not a full block explorer |
| **Block viewer** | Latest L2 blocks → per-block detail (Blockchair-shaped) | Phase 6 — still loopback/static; Blockscout much later |

Everything runs as **native arm64 binaries** on a single Apple Silicon Mac mini — no Docker, no Kurtosis (see Design Decisions and `tasks/spike-notes.md`). Local L1 is Anvil; the demo dApp is a MetaMask-connected guestbook.

## Roadmap

| Phase | Scope | Status |
|---|---|---|
| **0** | Deployment-path spike: Kurtosis `optimism-package` vs. manual builds on Apple Silicon | ✅ Done — verdict: manual native builds |
| **1** | Full OP Stack devnet on the Mac mini: Anvil L1, op-deployer, sequencer, batcher, proposer, demo dApp | ✅ Done |
| **1b** | Bridging: L1→L2 deposits via the Standard Bridge; full L2→L1 withdrawals with a shortened challenge window; Phase 2 readiness gate | ✅ Done |
| **1c** | DIY pipeline viewer: live sequencer / batcher / proposer / tx activity panels on loopback | ✅ Done |
| **1d** | Viewer mempool signal + Sepolia funding and fresh-key gate | ✅ Done |
| **2a** | Sepolia scaffold: `.env.sepolia` tree, L2 chain **852**, public RPC, no on-chain spend | ✅ Done |
| **2b** | Disposable `op-deployer apply` on Sepolia + genesis under `deployments/sepolia/` | ✅ Done — 2026-07-22 deploy now **pinned through Phase 6** |
| **2c** | L2 against Sepolia L1 (short batcher/proposer run + deposit dry-run) | ✅ Done |
| **2d** | Dedicated L1 RPC via **QuickNode** (env swap; no redeploy) | ✅ Done |
| **3** | **Replica node on Render** — stock verifier, L1-derived sync ([fortel2-replica](https://github.com/StephenForte/fortel2-replica)) | ✅ Done |
| **EL** | **op-geth → op-reth** (parallel; not a phase number) | **Tasks 1–7 and 9 executed; Task 8 engineering landed, clean-room deploy unrun.** Cutover 2026-09-02, promoted 2026-09-08 (D-0122) (block 473032, [D-0120](tasks/decisions.md)); [`tasks/prd-op-reth-migration.md`](tasks/prd-op-reth-migration.md); Task 7 Render replica: **DONE — public read + SOS private read serve op-reth since 2026-09-11 (D-0128)**; **Task 9 executed 2026-09-14 (fortel2-replica R-0019):** geth pserv + 50 GB disk and staging gateway deleted; public read re-verified `reth/v2.3.0-9384bc5` (the tip recorded alongside it, 982723, was a **stalled** head — the replica was down 12.7 h on a corrupt PublicNode L1 header; see the PRD § Task 9). **Friend-sync gate skipped, not met.** **No geth rollback resource.** **R-0017 disk follow-up CLOSED** (reth disk 10 → 50 GB; Render has no 25 GB size). |
| **3b** | **Friend-operated verifier nodes**: geographically distributed operators, onboarded on Sepolia first | Planned — runbook [`replica/FRIENDS.md`](replica/FRIENDS.md) (laptop/VPS compose, or your own Render account via fortel2-replica `RUNNING.md`); recruiting is operator-owned |
| **4** | **Reimplement the batcher** from scratch; swap out op-batcher | ✅ Done — [`tasks/prd-phase-4-batcher.md`](tasks/prd-phase-4-batcher.md) + [`batcher/`](batcher/); `USE_CUSTOM_BATCHER=1` opt-in |
| **5** | **Reimplement the proposer** from scratch; swap out op-proposer | ✅ Done — [`tasks/prd-phase-5-proposer.md`](tasks/prd-phase-5-proposer.md) + [`proposer/`](proposer/); `USE_CUSTOM_PROPOSER=1` opt-in |
| **6** | **Derivation / minimal sequencer** + simple Blockchair-style **block viewer** (latest blocks → block detail); Blockscout stays much later | ✅ Done (2026-08-04) — [`tasks/prd-phase-6-derivation.md`](tasks/prd-phase-6-derivation.md) + [`derivation/`](derivation/) + [`blocks/`](blocks/) |
| **3a** | Native Mac mini Sepolia L1 (optional; was 2e) — after 4–6 unless RPC forces earlier | Deferred |
| **7** | **Fault proofs**: run op-challenger, exercise a dispute game against a deliberately bad proposal — begins with a **coordinated redeploy** (all new fault-game immutables chosen in one sitting) + network-wide reset | Complete (demonstration) — redeploy done 2026-08-22 (D-0068); type-8 game registered and respected (D-0077); challenger live, valid game watched unattacked (D-0082), bad proposal defeated CHALLENGER_WINS (D-0083), closeout note written (D-0085); **demonstration complete**. Spec [`tasks/prd-phase-7-fault-proofs.md`](tasks/prd-phase-7-fault-proofs.md) (do not execute the wipe from this row) |
| **8** | **Decentralized sequencer** exploration: multiple candidates, leader election | Planned |
| **9** | **Mainnet (tentative)**: graduate to Ethereum mainnet as L1, production key management, real ETH economics — gated on earlier phases + committed distributed node network | Decision not locked — P7-0 leftovers expanded in [`tasks/prd-mainnet-pilot.md`](tasks/prd-mainnet-pilot.md) |

Canonical acceptance criteria: `tasks/prd-l2-learning-chain.md`.

## Design decisions

- **Native builds, no containers.** The Phase 0 spike attempted Kurtosis's `optimism-package`; OrbStack disrupted host networking and the enclave never stabilized, while op-node and op-geth built cleanly as native arm64 binaries. Verdict: manual builds from the optimism monorepo, orchestrated with shell scripts. No Docker on this workstation.
- **DIY viewers instead of Blockscout.** Hosted explorers need a non-loopback RPC; self-hosted Blockscout needs containers. Both stay out of scope for a long time. Phase 1c ships a purpose-built loopback **pipeline viewer** (sequencer→batcher→proposer + mempool). Phase 6 adds a simple Blockchair-style **block viewer** (newest-first blocks list + per-block detail) — still loopback/static, still not Etherscan/Blockscout.
- **Withdrawals in Phase 1b, not later.** The 7-day challenge window normally makes withdrawals a scope grenade, but a local devnet controls the finalization period — shortened, the full initiate→prove→finalize flow becomes a one-evening exercise. Cheap to learn locally, expensive to learn on Sepolia where the window can't be shortened.
- **Fault proofs deferred to Phase 7.** On a solo devnet with one trusted proposer there is no adversary; the dispute game is best learned after rebuilding the proposer (Phase 5), when output roots are understood from the inside. Phase 7 **begins with the next Sepolia redeploy**: the current fault-game immutables (`faultGameMaxClockDuration=10`, learning-short proof-maturity / finality delays) are too short to exercise a real dispute game, and immutables only change via redeploy. Choose **all** new immutables in one sitting — fault-game clocks, `proofMaturityDelaySeconds`, `disputeGameFinalityDelaySeconds` — sized for realistic games (minutes-to-hours, not seconds, not mainnet's multi-day values). A forgotten parameter means a second redeploy and a second network-wide wipe.
- **Sepolia deployment pinned through Phase 6 (decided 2026-07-22).** Phases 4–6 are client-side rebuilds (batcher, proposer, derivation) against **unchanged** L1 contracts — no redeploy is needed or permitted during them. Keeping the same deployment also accumulates months of real batch history on L1, which becomes the test data for the Phase 6 derivation rebuild. The next redeploy is the **Phase 7 entry gate**.
- **Sepolia doesn't inherit the Phase 1 chain.** Phase 2 is a fresh contract deployment and fresh genesis — the local chain gets replaced, not migrated. The runbook is structured so redeployment is cheap.
- **Key hygiene as a phase gate.** Phase 2 requires fresh keys generated outside the repo — never Foundry defaults, never keys pasted into agent chats — and a funded Sepolia balance floor before sustained batcher/proposer operation.

## Success metrics

Cold start to producing L2 blocks in under 30 minutes from the runbook alone. The full pipeline — L2 tx → batch on L1 → output root on L1 — demonstrable in one sitting with `cast`. The operator can explain, without notes, what each OP Stack component does and what breaks when it stops.

## Notes

Built and operated as a solo project (for now — Phase 3b changes that). Related work: [settlementos](https://github.com/StephenForte/settlementos) and its [independent explorer](https://github.com/StephenForte/settlementos-explorer), deployed to Base Sepolia and Polygon Amoy.

### SettlementOS money-rail track

SettlementOS is the payments application; this L2 is the intended home rail. **SOS may start integration now** on Sepolia ForteL2 (chain **852**) — do not wait for Phase 3b or 4–6.

| Doc | Purpose |
|---|---|
| [`deployments/rail-interface.json`](deployments/rail-interface.json) | Chain IDs, RPCs, bridge proxies, reset + replica policy |
| [`tasks/prd-money-rail.md`](tasks/prd-money-rail.md) | ForteL2 money-rail PRD (SOS gates + **Replica update checklist**) |
| [`tasks/coordination-settlementos.md`](tasks/coordination-settlementos.md) | Who owns what (no duplicate escrow/MMF) |
| SOS handoff | `settlementos/tasks/prd-fortel2-integration.md` |

**SOS onboarding (operator):**

0. **Availability + write path:** the Sepolia sequencer RPC is stopped nightly **23:45–00:15** local (`America/Los_Angeles`); SOS retry/backoff must assume that outage. There is no uptime commitment (personal L2 on a Mac mini). **Writes** on the mini: full operator RPC at `http://127.0.0.1:9545`, D1 allowlist filter at `http://127.0.0.1:9555` (see [Write RPC filter](#write-rpc-filter-t5-d1--ethnetweb3-allowlist)). US-012 is a **GO**; Cloudflare Access hostname `https://fortel2-write.ente.ltd` dials **:9555 only** (D-0034 / D-0035; see [Authenticated Cloudflare tunnel](#authenticated-cloudflare-tunnel-t5-step-3--d-0034) and [the go/no-go](#us-012-non-loopback-gono-go--sepolia-sequencer-write-path-2026-08-11)). Access is proven. The write URL is **not** in `rail-interface.json` (other clients lack Access headers).
1. Start the Sepolia stack: `FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh` (after Phase 2b deploy + fund check).
2. Fund the SOS deployer on L2: deposit L1→L2 with `FORTEL2_ENV=.env.sepolia ./scripts/deposit-eth-sepolia.sh` (credits `ADMIN_ADDRESS` on L2), then transfer to the SOS deployer — note the env file must be sourced in *this* shell (the `FORTEL2_ENV=…` prefix only reaches the script's subprocess): `( set -a; source .env.sepolia; set +a; cast send <SOS_DEPLOYER_ADDRESS> --value <amount> --rpc-url "$L2_RPC_URL" --private-key "$ADMIN_PRIVATE_KEY" )`. The deposit script refuses to send unless `ADMIN_PRIVATE_KEY` derives `ADMIN_ADDRESS` — `OptimismPortal.receive()` credits `msg.sender`, so a mismatched key would mint ETH to the wrong L2 wallet on a successful tx with nothing pointing at the cause.
3. Point SettlementOS **locally** at the Mac sequencer **`L2_RPC_URL`** from `.env.sepolia` (loopback `http://127.0.0.1:9545`). On **Render**, SettlementOS uses `FORTEL2_SEPOLIA_RPC_URL=https://fortel2-write.ente.ltd` plus Access headers (D-0035). Deploy SOS contracts on chain **852**.
4. **Writes** (tx submit, contract deploy) → D1 filter / Access hostname for remote SOS; operator tooling stays on loopback `:9545`. **Reads:** public replica `https://fortel2-replica-rpc.onrender.com` (~3 min L1 lag); public sequencer tip `https://fortel2-sequencer-rpc.onrender.com` (tip-follow; down 23:45–00:15). SOS on Render still uses private `http://fortel2-replica:10000` (D-0032). The Access write hostname stays **unpublished** in `rail-interface.json` (D-0035).

**Replica reminder:** Phase 3 is done. Republish genesis/rollup to [fortel2-replica](https://github.com/StephenForte/fortel2-replica) only on a Sepolia **redeploy** (next expected: Phase 7). Do not pack/publish “just in case” while the deployment is pinned through Phase 6. Phase 7 order: [`tasks/prd-phase-7-fault-proofs.md`](tasks/prd-phase-7-fault-proofs.md) § Operator sequence. See also `replica/README.md` and the Network reset procedure under Phase 3.

---

# Operator runbook (Phase 1)

Phase 1 is a local OP Stack learning rollup on Apple Silicon. **Native binaries only** — no Docker, OrbStack, or Kurtosis on this host.

## Locked decisions (Phase 1)

| Choice | Value |
|---|---|
| L1 | Anvil (Foundry), chain ID **900** |
| L2 | op-geth + op-node sequencer, chain ID **901** |
| Deploy | native `op-deployer` → live Anvil |
| DA | **calldata** batches (`--data-availability-type=calldata`) — Anvil has no beacon/blobs |
| EL | **op-geth** (`--l2.enginekind=geth`) — verified arm64 in Phase 0 |
| L1 / L2 block time | **both 2s** (`L1_BLOCK_TIME` must be ≥ `L2_BLOCK_TIME`) |
| Explorer | `cast` / RPC + Phase 1c **pipeline viewer**; Phase 6 **block viewer** (done); Blockscout / hosted explorers deferred much later |

## Toolchain versions

| Tool | Version | Notes |
|---|---|---|
| Go | 1.26.7 (`darwin/arm64`) | Homebrew |
| just | 1.56.0 | Homebrew |
| yq | 4.53.3 | Homebrew |
| jq | 1.8.2 | Homebrew |
| Foundry (`forge`/`cast`/`anvil`) | 1.7.1 | `foundryup` |
| optimism monorepo (sequencer) | **Since 2026-12-04 08:47 PT (D-0180): `op-node/v1.22.0` at commit `f3c48c1d…` (clone `~/src/fortel2/optimism-op-reth-v2.11.0`, go1.26.11; tag object `0452c554`; the same commit as op-reth v2.11.0). Its rollback is repoint `bin/op-node` at `~/src/fortel2/optimism-op-node-v1.21.0/op-node/bin/op-node` (v1.21.0), then sleep/wake. The op-node statements in the rest of this cell are the previous state.** **Since 2026-12-03 08:27 PT (D-0178): `op-proposer/v1.18.0` at commit `cc9e7187…` (clone `~/src/fortel2/optimism-op-proposer-v1.18.0`, go1.26.11; tag object `4939b2ab`; `v1.18.0-rc.2` is the same commit). Its rollback is repoint `bin/op-proposer` at `~/src/fortel2/optimism-op-proposer-v1.17.1/op-proposer/bin/op-proposer` (v1.17.1) and restart the proposer only. The op-proposer statements in the rest of this cell are the previous state.** **Since 2026-11-30 15:36 PT (D-0175): `op-node/v1.21.0` at commit `2ad37990…` (clone `~/src/fortel2/optimism-op-node-v1.21.0`, go1.26.11) and `op-proposer/v1.17.1` at commit `5080a8cd…` (clone `~/src/fortel2/optimism-op-proposer-v1.17.1`, go1.26.11). op-node rollback is repoint `bin/op-node` at `~/src/fortel2/optimism-op-reth-v2.9.0/op-node/bin/op-node` (v1.20.2); op-proposer rollback is repoint `bin/op-proposer` at `~/src/fortel2/optimism-op-proposer-v1.17.0/op-proposer/bin/op-proposer`; then sleep/wake. op-batcher is unchanged. The rest of this cell is the previous state.** Previously `op-node/v1.20.2` at commit `72fcf947…` (D-0173; tag object `df1a290b` → rc tag object `a99b4868` → commit; same commit as op-reth v2.9.0); `op-batcher/v1.18.1` at commit `f73158e5…` (D-0163; tag object `0610ae13` → rc tag object `f453c3d7` → commit); `op-proposer/v1.17.0` at commit `0130abb2…` (tag object `bbaa87bf` → rc tag object `d9285d4f` → commit) | **op-node** v1.20.2 is built in `~/src/fortel2/optimism-op-reth-v2.9.0/op-node/bin/` (go1.26.11); **op-proposer** v1.17.0 in the clone `~/src/fortel2/optimism-op-proposer-v1.17.0`. `./bin/op-node` serves it since the 2026-11-17 08:45 PT sleep/wake swap (D-0173); its rollback is repoint `bin/op-node` at `~/src/fortel2/optimism-op-batcher-v1.18.1/op-node/bin/op-node` (v1.20.1) and run `dev-sleep.sh sleep` then `wake`. `./bin/op-proposer` serves v1.17.0 since 2026-10-29 10:13 PT (D-0158); its rollback is repoint at `~/src/fortel2/optimism-v1.19.11` (untagged `43c071cb`) and sleep/wake. **op-batcher** is `op-batcher/v1.19.1` at `9d19e7e9` (D-0182; tag object `05856b9f` → commit), built in the clone `~/src/fortel2/optimism-op-batcher-v1.19.1` and served by `./bin/op-batcher` since the 2026-12-10 17:46 PT swap; its rollback is repoint `bin/op-batcher` at `~/src/fortel2/optimism-op-batcher-v1.18.1/op-batcher/bin/op-batcher` (v1.18.1, D-0163) and rerun `05-start-batcher-sepolia.sh` |
| optimism monorepo (prestate) | `op-node/v1.19.2` (`da197e45…`) | `~/src/fortel2/optimism` — cannon, op-challenger, kona-host. **Never** `git checkout` this clone |
| op-geth | `v1.101702.2` | `~/src/fortel2/op-geth` |
| op-reth | tag `op-reth/v2.12.0` (tag object `4f5cb465…` → `1f6ece60…`) → reports `op-reth Version: 2.12.0` commit `1f6ece6047a088756618670394508505591cfcc6` | **Since 2026-12-10 07:06 PT (D-0181): clone `~/src/fortel2/optimism-op-reth-v2.12.0`, a different commit from op-node v1.22.0. Rollback is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.11.0/rust/target/release/op-reth` and sleep/wake; no datadir clone remains (`op-reth.pre-v2.12.0` was deleted 2026-12-15, D-0181). `./scripts/check-el-pins.sh` requires 2.12.0. The Render replica runs the same v2.12.0 since fortel2-replica R-0038 (2026-12-10 08:31 PT; the public read reports `op-reth/v2.12.0-1f6ece60/x86_64-linux`). The rest of this cell is the previous state.** **Since 2026-12-04 08:47 PT (D-0180): clone `~/src/fortel2/optimism-op-reth-v2.11.0`, the same commit as op-node v1.22.0. Rollback is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.10.0/rust/target/release/op-reth` and sleep/wake; the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.11.0` (2026-12-04) is the backstop. `./scripts/check-el-pins.sh` requires 2.11.0. The Render replica runs the same v2.11.0 since fortel2-replica R-0037 (2026-12-04; the public read reports `op-reth/v2.11.0-f3c48c1d/x86_64-linux`). The rest of this cell is the previous state.** **Since 2026-11-30 15:36 PT (D-0175): clone `~/src/fortel2/optimism-op-reth-v2.10.0`, a different commit from op-node v1.21.0. Rollback is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.9.0/rust/target/release/op-reth` and sleep/wake; the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.10.0` was deleted 2026-12-03 (disk space), so there is no datadir backstop. `./scripts/check-el-pins.sh` requires 2.10.0. The Render replica runs the same v2.10.0 since fortel2-replica R-0036 (2026-11-30; the public read reports `op-reth/v2.10.0-65e80332/x86_64-linux`). The rest of this cell is the previous state.** Previously clone `~/src/fortel2/optimism-op-reth-v2.9.0` (D-0173 pin for the Mac sequencer binary; Rust 1.99; the same clone holds op-node v1.20.2). `./bin/op-reth` serves it since the 2026-11-17 08:45 PT swap. Its datadir clone `op-reth.pre-v2.9.0` was deleted 2026-11-21 (D-0174); rollback is by binary only. The sequencer passes `--rpc.gascap=60000000` because v2.9.0 caps `eth_estimateGas` at it (default 50M; chain gas limit 60M). Rollback is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.8.2` and run sleep/wake; T8 G1 proved v2.8.2 reopens a datadir v2.9.0 has opened. `~/src/fortel2/optimism-op-reth-v2.8.1` (datadir clone `$DATA_DIR/l2/op-reth.pre-v2.8.2`), `~/src/fortel2/optimism-op-reth-v2.8.0` (its datadir clone was deleted 2026-11-13, D-0171), `optimism-op-reth-v2.6.1` (the explicit `--proofs-history.storage-version=v2` flag keeps it on the v2 store), `optimism-op-reth-v2.6.0` (datadir clone `$DATA_DIR/l2/op-reth.pre-v2.6.1`), `optimism-op-reth-v2.5.0`, and `optimism-op-reth` (v2.3.3) stayed until 2026-12-03. **2026-12-03 (operator, disk space):** deleted from `~/src/fortel2`: `optimism-op-reth` (v2.3.3), `optimism-op-reth-v2.5.0`, `-v2.6.0`, `-v2.6.1`, `-v2.8.1`, `-v2.8.2`, `optimism-v1.19.8`, `optimism-v1.19.9`, `optimism-v1.19.11`, `op-deployer-v0.8.1`, and the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.6.1`. The only rollback trees left are `optimism-op-reth-v2.9.0`, `optimism-op-reth-v2.8.0` and `optimism-op-proposer-v1.17.0`; any mention of the deleted trees as on disk or as a rollback is history. The Render replica runs the same v2.9.0 since fortel2-replica R-0034 (2026-11-19; the public read reports `op-reth/v2.9.0-72fcf947/x86_64-linux`). `./scripts/check-el-pins.sh` requires 2.9.0. |
| op-deployer | `0.7.1` (release binary) | `~/src/fortel2/bin/op-deployer` |
| Rust | `1.94.1` in-tree (pinned by `rust/rust-toolchain.toml`; rustup default may differ) | `rustup` |
| kona-host | `1.0.2` — Kona pre-image server for `cannon-kona` (D-0062) | `~/src/fortel2/bin/kona-host` |

Source trees and **runtime data** live under `~/src/fortel2/` (outside Dropbox). This repo symlinks binaries via `./bin/`. `DATA_DIR` defaults to `~/src/fortel2/data` so Anvil state / op-geth datadir are not Dropbox-synced.

**No Docker / OrbStack / Kurtosis** for Phase 1 on this workstation.

## Topology

```mermaid
flowchart LR
  subgraph L1["L1 Anvil :8545"]
    Portal[OptimismPortal / bridges]
    SysCfg[SystemConfig]
    DGF[DisputeGameFactory]
  end
  subgraph Seq["Sequencer"]
    Geth["op-reth :9545"]
    Node["op-node :9547"]
    Node -->|engine API + JWT| Geth
  end
  Batcher[op-batcher] -->|calldata batches| Portal
  Proposer[op-proposer] -->|output roots / games| DGF
  Node -->|derive + L1 head| L1
  Batcher -->|read L2 blocks| Geth
  Batcher -->|sync status| Node
  Proposer -->|rollup RPC| Node
  Dapp[Guestbook dApp] -->|eth_send / eth_call| Geth
  Viewer[Pipeline viewer] -->|syncStatus + polls| Node
  Viewer -->|batcher txs + DGF| L1
  Viewer -->|L2 blocks| Geth
```

## Roles (who does what)

- **op-reth** — L2 execution client (EVM, state, tx pool), live since 2026-09-02 via `FORTEL2_EL=reth` (D-0120). Engine API on `:9551`. Task 9 (2026-09-14, fortel2-replica R-0019) deleted the Render geth pserv and its 50 GB disk. **There is no geth rollback.** `scripts/rollback-to-geth-sepolia.sh` is leftover history; it cannot restore that disk. Recovery is a new disk and a full resync. A leftover Mac `$DATA_DIR/l2/op-geth` directory, if still present, is leftover files — not a supported recovery.
- **op-node** — consensus / derivation / sequencing. With `--sequencer.enabled` it builds L2 blocks and drives the EL. `--l2.enginekind=reth` on the live path. Local chain 901 still defaults `FORTEL2_EL=geth`; that is not a Sepolia rollback.
- **op-batcher** — compresses L2 tx data into frames and posts them to L1 (here: calldata to the batch inbox).
- **op-proposer** — posts L2 output roots to L1 via DisputeGameFactory so withdrawals can later be proven (Phase 1b).

## Quick start

```bash
cp .env.example .env          # throwaway Anvil keys — never real funds
chmod +x scripts/*.sh
./scripts/start-all.sh        # L1 → deploy (first time) → sequencer → batcher → proposer
./scripts/status.sh
./scripts/smoke-transfer.sh   # L2 ETH transfer between genesis accounts
./scripts/deposit-eth.sh      # Phase 1b: L1→L2 ETH via Standard Bridge (ADMIN)
./scripts/withdraw-initiate.sh && ./scripts/withdraw-prove.sh && ./scripts/withdraw-finalize.sh
./scripts/deploy-guestbook.sh
./scripts/serve-dapp.sh       # http://127.0.0.1:8080
./scripts/serve-viewer.sh     # http://127.0.0.1:8081 pipeline viewer (Phase 1c)
./scripts/demo-checklist.sh   # operator demo: auto smokes + human checklist
FORTEL2_ENV=.env.sepolia ./scripts/demo-checklist.sh   # Sepolia twin (or --sepolia)
./scripts/demo-live.sh --local   # health + talk track + guestbook/viewer URLs
FORTEL2_ENV=.env.sepolia ./scripts/demo-live.sh --sepolia
python3 scripts/pipeline-snapshot.py -o /tmp/fortel2-health.json   # one-shot pipeline health JSON
```

`scripts/lib.sh` refuses a duplicated active assignment of any variable when it loads the env file (commented `# KEY=` lines are ignored). The error names the variable only. Every script sources lib.sh — including unattended recovery — so a duplicate bricks them all until the extra assignment is removed.

### Tests / merge guardrails

```bash
export PATH="$HOME/.foundry/bin:$PATH"
cd contracts && forge test          # Guestbook unit + fuzz tests
./scripts/test-helpers.sh          # address / loopback / block-time / key-tripwire / viewer config / EL pin stubs
./scripts/check-el-pins.sh         # Mini arm64: op-node v1.22.0 (commit f3c48c1d) + op-reth Version 2.12.0 (commit 1f6ece6047a088756618670394508505591cfcc6), op-batcher v1.19.1 (commit 9d19e7e9), op-proposer v1.18.0 (commit cc9e7187) (CI has no Mini binaries)
# Opt-in 852 op-reth sidecar (Task 2). Live Sepolia EL is FORTEL2_EL=reth (since 2026-09-02).
# Local 901 still defaults geth (no 901 reth path). Task 5 already ran; there is no
# geth rollback (Task 9 deleted the Render disk).
# Stock 05-start-batcher-sepolia.sh passes --throttle.unsafe-da-bytes-lower-threshold=0
# only when FORTEL2_EL=reth (op-reth has no miner_setMaxDASize). FORTEL2_EL=geth
# keeps the default in the start script (local 901 / leftover selector — not a rollback).
# Do not leave OP_BATCHER_THROTTLE_UNSAFE_DA_BYTES_LOWER_THRESHOLD=0 in
# .env.sepolia — stock op-batcher reads that env on every start.
#   unset FORTEL2_ENV
#   export L1_RPC_URL="$(grep '^L1_RPC_URL=' .env.sepolia | cut -d= -f2-)"   # do not print
#   FORTEL2_EL=reth FORTEL2_RETH_PROFILE=verifier ./scripts/start-op-reth-verifier.sh --wait-blocks 5
#   ./scripts/stop-op-reth-verifier.sh
# PublicNode L1 is refused by default (D-0105/D-0123). Tip-follow from a restored snapshot is an
# explicit opt-in (D-0124, #210): the three variables go ON the start command with a PublicNode
# L1_RPC_URL (not the .env QuickNode URL). Verifier only, never the live sequencer:
#   unset FORTEL2_ENV
#   export L1_RPC_URL=https://ethereum-sepolia-rpc.publicnode.com
#   FORTEL2_ALLOW_PUBLICNODE_L1=1 SEPOLIA_L1_RPC_KIND=standard \
#     FORTEL2_EL=reth FORTEL2_RETH_PROFILE=verifier ./scripts/start-op-reth-verifier.sh --wait-blocks 5
#   ./scripts/stop-op-reth-verifier.sh
#   ./scripts/status.sh   # default procs= geth; sidecar listed only while live EL is geth
# Task 3 candidate (derive 852 to the live safe head in $DATA_DIR/l2/op-reth with
# sequencer_faultproof from first start — never reset-sepolia.sh while that dir is
# the Task 4–5 candidate). Evidence: tasks/task3-op-reth-safe-head-parity.md
#   export DATA_DIR="$(grep '^DATA_DIR=' .env.sepolia | cut -d= -f2-)"
#   FORTEL2_EL=reth FORTEL2_RETH_PROFILE=sequencer_faultproof SEPOLIA_L1_RPC_RATE_LIMIT=10 \
#     ./scripts/start-op-reth-verifier.sh
#   ./scripts/verify-reth-parity.sh   # :19545 vs loopback :9545 vs public replica
# Task 4 fault-proof / historical (sidecar SafeDB + output-root + eth_getProof
# vs the Mac archive geth — never the replica). Evidence
# tasks/task4-op-reth-faultproof.md is STATUS complete — not a Task 5 go
# and not a sequencer-cutover authorization.
#   ./scripts/verify-reth-faultproof.sh --game-l2-block N \
#     --safedb-enable-l1 N --pre-enable-l1 N
# Task 5 cutover preflight resolves those three args automatically (fail-closed):
#   FORTEL2_ENV=.env.sepolia ./scripts/cutover-to-reth-sepolia.sh --preflight-only
# Override only if automatic factory lookup fails mid-window:
#   FORTEL2_CUTOVER_GAME_L2_BLOCK      latest proposed game L2 (default: on-chain factory lookup)
#   FORTEL2_CUTOVER_SAFEDB_ENABLE_L1   sidecar SafeDB enable L1 (default 11609837; Task 4)
#   FORTEL2_CUTOVER_PRE_ENABLE_L1      known-unrecorded L1 negative (default 11600000; not enable-1)
node --test viewer/lib.test.js dapp/lib.test.js  # viewer + guestbook UTF-8 helpers
(cd scripts/bridge && npm ci && node --test lib.test.js)  # withdrawal bridge helpers
```

GitHub Actions runs the same suite on every PR (`.github/workflows/ci.yml`). Startup scripts hard-fail if `L1_BLOCK_TIME < L2_BLOCK_TIME` or operator L2 RPCs leave loopback. Broadcast scripts refuse Foundry default keys when `L2_CHAIN_ID != 901`. Public L2 JSON-RPC is only the two named read gateways in `rail-interface.json` (D-0047).

Agent workflow notes live in `AGENTS.md`. `scripts/lib.sh` process helpers (`start_bg` / `stop_bg`) are privileged — see `.github/CODEOWNERS`. `serve_static_loopback` is not privileged process control.
Stop / reset:

```bash
./scripts/stop-all.sh         # keep datadir + contracts
./scripts/reset.sh            # wipe everything → next start redeploys
```

Cold start from nothing: install toolchain (below) → `cp .env.example .env` → `./scripts/start-all.sh`.

## Toolchain install (once)

```bash
brew install go just yq jq
curl -L https://foundry.paradigm.xyz | bash && foundryup

mkdir -p ~/src/fortel2 && cd ~/src/fortel2
# Sequencer binaries (D-0154). Glamsterdam L1 headers need op-node ≥ v1.19.9.
git clone --depth 1 --branch op-node/v1.19.11 https://github.com/ethereum-optimism/optimism.git optimism-v1.19.11
# Prestate tree. cannon, op-challenger, and kona-host stay here (da197e45).
# Do not git checkout this clone — the absolute prestate is tied to it.
git clone --depth 1 --branch op-node/v1.19.2 https://github.com/ethereum-optimism/optimism.git optimism
git clone --depth 1 --branch v1.101702.2 https://github.com/ethereum-optimism/op-geth.git

cd optimism-v1.19.11
git submodule update --init --recursive
just build-superchain-go
just op-node && just op-batcher && just op-proposer

cd ../optimism
git submodule update --init --recursive

cd ../op-geth && make geth

# op-deployer: release binary (monorepo forge build wants forge 1.2.3)
curl -L -o /tmp/op-deployer.tgz \
  https://github.com/ethereum-optimism/optimism/releases/download/op-deployer/v0.7.1/op-deployer-0.7.1-darwin-arm64.tar.gz
tar -xzf /tmp/op-deployer.tgz -C /tmp
mkdir -p ~/src/fortel2/bin
cp /tmp/op-deployer-0.7.1-darwin-arm64/op-deployer ~/src/fortel2/bin/
ln -sfn ~/src/fortel2/optimism-v1.19.11/op-node/bin/op-node ~/src/fortel2/bin/op-node
ln -sfn ~/src/fortel2/optimism-v1.19.11/op-batcher/bin/op-batcher ~/src/fortel2/bin/op-batcher
ln -sfn ~/src/fortel2/optimism-v1.19.11/op-proposer/bin/op-proposer ~/src/fortel2/bin/op-proposer
ln -sfn ~/src/fortel2/op-geth/build/bin/geth ~/src/fortel2/bin/op-geth
# Rust — kona-host (below) and the op-reth second clone. Nothing Rust-related
# ships with the other tooling, so a cold-start Mac must install it here (D-0062).
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable --profile minimal
source "$HOME/.cargo/env"   # or open a new shell
# kona-host — pre-image server for CHALLENGER_TRACE_TYPE=cannon-kona (D-0060/D-0062).
# rustup honours rust/rust-toolchain.toml (1.94), so no toolchain flag is needed.
(cd ~/src/fortel2/optimism/rust && cargo build --release -p kona-host)
ln -sfn ~/src/fortel2/optimism/rust/target/release/kona-host ~/src/fortel2/bin/kona-host

# LIVE: op-reth v2.12.0 since 2026-12-10 (D-0181), op-node v1.22.0 since 2026-12-04 (D-0180),
# op-proposer v1.18.0 since 2026-12-03 (D-0178). op-reth and op-node are on different commits:
#   ~/src/fortel2/optimism-op-reth-v2.12.0      op-reth/v2.12.0     1f6ece60  rust/target/release/op-reth
#   ~/src/fortel2/optimism-op-reth-v2.11.0      op-node/v1.22.0     f3c48c1d  op-node/bin/op-node
#   (op-reth rollback: ~/src/fortel2/optimism-op-reth-v2.11.0, v2.11.0 f3c48c1d — same tree as live op-node;
#    op-node rollback: ~/src/fortel2/optimism-op-node-v1.21.0, v1.21.0 2ad37990; then sleep/wake)
#   ~/src/fortel2/optimism-op-proposer-v1.18.0  op-proposer/v1.18.0 cc9e7187  op-proposer/bin/op-proposer
#   (op-proposer rollback: ~/src/fortel2/optimism-op-proposer-v1.17.1, v1.17.1 5080a8cd; restart the proposer only)
# Same recipe as below with those tags and paths; build Go with GOTOOLCHAIN=go1.26.11.
# ./bin/op-reth, ./bin/op-node and ./bin/op-proposer point at those three paths.
# The block below builds an older pin (v2.9.0 / v1.20.2). It is the recipe, not the current rollback.
#
# op-reth + op-node — one clone at tag op-reth/v2.9.0 (D-0173). Tag object 5eb85ebe
# points at lightweight tag op-reth/v2.9.0-rc.1, which points at commit 72fcf947.
# op-node/v1.20.2 is the same commit. Do NOT `git checkout`
# ~/src/fortel2/optimism (op-node/v1.19.2, da197e45): that tree still backs
# cannon, op-challenger, and kona-host. Do NOT `git checkout`
# ~/src/fortel2/optimism-op-reth (v2.3.3), optimism-op-reth-v2.5.0,
# optimism-op-reth-v2.6.0, optimism-op-reth-v2.6.1, optimism-op-reth-v2.8.0,
# optimism-op-reth-v2.8.1, optimism-op-reth-v2.8.2, or optimism-op-reth-v2.9.0 (Mac rollback).
# Unset CARGO_TARGET_DIR so the binary lands in this clone, not a sandbox cache.
# Rollback from v2.12.0: repoint bin/op-reth at optimism-op-reth-v2.11.0, then run sleep/wake (D-0181).
# op-node rollback from v1.22.0: repoint bin/op-node at optimism-op-node-v1.21.0 (D-0180).
git clone --depth 1 --branch op-reth/v2.9.0 https://github.com/ethereum-optimism/optimism.git ~/src/fortel2/optimism-op-reth-v2.9.0
cd ~/src/fortel2/optimism-op-reth-v2.9.0
# op-node's --version comes from its own tag; without it the build reports untagged/rc.
git fetch --depth 1 origin tag op-node/v1.20.2 tag op-node/v1.20.2-rc.1
git submodule update --init --recursive
just update-superchain-registry-submodule || true
cd rust && unset CARGO_TARGET_DIR && GIT_VERSION=v2.9.0 \
  GIT_COMMIT="$(git rev-parse HEAD)" \
  GIT_DATE=2026-11-11T21:28:18Z \
  BUILD_PROFILE=release \
  cargo build --release --locked --bin op-reth --manifest-path op-reth/bin/Cargo.toml
# Binary lands at rust/target/release/op-reth.
# Measured --version (tag string is not this line):
#   op-reth Version: 2.9.0
#   Commit SHA: 72fcf9479ea7ee1105b823d23da8bf58ba58136d
ln -sfn ~/src/fortel2/optimism-op-reth-v2.9.0/rust/target/release/op-reth ~/src/fortel2/bin/op-reth
# op-node v1.20.2 from the same clone, built with Go 1.26.11 (the tag's go.mod says 1.26.10).
(cd ~/src/fortel2/optimism-op-reth-v2.9.0 && GOTOOLCHAIN=go1.26.11 just build-superchain-go && GOTOOLCHAIN=go1.26.11 just op-node)
# Measured --version: op-node version v1.20.2-72fcf947-<unix>
ln -sfn ~/src/fortel2/optimism-op-reth-v2.9.0/op-node/bin/op-node ~/src/fortel2/bin/op-node
# Mini .env BIN_DIR is this repo's ./bin. From the ForteL2 repo root:
#   ln -sfn ~/src/fortel2/optimism-op-reth-v2.9.0/rust/target/release/op-reth ./bin/op-reth
#   ln -sfn ~/src/fortel2/optimism-op-reth-v2.9.0/op-node/bin/op-node ./bin/op-node
#   ./scripts/check-el-pins.sh
# eth_getLogs with fromBlock past the head is -32602 on v2.8.0 (v2.6.1 returned []).

# op-batcher — clone at op-batcher/v1.19.1 (D-0182). Replaces the op-batcher link above.
git clone --depth 1 --branch op-batcher/v1.19.1 https://github.com/ethereum-optimism/optimism.git ~/src/fortel2/optimism-op-batcher-v1.19.1
(cd ~/src/fortel2/optimism-op-batcher-v1.19.1 && GOTOOLCHAIN=go1.26.11 just op-batcher)
# Measured --version: op-batcher version v1.19.1-9d19e7e9-<unix>
ln -sfn ~/src/fortel2/optimism-op-batcher-v1.19.1/op-batcher/bin/op-batcher ~/src/fortel2/bin/op-batcher
# The v1.18.1 clone (optimism-op-batcher-v1.18.1, D-0163) stays as the batcher rollback.

# This clone also holds op-node v1.20.1 (D-0165), now the op-node rollback binary;
# op-node v1.20.2 in optimism-op-reth-v2.9.0 above is the first rollback step (D-0175).
```

## Endpoints

| Service | URL |
|---|---|
| L1 RPC | `http://127.0.0.1:8545` (chain 900) |
| L2 RPC | `http://127.0.0.1:9545` (chain 901) |
| op-node RPC | `http://127.0.0.1:9547` |
| dApp | `http://127.0.0.1:8080` |
| Pipeline viewer | `http://127.0.0.1:8081` |

Prefunded L1/L2 accounts use the Foundry test mnemonic (`test test … junk`). Keys are in `.env.example`.

**L2 funding quirk:** `fundDevAccounts = true` funds many Anvil-style accounts on L2, but **not** account 0 (`ADMIN_ADDRESS` / `0xf39F…`). Use `DEMO_A` / `DEMO_B` (or batcher/proposer/sequencer keys) for L2 txs. Account 0 remains the L1 deployer and stays richly funded on L1 — which makes it the natural sender for Phase 1b deposits.

## Deposits L1 → L2 (US-010)

```bash
./scripts/deposit-eth.sh
# optional: DEPOSIT_AMOUNT=0.25ether ./scripts/deposit-eth.sh
```

This calls `L1StandardBridge.bridgeETH` from **ADMIN** (rich on L1, zero on L2 at genesis). op-node derives a **deposit transaction** onto L2; the script prints the L1 tx hash and waits until ADMIN’s L2 balance rises.

**How deposits differ from normal L2 txs:** a MetaMask / `smoke-transfer.sh` tx enters the sequencer mempool and can be reordered or censored by the sequencer. A deposit is an L1 transaction to the portal/bridge; the derivation pipeline **must** include it in an L2 block. The sequencer cannot drop it without stalling derivation. That is why deposits are the censorship-resistant ingress path even on a centralized sequencer.

## Withdrawals L2 → L1 (US-011)

Full path (three txs): **initiate on L2 → prove on L1 → finalize on L1**.

```bash
# After a deposit (ADMIN needs L2 ETH), with proposer running:
./scripts/withdraw-initiate.sh    # L2ToL1MessagePasser.initiateWithdrawal
./scripts/withdraw-prove.sh       # wait for dispute game + OptimismPortal.proveWithdrawalTransaction
./scripts/withdraw-finalize.sh    # resolve game if needed, wait/warp delays, finalizeWithdrawalTransaction
./scripts/verify-portal-delays.sh # inspect portal immutables

# Sepolia L2 852 (remote L1 — Anvil wrappers refuse it). Real clocks; no evm_mine/warp.
# Initiate stays on loopback L2 and refuses Foundry default keys:
FORTEL2_ENV=.env.sepolia ./scripts/withdraw-initiate-sepolia.sh
# optional amount: WITHDRAW_AMOUNT=0.0001ether FORTEL2_ENV=.env.sepolia ./scripts/withdraw-initiate-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/withdraw-prove-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/withdraw-finalize-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/withdraw-finalize-sepolia.sh --dry-run   # reads + portal eth_call; sends nothing
```

On Sepolia the respected game is type 8 today. After the U20 upgrade it is type 9 (super-root). A type-9 game's sequence number is an L2 timestamp, not a block number. Prove selects a type-9 game by that timestamp and builds the output-root proof at the L2 block for it (`(timestamp − genesis.l2_time) / block_time` from `rollup.json`). The type-8 path still passes the withdrawal's L2 block number to `getGame`. `scripts/withdraw-initiate.sh` remains the local Anvil initiator (`assert_local_rpc_urls`); it is not the Sepolia path.

Artifacts land in `$DATA_DIR/bridge/last-withdrawal.json` (L2 + prove + finalize hashes). Prove/finalize use a small Node helper under [`scripts/bridge/`](scripts/bridge/) (`viem` op-stack actions; `npm ci` on first run). Sepolia wrappers `cd` there before `node` so viem resolves from any caller cwd. See that README for `--dry-run` verdicts and `FINALIZE_REAL_CLOCK_MAX_WAIT_MS` (default 2h).

### Shortened challenge window (local only)

`scripts/02-deploy-contracts.sh` writes op-deployer `[globalDeployOverrides]`:

| Intent / env knob | Default (local) | Mainnet-scale |
|---|---|---|
| `proofMaturityDelaySeconds` (`PROOF_MATURITY_DELAY_SECONDS`) | **12** | 604800 (7d) |
| `disputeGameFinalityDelaySeconds` (`DISPUTE_GAME_FINALITY_DELAY_SECONDS`) | **6** | 302400 (3.5d) |
| `faultGameMaxClockDuration` | **10** | hours+ |
| `faultGameWithdrawalDelay` | **1** | longer |

These are portal/game **immutables** — changing them requires `./scripts/reset.sh` then `./scripts/start-all.sh` (redeploy). If your `op-deployer` build ignores the overrides ([optimism#14869](https://github.com/ethereum-optimism/optimism/issues/14869)), `verify-portal-delays.sh` warns and `withdraw-finalize.sh` **Anvil time-warps** (`evm_increaseTime`) using the portal’s on-chain delays and the dispute game’s on-chain `maxClockDuration` (not just `.env` defaults) so the learning path still completes in one sitting.

**Why mainnet uses ~7 days:** the prove→finalize delay is the window for an honest party to challenge a bad output root before funds leave L1. On this solo learning chain the proposer key is trusted (no `op-challenger`); shortening the window is for operator ergonomics only. Fault proofs (Phase 7) are what replace “trust the proposer” with “anyone can dispute.”

## `rollup.json` in plain words

After deploy, `deployments/.deployer/rollup.json` tells op-node how this L2 relates to L1:

- **`l1_chain_id` / `l2_chain_id`** — which L1 we settle on (900) and our L2 identity (901).
- **`block_time`** — seconds between L2 blocks (2).
- **`batch_inbox_address`** — L1 address the batcher sends compressed tx data to.
- **`deposit_contract_address`** — OptimismPortal on L1 (deposits; Phase 1b).
- **`genesis`** — L2 genesis hash/number/time and system config snapshot (batcher address, gas limits, etc.).

## What is inside a batch? (US-005)

The batcher watches L2 blocks, packs their transactions into **channels** of compressed **frames**, and submits those frames to L1 (here as ordinary calldata txs to the batch inbox). Anyone with the L1 history can re-run the **derivation pipeline** (what op-node does in verifier mode) and rebuild the same L2 chain. That is what “the L2 is derivable from L1” means: L1 data availability, not L2 peer sync, is the source of truth for reconstructing state.

### Observed: stop batcher 5 minutes, then restart (US-005)

Ran on this chain (2026-07-18): kill `op-batcher` only, leave sequencer + Anvil running, sample every 30s, then `./scripts/05-start-batcher.sh`.

| Phase | What happened |
|---|---|
| During stop (~5 min) | **Batcher L1 nonce frozen** at 49 (no new batch txs). **Unsafe L2 kept advancing** (~308 → 459). **Safe L2 stuck** at 296 — derivation cannot promote new unsafe blocks without fresh L1 data. |
| On restart | Batcher immediately closed a **catch-up channel** covering the backlog (~164 L2 blocks, ~12KB compressed calldata, gas ~498k vs normal ~41k). Nonce resumed climbing (49 → 57 in ~90s). **Safe L2 climbed** toward the tip (296 → 496) as frames landed and op-node derived them. |

Takeaway: stopping the batcher does **not** stop the sequencer; it only pauses L1 data availability. Restart recovers by posting a larger backlog batch, then resumes steady-state cadence.

### Phase 4 — custom batcher (opt-in)

Learning rebuild under [`batcher/`](batcher/). Stock `op-batcher` stays the default.

```bash
# Local demo
USE_CUSTOM_BATCHER=1 ./scripts/05-start-batcher.sh
# Kill switch
kill "$(cat "$DATA_DIR/pids/op-batcher.pid")" && rm -f "$DATA_DIR/pids/op-batcher.pid"
./scripts/05-start-batcher.sh

# Optional Sepolia window (~15 min max) — requires explicit confirm
FORTEL2_ENV=.env.sepolia USE_CUSTOM_BATCHER=1 CONFIRM_CUSTOM_BATCHER_SEPOLIA=1 \
  ./scripts/05-start-batcher-sepolia.sh
```

Wire-format notes and safe/unsafe lag: [`tasks/spike-phase-4-batcher.md`](tasks/spike-phase-4-batcher.md) (US-045). Operator switch details: [`batcher/README.md`](batcher/README.md).

### Phase 5 — custom proposer (opt-in)

Learning rebuild under [`proposer/`](proposer/). Stock `op-proposer` stays the default. Posts to **DisputeGameFactory** (`PROPOSER_GAME_TYPE=1`); L2OutputOracle is unused on this deploy.

```bash
# Local demo
USE_CUSTOM_PROPOSER=1 ./scripts/06-start-proposer.sh
# Kill switch
kill "$(cat "$DATA_DIR/pids/op-proposer.pid")" && rm -f "$DATA_DIR/pids/op-proposer.pid"
./scripts/06-start-proposer.sh

# Optional Sepolia window (~15 min max) — requires explicit confirm.
# Custom proposer refuses PROPOSER_GAME_TYPE=9 (that port is OPU-3b).
FORTEL2_ENV=.env.sepolia USE_CUSTOM_PROPOSER=1 CONFIRM_CUSTOM_PROPOSER_SEPOLIA=1 \
  ./scripts/06-start-proposer-sepolia.sh

The stock Sepolia proposer also supports `PROPOSER_GAME_TYPE=5` for permissioned super roots. Type 5 resolves at creation and has no bond to claim. With `FORTEL2_ENV=.env.sepolia`, `scripts/set-respected-game-type-sepolia.sh` audits the transition and `scripts/blacklist-game-sepolia.sh <game>` checks an individual foreign game. Both default to a dry run and require `--execute` to send. The switch records the audited block and factory count, then checks new entries through the receipt block. If that check fails, the switch has already been sent. Retry the printed `--reconcile-only <from-gameCount> <to-block>` command and review any flagged game.

**Sepolia stock proposer, super roots.** Since 2026-11-30 (SEC-1, D-0176) live `.env.sepolia` has `PROPOSER_GAME_TYPE=5` and the respected game type is 5 (SuperPermissioned): only the proposer can create a game, and a game is resolved the moment it is created. From the U20 cutover (OPU-4, 2026-10-30, D-0162) until then both were 9. Before that it was `8`, which starts stock `op-proposer` with `--rollup-rpc` and no `--superroot-rpcs`. Type 9 starts with `--superroot-rpcs` set to the loopback op-node and no `--rollup-rpc`. The script refuses type 9 while `gameImpls(9)` is the zero address, and refuses type 9 when `PROPOSER_ROLLUP_RPC` is set: op-proposer v1.17.0 would otherwise accept a rollup RPC for type 9 and post an output root as `rootClaim`. Restart the proposer after the variable change. Do not point this script at the live pidfile from a fork rehearsal; set `FORTEL2_ISOLATED_DATA_DIR` so `PID_DIR` stays off the live `DATA_DIR`.

**U21 / op-contracts v9 (2026-11-12, D-0170).** L1 contracts only; no node change. Portal ETH moved to the new ETHLockbox `0xD0bf2CF7bAD74AaDabF2BA69648EE153E03a6685`. The portal itself now holds 0 ETH, so check the lockbox for bridge liquidity. L1CrossDomainMessenger 2.13.0 reserves 135k gas for the relay, and a relay that fails now reverts finalization (`OptimismPortal_L1CDMCallFailed`) instead of marking the message failed. Deposits and the `scripts/bridge` withdrawals (L2ToL1MessagePasser) work as before. Upgrade tooling: op-deployer v0.9.0, `scripts/opu-u21-upgrade-sepolia.sh` (already run, no further live use).
```

Output-root / trust-model notes: [`tasks/spike-phase-5-proposer.md`](tasks/spike-phase-5-proposer.md) (US-055). Operator switch details: [`proposer/README.md`](proposer/README.md).

### Tracked dependency advisories (Go modules + frontend vendors)

Last refresh: **2026-12-31** (`ws` only; the rest 2026-12-03) (Go modules: `klauspost/compress` v1.20.3; `x/crypto` v0.58.1-0.20261009181718-2f1f834330b2; `otel` v1.47.0 (DEP-2, #308); `pion/dtls` v3.1.14 in `derivation/` (CVE-2026-135389, CVE-2026-135390; was v3.1.13, DEP-1, #307); `ws` 8.23.4 override in `scripts/bridge/` (CVE-2026-162252, CVE-2026-162253, GHSA-8862-65x6-997w, GHSA-25qv-j4h4-x525; was 8.23.0, CVE-2026-140009); stdlib 1.26.11, pion/stun v3.1.7, gorilla/websocket v1.5.3). Expected `govulncheck` baseline: one called finding per module, GO-2026-6278 (accepted, D-0177). Frontend vendors last checked 2026-08-04 (H2). Reproduce: `govulncheck ./…` in `batcher/`, `proposer/`, `derivation/`; `(cd scripts/bridge && npm ci && npm audit)`; compare `sha256sum dapp/vendor/ethers-*.min.js viewer/vendor/ethers-*.min.js blocks/vendor/ethers-*.min.js`.

| Advisory | Module | Status | Notes |
|---|---|---|---|
| [GO-2026-6278](https://pkg.go.dev/vuln/GO-2026-6278) | `github.com/gorilla/websocket` (via `go-ethereum`) | **Tracked — accepted at v1.5.3 (D-0177, 2026-11-30)** | Weak PRNG for the frame mask key. The advisory's fixed version is the unreleased pseudo-version `v1.5.4-0.20240701034025-d67f41855da4`; v1.5.3 is the newest tag. `govulncheck` reports it as called in all three modules. Not pinned: the fix commit is 14 unreleased commits past v1.5.3 with behaviour changes, and these tools dial loopback or HTTPS endpoints. Revisit when upstream tags a release containing `d67f418`. |
| [GO-2026-5932](https://pkg.go.dev/vuln/GO-2026-5932) | `golang.org/x/crypto` (via `go-ethereum`) | **Fixed — no longer tracked** | Fixed by pinning `golang.org/x/crypto v0.58.1-0.20261009181718-2f1f834330b2` in `batcher/`, `proposer/`, and `derivation/`. That pin is an untagged pseudo-version because no `v0.58.1` tag exists (`v0.58.1` and `v0.59.0` 404 on proxy.golang.org); `v0.58.0` still contains `openpgp`, so it does not close the finding. The selected module tree has no `openpgp/` directory. None of the three modules import `openpgp`. Do not retarget this pin to `v0.58.0` or a nonexistent `v0.58.1` tag. If OpenPGP is ever required, use [`ProtonMail/go-crypto`](https://github.com/ProtonMail/go-crypto). |

**2026-12-11 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | Go stdlib (module `go` line + CI `setup-go`) | 1.26.11 → **1.26.12** | [CVE-2026-97048](https://pkg.go.dev/vuln/GO-2026-7037) (GO-2026-7037, not called) — excessive allocations in media type parsing in `net/http`. Called on go1.26.11 in all three modules, found in `net/http@go1.26.11` and fixed in `net/http@go1.26.12`: [CVE-2026-97053](https://pkg.go.dev/vuln/GO-2026-7049) (GO-2026-7049) HTTPS proxy HTTP/2 connection pooled under the target authority; [CVE-2026-97044](https://pkg.go.dev/vuln/GO-2026-7051) (GO-2026-7051) excessive CPU in IDNA processing; [CVE-2026-97047](https://pkg.go.dev/vuln/GO-2026-7052) (GO-2026-7052) excessive CPU in ReverseProxy trailer forwarding. The same go1.26.11 scans also reported one other uncalled stdlib finding, [CVE-2026-97049](https://pkg.go.dev/vuln/GO-2026-7039) (GO-2026-7039). govulncheck on go1.26.11 reports "Your code is affected by 3" in each module; on go1.26.12 it reports "No vulnerabilities found." in all three. `build-prestate.yml` stays on 1.26.7 (D-0153). |

**2026-11-12 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | Go stdlib (module `go` line + CI `setup-go`) | 1.26.10 → **1.26.11** | [CVE-2026-97054](https://pkg.go.dev/vuln/GO-2026-6859) (GO-2026-6859) — `net/http` HTTP/1 server crash: `MaxBytesReader` sets `Connection: close` without synchronization. govulncheck on go1.26.10 reports it called in `batcher/`; clean on go1.26.11 in all three. `build-prestate.yml` stays on 1.26.7 (D-0153). |

**2026-11-06 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | `github.com/klauspost/compress` | v1.18.7 → **v1.20.3** | [GHSA-fpmh-frq8-7rj8](https://pkg.go.dev/vuln/GO-2026-6865) (GO-2026-6865) — `compress/zstd` panic on a crafted two-block frame, fixed in v1.20.2 (latest v1.20.3 taken). Not reachable: `go list -deps -test` shows no `klauspost/compress/zstd`, `huff0`, or `fse`. |
| `batcher/` `proposer/` `derivation/` | `golang.org/x/crypto` | v0.56.0 → **v0.58.1-0.20261009181718-2f1f834330b2** | [GO-2026-5932](https://pkg.go.dev/vuln/GO-2026-5932) — removes `x/crypto/openpgp`. Untagged pseudo-version: no `v0.58.1` tag exists; `v0.58.0` still contains `openpgp`. Not reachable before the bump. |
| `batcher/` `proposer/` `derivation/` | `golang.org/x/sys` | v0.47.0 → **v0.49.0** | tidy transitive via the `x/crypto` pseudo-version |
| `derivation/` | `golang.org/x/sync` | v0.22.0 → **v0.24.0** | tidy transitive (`derivation/go.mod`) |
| `batcher/` `proposer/` `derivation/` | `golang.org/x/text` | v0.41.0 → **v0.43.0** | tidy transitive (`go.sum` in all three; `derivation/go.mod` only) |
| `derivation/` | `golang.org/x/net` | v0.57.0 → **v0.60.0** | tidy transitive (`derivation/go.sum` only) |

**2026-10-21 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | `go.opentelemetry.io/otel` (+ `/metric`, `/sdk`, `/trace`) | v1.44.0 → **v1.45.0** | [CVE-2026-81870](https://pkg.go.dev/vuln/GO-2026-6505) (GO-2026-6505) — exporter config logging may leak endpoint URLs; not reachable (no otlptrace/zipkin exporter; otel/sdk only via go-ethereum rpc tests). `derivation/go.mod` has no `otel/sdk` require; the module graph selects v1.45.0. |
| `batcher/` `proposer/` `derivation/` | `github.com/go-logr/logr` | v1.4.3 → **v1.4.4** | tidy transitive via otel v1.45.0. |

**2026-10-20 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | `golang.org/x/crypto` | v0.55.0 → **v0.56.0** | [CVE-2026-56855](https://pkg.go.dev/vuln/GO-2026-6355) (GO-2026-6355) — `x/crypto/ssh` denial of service: crafted channel messages deadlock an established connection (CWE-770). Not reachable: `go list -deps` shows no `golang.org/x/crypto/ssh` (scanners flag the module pin). `go mod tidy` moved only this pin and its `go.sum` lines. |
| `batcher/` `proposer/` `derivation/` | Go stdlib (module `go` line + CI `setup-go`) | 1.26.7 → **1.26.10** | [GO-2026-6809](https://pkg.go.dev/vuln/GO-2026-6809) `crypto/x509`; [GO-2026-6617](https://pkg.go.dev/vuln/GO-2026-6617), [GO-2026-6613](https://pkg.go.dev/vuln/GO-2026-6613), [GO-2026-6612](https://pkg.go.dev/vuln/GO-2026-6612), [GO-2026-6611](https://pkg.go.dev/vuln/GO-2026-6611), [GO-2026-6610](https://pkg.go.dev/vuln/GO-2026-6610), [GO-2026-6605](https://pkg.go.dev/vuln/GO-2026-6605), [GO-2026-6603](https://pkg.go.dev/vuln/GO-2026-6603) `net/http`; [GO-2026-6608](https://pkg.go.dev/vuln/GO-2026-6608) `net/textproto`; [GO-2026-6607](https://pkg.go.dev/vuln/GO-2026-6607) `crypto/tls`. All fixed in go1.26.10. |
| `batcher/` `proposer/` `derivation/` | `github.com/gorilla/websocket` | v1.4.2 → **v1.5.3** | [GHSA-w67g-5rqw-f597](https://pkg.go.dev/vuln/GO-2026-6278) (GO-2026-6278) — math/rand used for frame mask keys; required directly because go-ethereum (v1.17.5 and latest v1.17.8) still pins v1.4.2. |

**2026-08-31 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | `golang.org/x/crypto` | v0.54.0 → **v0.55.0** | [CVE-2026-56854](https://pkg.go.dev/vuln/GO-2026-56854) — x/crypto/ssh auth bypass (CRITICAL; Trivy gate) |
| `batcher/` `proposer/` `derivation/` | `golang.org/x/text` | v0.40.0 → **v0.41.0** | tidy transitive via `x/crypto` v0.55.0 (`go.sum`; `derivation/go.mod`) |
| `derivation/` | `golang.org/x/net` | v0.56.0 → **v0.57.0** | tidy transitive via `x/crypto` v0.55.0 (`go.sum` only) |

**2026-08-21 bumps:**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` `proposer/` `derivation/` | Go stdlib (module `go` line + CI `setup-go`) | 1.26.5 → **1.26.7** | [CVE-2026-39821](https://pkg.go.dev/vuln/GO-2026-5026) (fixed in 1.26.6; take latest 1.26 patch) |
| `batcher/` `proposer/` `derivation/` | `github.com/pion/stun/v3` | v3.1.2 → **v3.1.7** | [CVE-2026-54909](https://pkg.go.dev/vuln/GO-2026-6163) — XOR-MAPPED-ADDRESS parse panic (fixed in 3.1.5; take latest 3.1 patch) |
| `batcher/` `proposer/` `derivation/` | `github.com/pion/dtls/v3` | v3.1.4 → **v3.1.5** | companion bump via stun 3.1.7 |

**H2 bumps (2026-08-04):**

| Area | Dependency | From → To | Advisory / reason |
|---|---|---|---|
| `batcher/` | `github.com/klauspost/compress` | v1.17.11 → v1.18.7 | [GO-2026-5841](https://pkg.go.dev/vuln/GO-2026-5841) — aligned with `derivation/` |
| `batcher/` | `github.com/pion/dtls/v3` | v3.1.2 → v3.1.4 | CVE-2026-54908 — aligned with `derivation/` |
| `proposer/` | `github.com/klauspost/compress` | v1.17.11 → v1.18.7 | GO-2026-5841 — aligned with `derivation/` |
| `proposer/` | `github.com/pion/dtls/v3` | v3.1.2 → v3.1.4 | CVE-2026-54908 — aligned with `derivation/` |
| `derivation/` | *(no change)* | compress v1.18.7, dtls v3.1.4 already current | — |
| `scripts/bridge` | `viem` / `ws` | unchanged | `npm audit`: 0 vulnerabilities |
| vendored ethers | npm `ethers` | 6.13.5 → **6.13.7** (latest 6.13.x patch; 6.17.0 is latest 6.x minor — not taken) | three copies byte-identical; see `dapp/vendor/README.md` |
| `contracts/` | `forge-std` | v1.16.2 (pinned) | matches upstream latest tag; no advisory — report only |

Reproduce:

```bash
# baseline
cast nonce "$BATCHER_ADDRESS" --rpc-url "$L1_RPC_URL"
cast rpc optimism_syncStatus --rpc-url "$L2_NODE_RPC_URL" | jq '{unsafe:.unsafe_l2.number, safe:.safe_l2.number}'

# stop only the batcher
kill "$(cat "$DATA_DIR/pids/op-batcher.pid")" && rm -f "$DATA_DIR/pids/op-batcher.pid"
# wait ~5 minutes; watch nonce stay flat while unsafe L2 rises and safe L2 stalls

# restart
./scripts/05-start-batcher.sh
# watch nonce rise again and safe head catch up; log: "Publishing transaction" / "Channel closed"
```

Inspect batcher activity anytime:

```bash
cast nonce 0x70997970C51812dc3A010C7d01b50e0d17dc79C8 --rpc-url http://127.0.0.1:8545
# rising nonce ⇒ batch txs submitted
```

## Proposer trust model (US-006)

On this solo learning chain the proposer key is trusted: whatever output root it posts to the DisputeGameFactory is what L1 will treat as the L2 tip for withdrawals. There is no independent challenger watching for lies (that is Phase 7 / fault proofs). Fault proofs would let anyone dispute a bad root inside a challenge window instead of trusting a single proposer key.

Read games / factory (addresses in `deployments/deployments.json`):

```bash
FACTORY=$(jq -r .DisputeGameFactoryProxy deployments/deployments.json)
cast call "$FACTORY" "gameCount()(uint256)" --rpc-url http://127.0.0.1:8545
```

On Anvil, L2 finality never advances the way it does on a real L1, so the proposer is started with `--allow-non-finalized` and proposes against the **safe** head (after batches land) rather than waiting for finalized.
## Chain inspection without Blockscout (US-007)

```bash
# Tip
cast block-number --rpc-url http://127.0.0.1:9545

# Recent block
cast block latest --rpc-url http://127.0.0.1:9545

# Tx by hash
cast tx <TX_HASH> --rpc-url http://127.0.0.1:9545
cast receipt <TX_HASH> --rpc-url http://127.0.0.1:9545

# Contract read
cast call <ADDR> "count()(uint256)" --rpc-url http://127.0.0.1:9545

# Balance
cast balance 0x9965507D1a55bcC2695C58ba16FB37d819B0A4dc --rpc-url http://127.0.0.1:9545
```

Blockscout / other containerized explorers, and hosted SaaS explorers (e.g. Ethernal), are **explicitly deferred** on this host to a **much later** stage (after Phase 8 learning goals, or when a non-loopback RPC is deliberately allowed). Phase 1c’s **pipeline viewer** is the ops dashboard; Phase 6 adds a simple Blockchair-style **block viewer** (latest blocks → block detail) — still not a full explorer.

## Pipeline viewer (Phase 1c / 1d / Sepolia)

Ops dashboard for the sequencer → batcher → proposer path. Client-side polls only (no indexer).

```bash
# Phase 1 (local Anvil L1 + L2 901)
./scripts/serve-viewer.sh   # regenerates viewer/config.js + .csp-header, then http://127.0.0.1:8081/
./scripts/demo-live.sh --local   # health checks + talk track + open guestbook/viewer

# Phase 2 Sepolia (remote L1 + local L2 852) — stack must already be up via start-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/serve-viewer.sh
FORTEL2_ENV=.env.sepolia ./scripts/demo-live.sh --sepolia
FORTEL2_ENV=.env.sepolia ./scripts/demo-checklist.sh   # or --sepolia
python3 scripts/pipeline-snapshot.py -o /tmp/fortel2-health.json  # one-shot JSON mini-viewer
```

`refresh_health.sh` writes the same schema to `data/pipeline-health.json`. The `batcher` object keeps `post_count`, `last_hash`, `last_age_sec`, and `cadence_sec` with their original types and null semantics, and adds `verdict`: **`healthy`** when the L1 scan (default **60** Sepolia blocks, ~12 min / ≥2 batch cycles at the measured 360 s cadence) found at least one inbox post, or **`no-posts`** when that window is empty. Downstream consumers should read `verdict` rather than inventing thresholds from the raw counts (D-0141). The `proposer` object keeps `factory`, `game_count`, and `latest` (with `index` / `game_type` / `timestamp` / `age_sec` / `proxy`) unchanged, and adds `interval_sec` (the configured `SEPOLIA_PROPOSER_INTERVAL`, parsed to seconds) and `verdict`: **`healthy`** when the latest game's age — excluding any time inside the nightly dev-sleep window (the installed launchd sleep and wake jobs; checked-in schedule 23:45–00:15 PT; an absent plist pair is an assumed default, not a measurement — `devSleep.source` in this JSON), however many such windows it spans — is within the configured interval plus a 2 h grace; **`overdue`** past that threshold; or **`unknown`** when `game_count` is 0, the latest game's details are unavailable, the configured interval could not be parsed, or the L1 read itself failed (timeout, JSON-RPC error, malformed `gameAtIndex` reply) — `unknown` is never collapsed into `healthy`, and a failed read never leaves the `proposer` object `null` either (D-0142, D-0143).

Stopping the viewer (Ctrl-C) does **not** stop the chain. Config is built from the active env + `deployments.json` + `rollup.json`. `viewer/config.js` and `viewer/.csp-header` are **gitignored** (Sepolia `config.js` embeds your L1 RPC URL). Use `./scripts/serve-viewer.sh` so the CSP header allows the L1 origin without committing it into `index.html`. Typography (Inter/JetBrains Mono, per `DESIGN.md`) is **vendored** under `viewer/fonts/` — no Google Fonts CDN at runtime.

| Panel | RPCs | What it shows |
|---|---|---|
| **Sequencer** | op-node `optimism_syncStatus`, L2 blocks | Unsafe / safe / finalized heads, lag, recent block interval |
| **Batcher** | L1 recent blocks | Posts from `BATCHER_ADDRESS` → batch inbox (last hash, age, cadence) |
| **Proposer** | L1 DisputeGameFactory | `gameCount`, latest game proxy / age / type |
| **Aggregate** | L2 recent blocks + `txpool_status` | Empty vs non-empty, tx/min, **mempool** pending/queued |

Below the panels, **Recent L2 transactions** lists the latest 10 L2 txs (newest first), walking past empty blocks and the per-block L1 attributes deposit up to 128 back from the tip. User deposits and guestbook writes still count. Each hash opens `https://settlementos-explorer-ihgo.onrender.com/fortel2-sepolia/tx/{hash}` in a new tab. The prefix defaults in the page (`EXPLORER_TX_URL_PREFIX` overrides it; no config regen required).

**Mempool vs heads:** Sequencer unsafe/safe is what already landed (or is safe via L1). Aggregate mempool is txs still waiting in op-geth — useful right after MetaMask submit, before the next L2 block. Not a full mempool dump or tx search.

Refresh cadence defaults to **5s** locally and **15s** on Sepolia (override with `VIEWER_REFRESH_MS`). Local Sepolia mode (`:8081`) uses a **12-block** incremental L1 scan so Batcher/Proposer do not re-fetch dozens of full blocks every tick (operator QuickNode budget). The public build uses a **36-block** L1 scan so the batcher panel covers one ~25-block posting interval on free publicnode. Panel RPC failures surface as plain status text — panels do not silently go stale.

Guestbook (`:8080`) is the demo write path; the pipeline viewer (`:8081`) is the ops/learning surface. Neither is an address/tx search explorer — see the **block viewer** (`:8082`) below for latest-blocks browsing. Blockscout stays much later.

### Public read-only pipeline viewer

A static copy of this dashboard for hosting (Render static site). It talks only to the two D-0047 public L2 read gateways and a public Sepolia L1 RPC — never to loopback, never to the operator QuickNode URL. Local `./scripts/serve-viewer.sh` on `:8081` is unchanged.

**Known degradations (D-0047 — no extra public RPC):** mempool is `n/a` (gateways reject `txpool_status`); sequencer heads come from `eth_getBlockByNumber` tags, not `optimism_syncStatus`. Unsafe tip is the sequencer gateway’s `latest`; safe/finalized are replica tags (~3 min lag). During the nightly **23:45–00:15** `America/Los_Angeles` window the sequencer gateway is down — the Sequencer panel labels the tip unavailable; other panels keep updating. Poll interval is **≥30 s**. Batcher L1 scan is **36 blocks** (covers one ~25-block posting interval); local `:8081` stays at 12.

**Build** (committed constants only; does not read `.env.sepolia` or `viewer/config.js`):

```bash
./scripts/build-public-viewer.sh   # writes viewer/public/
```

**Render static site** (operator, after merge):

1. New Static Site from this repo (default `*.onrender.com` is fine).
2. Build command: `./scripts/build-public-viewer.sh`
3. Publish directory: `viewer/public`
4. Dashboard → **Headers** → add `Content-Security-Policy` with the exact value in [`viewer/public.csp`](viewer/public.csp) (also copied to `viewer/public/Content-Security-Policy.txt` by the build).

Do **not** point Render at `viewer/`. On the operator’s disk that directory can contain a gitignored `config.js` with the private QuickNode L1 URL.

## Block viewer (Phase 6)

Blockchair-shaped **latest blocks → block detail** UI for the L2. Client-side L2 RPC polls only (no indexer, no search, no address pages). Distinct from the Phase 1c **pipeline viewer** above — that one tracks sequencer/batcher/proposer ops; this one browses block headers and tx rows.

```bash
# Phase 1 (local Anvil L1 + L2 901) — stack must be running
./scripts/serve-blocks.sh   # regenerates blocks/config.js + .csp-header, then http://127.0.0.1:8082/

# Phase 2 Sepolia (remote L1 + local L2 852)
FORTEL2_ENV=.env.sepolia ./scripts/serve-blocks.sh
```

| View | What it shows |
|---|---|
| **Latest blocks** | Recent L2 blocks newest-first: height, short hash, timestamp, tx count; **Load more** for older blocks |
| **Block detail** | `#/block/<number>` or `#/block/<hash>` — header fields + tx rows (hash, from/to, value, type) |

`blocks/config.js` and `blocks/.csp-header` are **gitignored** (regenerated by `gen-blocks-config.sh`). RPC failures surface as plain status text — views do not silently go stale. All chain-derived strings render via `textContent`. Fonts are vendored under `blocks/fonts/` (self-contained; no CDN).

**Not an explorer:** no search, no address/token/NFT pages, no contract verification, no Blockscout. Works against L2 chain **901** (local) and **852** (Sepolia) via the same `FORTEL2_ENV` / generated-config pattern as the pipeline viewer.

## Derivation verifier (Phase 6 / US-061)

Side-by-side **derivation verifier** that reads L1 batch data, derives a bounded L2 window, and checks block hashes against the reference stack. Spike notes: `tasks/spike-phase-6-derivation.md`. Full spec: `tasks/prd-phase-6-derivation.md`. Module README: `derivation/README.md`.

```bash
# Reference stack must be running (local 901 default)
./scripts/derivation-check.sh

# Optional overrides
./scripts/derivation-check.sh --start-l2 1 --end-l2 20
./scripts/derivation-check.sh --channel-tx 0x64fa2834…   # single L1 batcher tx

# Mid-chain window (blocks 60–80) — requires anchor datadir copy (R2)
./scripts/stop-all.sh
./scripts/derivation-check.sh --make-anchor          # copy while stack stopped
./scripts/start-all.sh
./scripts/derivation-check.sh --start-l2 60 --end-l2 80

# Sepolia 852 — 50 blocks ending at reference safe_l2 (operator-run; needs anchor)
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/derivation-check.sh --sepolia --make-anchor
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/derivation-check.sh --sepolia
```

### Window anchoring (R2 / mid-chain windows)

Sealing block **N** needs EL state at **N−1**. Genesis replay (blocks 1–20) initializes a fresh sealing EL from `genesis.json`. Mid-chain windows copy the reference datadir **while the stack is stopped**, start the sealing EL from that copy, roll it back with `debug_setHead` to block `start−1`, then seal forward. The copy step refuses to run if the reference RPC responds or `geth/LOCK` is present — a live copy is corrupt.

| Path | Role |
|---|---|
| `$DATA_DIR/l2/op-geth` | Reference EL (read-only at verify time) |
| `$DATA_DIR/l2/derivation-anchor-op-geth` | Stopped-stack copy for mid-chain anchoring (gitignored) |
| `$DATA_DIR/l2/derivation-op-geth` | Fresh genesis sealing EL (blocks 1–20 only) |

Batch numbering uses L2 timestamps: `(batch.timestamp − genesis.l2_time) / block_time`. L1 inbox scan bound derives from the anchor block's L1 origin minus `DERIVATION_L1_LOOKBACK` (default 300). Unbounded genesis L1 scans are refused when L1 tip exceeds ~1M blocks unless `--scan-from-genesis` is passed.

| Outcome | What you see |
|---|---|
| **PASS** | Per-block `derived=… expected=… OK` for every block in the window; `derivation-check: PASS`; exit 0 |
| **FAIL** | First mismatch logs `derived` vs `expected` hash; exit 1 |

The runbook starts a **separate** loopback `op-geth` for Engine API block sealing (`$DATA_DIR/l2/derivation-op-geth` for genesis replay, or `$DATA_DIR/l2/derivation-anchor-op-geth` for mid-chain windows; ports `:19645`/`:19651`). The live reference `op-geth` / `op-node` stay **read-only** — never send `engine_*` or `debug_setHead` to them (only to the copy). **Kill switch:** simply don't run `derivation-check.sh`; stock derivation is unchanged.

### Sequencer stub (US-062)

Minimal **block-building** learning stub (`derivation/cmd/sequencer-stub`) that seals ≥10 consecutive empty L2 blocks on a **second** isolated `op-geth` via the Engine API (`forkchoiceUpdatedV3` → `getPayloadV4`/`V3` → `newPayloadV4`/`V3`). Equivalent to driving the EL as `--l2.enginekind=geth`. Empty user-tx sets are intentional (tx-pool parity is out of scope). Follow-validation re-runs US-061 `BuildPayloadAttributes` and checks L1-info deposit bytes + parent links (D-T6-2).

```bash
# Reference stack should be up (L1 RPC + rollup.json); stub never touches reference Engine API
./scripts/sequencer-stub-demo.sh              # default --blocks 10
./scripts/sequencer-stub-demo.sh --blocks 12
```

| Isolation | Value |
|---|---|
| Datadir | `$DATA_DIR/l2/sequencer-stub-op-geth` |
| HTTP / auth / P2P | `:19745` / `:19751` / `:30324` (distinct from derivation-check) |
| JWT | `$DATA_DIR/jwt/sequencer-stub-jwt.txt` |

**Kill switch:** stop the demo (EXIT trap kills the stub EL) and `rm -rf "$DATA_DIR/l2/sequencer-stub-op-geth"`. The reference sequencer is **never displaced**, so “revert to stock op-node” is a no-op by construction. The demo prints a before/after reference-tip proof (historical block hash unchanged). Default L1 origin is `rollup.json` `genesis.l1` (not L1 tip); follow-validation also checks the sequencing-window timestamp invariant (R3).

## Phase 2 funding gate (Phase 1d / US-016)

Do **not** start Sepolia cutover until keys and balances are ready. **Base Sepolia ≠ Ethereum Sepolia** — L2 testnet balances cannot pay L1 Sepolia deploy or batcher gas.

| Floor | Meaning |
|---|---|
| **≥ ~0.5 ETH** Sepolia | Enough to attempt a disposable L1 contract deploy |
| **~1.0 ETH** Sepolia | Recommended before running batcher + proposer for any sustained period |

**Status:** Harvest wallet `0x5128889F20Ec13e0Be38b2BeBC568594159B652d` holds **~1.2 ETH** on Ethereum Sepolia (US-016 floor met). It is **harvest-only** — generate fresh role keys offline and fund them from this address in Phase **2b**.

**Keys (never Foundry defaults, never in this repo):**

```bash
# Outside the ForteL2 tree — private key goes in a password manager only
cast wallet new   # repeat for admin, batcher, proposer, sequencer, challenger
```

Fund **Ethereum Sepolia** (chain **11155111**) on the harvest wallet, then transfer to the Phase 2 deployer/batcher/proposer addresses when cutover starts. Never paste private keys into agent chats or commit them.

**Faucets (Ethereum Sepolia only — amounts and gates change):**

| Faucet | Notes |
|---|---|
| [Alchemy](https://www.alchemy.com/faucets/ethereum-sepolia) | Often ~0.5/day; free account; may require ~0.001 mainnet ETH |
| [Google Cloud Web3](https://cloud.google.com/application/web3/faucet) | Google login; good second source |
| [QuickNode](https://faucet.quicknode.com/ethereum/sepolia) | Backup; Infura’s UI may redirect here |
| Sepolia PoW faucet | Browser mining; slower; useful if mainnet-ETH gates block you |

Operator tip: keep harvesting toward **~1.0 ETH** before Phase 2; **~0.5 ETH** is only enough to attempt a disposable deploy.

## Phase 2b — Disposable Sepolia deploy (US-023)

**Prerequisite:** Phase 2a `.env.sepolia` filled offline. Fund **ADMIN** from harvest before apply (≥ ~0.70 ETH). BATCHER/PROPOSER (≥ ~0.15 each) can wait until Phase 2c.

```bash
# Balances + cast send examples (no broadcast/keys). Exit 1 if BATCHER/PROPOSER show NEED
# (ADMIN/HARVEST floors are advisory; deploy script gates ADMIN itself).
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-fund-check.sh

# After ADMIN shows OK — spends Sepolia ETH; writes deployments/sepolia/ only
FORTEL2_ENV=.env.sepolia ./scripts/02-deploy-contracts-sepolia.sh
```

| Artifact | Path |
|---|---|
| op-deployer workdir | `deployments/sepolia/.deployer/` (gitignored) |
| L1 proxies | `deployments/sepolia/deployments.json` |
| Spend note | `deployments/sepolia/deploy-spend.txt` |

Intent uses `fundDevAccounts = false`, L2 chain **852**, learning-short portal delays (`faultGameClockExtension=5`, `faultGameMaxClockDuration=10`). The 2026-07-22 apply left `preimageOracleChallengePeriod` at op-deployer’s **86400** (not written into intent), so those clocks cannot `create()` a game — Phase 7 chooses all six knobs together and `02-deploy-contracts-sepolia.sh` now writes + validates the sixth. Resume keeps `state.json` but always rewrites `intent.toml` from current `.env.sepolia` (roles / fault-game delays) before apply. Phase 1 Anvil `deployments/` tree is never written. 2b was **designed** disposable (`FORCE_SEPOLIA_REDEPLOY=1` wipes then re-applies) — but the 2026-07-22 apply is now **pinned through Phase 6**. Do not redeploy: Phases 4–6 rebuild clients against these unchanged contracts, and the accumulating L1 batch history is Phase 6 derivation test data. Next redeploy = **Phase 7 entry gate** (new fault-game immutables; see Network reset procedure).

**Live Sepolia proxies (Phase 2b apply, 2026-07-22 cutover):** see `deployments/sepolia/deployments.json`. Portal `0xb4679b1c…08c624`, bridge `0x7ec222d9…85089f8`, DisputeGameFactory `0xba1fda6b…e49eed`. Prior Sepolia deploy is abandoned (that one was disposable). **This deployment is pinned through Phase 6** — redeployment is deferred to the Phase 7 gate.

## Phase 2c — Sepolia-backed L2 dry-run (US-024)

Runs the OP Stack L2 against **Ethereum Sepolia** L1. No Anvil. Runtime data lives in `DATA_DIR` from `.env.sepolia` (e.g. `~/src/fortel2/data-sepolia`) so Phase 1 `data/` is never touched. **Stop Phase 1 first** — default L2 ports are shared.

```bash
./scripts/stop-all.sh   # free :9545 if local Anvil stack was up

FORTEL2_ENV=.env.sepolia ./scripts/sepolia-fund-check.sh
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/status.sh

# Wait until L2 tip advances, then:
cast nonce $BATCHER_ADDRESS --rpc-url "$L1_RPC_URL"   # should rise after a batch
FORTEL2_ENV=.env.sepolia ./scripts/deposit-eth-sepolia.sh   # default 0.01 ETH
# First deposit after a cold start may take several minutes while L1 origin catches up
# (default poll 600s). L1 tx: check Sepolia explorer; L2 balance confirms inclusion.

FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
# Optional wipe of Sepolia runtime only (not Phase 1):
# FORTEL2_ENV=.env.sepolia ./scripts/reset-sepolia.sh
```

| Script | Role |
|---|---|
| `start-all-sepolia.sh` | Sequencer + **write RPC filter** + batcher + proposer (calldata DA, beacon ignored) + **op-challenger** (and **l1-batch-proxy** first when `CHALLENGER_L1_RPC_URL` is set) unless `SEPOLIA_START_CHALLENGER=0` (D-0145; the operator's current setting, D-0132). Challenger-class start failures degrade: core stays up, error on stderr. |
| `stop-all-sepolia.sh` | Stops Sepolia services in dependency order and reports elapsed time. If a stop fails, check PID ownership and log redirection before retrying. See [D-0186](tasks/decisions.md#d-0186--give-managed-services-time-to-stop-and-confirm-exit-before-cleanup). |
| `07-start-rpc-filter-sepolia.sh` | Start the eth/net/web3 allowlist proxy alone (upstream must already be up) |
| `deposit-eth-sepolia.sh` | L1→L2 via Sepolia `deployments.json` |
| `reset-sepolia.sh` | Wipes `data-sepolia` only |
| `l1-provider-preflight.sh` | D-0123 L1 provider gate: chain id, genesis header, historical receipts, header integrity, rpckind pairing, cost arithmetic. URL from env or prompt, never argv. |

**Stock batcher throttle (`FORTEL2_EL`):** `05-start-batcher-sepolia.sh` passes `--throttle.unsafe-da-bytes-lower-threshold=0` only when `FORTEL2_EL=reth`. op-reth has no `miner_setMaxDASize`; without that flag the stock batcher exits on attach. `FORTEL2_EL=geth` keeps the stock default (unsafe-DA backpressure on) — that selector is the local-901 / leftover path, **not** a Sepolia or Render rollback. Do **not** leave `OP_BATCHER_THROTTLE_UNSAFE_DA_BYTES_LOWER_THRESHOLD=0` in `.env.sepolia`. Stock op-batcher reads that env on every start. The start script unsets it and uses the CLI flag only for reth.

### Write RPC filter (T5-D1 — eth/net/web3 allowlist)

The EL cannot run a second HTTP listener, so the narrow write surface is a **loopback JSON-RPC proxy** (`scripts/rpc-method-filter.py`), not a second EL.

| Port | Process | Surface | Who uses it |
|---|---|---|---|
| **9545** (`L2_EL_HTTP_PORT` / `L2_RPC_URL`) | op-reth (live EL) | `eth,net,web3,debug,txpool` — no `admin`/`miner` namespace on reth (`miner_setMaxDASize` absent → batcher throttle-off under reth, #201) | Operator tooling on the mini |
| **9555** (`L2_WRITE_RPC_PORT`) | `l2-rpc-filter` | Explicit eth/net/web3 **method allowlist** only | `cloudflared` origin (dashboard-managed system LaunchDaemon). Never publish `:9545`. |

**Availability:** the sequencer (and therefore this filter’s upstream) is stopped nightly **23:45–00:15** `America/Los_Angeles` (D-0026). There is no uptime commitment.

**What breaking looks like from the consumer side** — 403 vs 502 vs refused vs stale, and why a 502 through a healthy tunnel is the confusing case: [`tasks/coordination-settlementos.md`](tasks/coordination-settlementos.md) → "What failure looks like on this path". `cloudflared` runs as a system LaunchDaemon and starts at boot without a login, while the ForteL2 stack runs as user LaunchAgents (D7) — so after an unattended reboot the tunnel is up and the origin is dark, which reads as **502**, not as a connection refusal. Check `:9555` on the mini before touching Cloudflare.

**Log and block polling.** The write filter rejects `eth_newFilter`, `eth_newBlockFilter`, `eth_getFilterChanges`, `eth_getFilterLogs` and `eth_uninstallFilter` with `-32601`. The pending-transaction filter remains disabled. Poll `eth_blockNumber` and query bounded block ranges with `eth_getLogs`. Migrate clients before restarting the filter.

**Request IDs and writes.** Include an `id` on every call, especially `eth_sendRawTransaction`. Calls without an `id` are dropped without forwarding or replying, even within batches. A notification-only POST returns HTTP 200 with an empty body. Explicit `"id": null` still receives a response.

**Limits.** Request bodies are capped at 1 MiB. The filter closes the connection if the body takes more than 15 s to arrive. Idle keep-alive is 120 s. A batch may contain up to 100 items, including notifications and denials. Larger batches return HTTP 200 with one `-32600` error and a null id. Nothing is forwarded.

Up to 12 POSTs can forward to the EL at once (`L2_RPC_FILTER_MAX_INFLIGHT`, integer ≥ 1). Local answers need no slot. Up to 64 more POSTs can wait for 5 s. If the queue is full or the wait expires, the filter returns HTTP 503 with `Retry-After: 1` and `-32000 filter busy; request not forwarded`.

The 30 s deadline starts once the filter has read the body and includes the wait and all forwards. Mixed batches run serially and keep completed results. A timeout gives the in-flight call `-32000 upstream timeout; execution unknown` and unsent calls `-32000 not executed: request deadline exceeded`. The filter never retries.

Replies are capped at 8 MiB, including mixed batches. Upstream timeouts, oversized replies and short declared bodies return HTTP 502 with `-32000` (the first failing status wins in a mixed batch). Split large reads. Submit writes separately and check the transaction hash before retrying an uncertain write.

**Component versions (`fortel2_versions`, VER-1, D-0179):** the filter answers the read-only method `fortel2_versions` itself. The method is not on the allowlist and is never forwarded to the EL. The answer is built at request time from the records in `$DATA_DIR/versions/{op-reth,op-node,op-batcher,op-proposer}.json`: `{"schema": 1, "components": {...}}`, each component `{version, raw, started_at}` or `null` when there is no record.

- A record is written only when a Sepolia start script actually launches that process. Re-running a start script while the pid is alive does not rewrite the record. `05-start-batcher-sepolia.sh` does rewrite it, because it stops the batcher first.
- A filter that was already running before VER-1 must be restarted to load the method (`07-start-rpc-filter-sepolia.sh` after stopping it, or the nightly sleep/wake).
- Public path: `https://fortel2-sequencer-rpc.onrender.com` forwards the method to this filter. The replica door `https://fortel2-replica-rpc.onrender.com` rejects it (`-32601 method not allowed: fortel2_versions`); its `/status` page reads the sequencer door.

```bash
curl -s http://127.0.0.1:9555 -H 'content-type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"fortel2_versions","params":[]}'
```

```bash
# Started automatically by start-all-sepolia.sh after the sequencer is up.
# Standalone (sequencer already running):
FORTEL2_ENV=.env.sepolia ./scripts/07-start-rpc-filter-sepolia.sh

# Smoke the filter (allowed):
cast block-number --rpc-url http://127.0.0.1:9555
cast chain-id --rpc-url http://127.0.0.1:9555

# Disallowed methods return JSON-RPC errors on :9555 but still work on :9545.
# Stop with the rest of the Sepolia stack:
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
```

Do **not** point `cloudflared` at `:9545`. Access is proven (D-0035). Still do **not** publish the write URL in `deployments/rail-interface.json` — other clients would hit Access with no headers.

### Authenticated Cloudflare tunnel (T5 step 3 — D-0034 / D-0035)

Live path (2026-08-12) is a **dashboard-managed** Cloudflare tunnel running as a system LaunchDaemon (`/Library/LaunchDaemons/com.cloudflare.cloudflared.plist`). **Do not run a user LaunchAgent `cloudflared` while the dashboard connector is Healthy** — a second process fights the live one. Manual yaml path: `scripts/08-run-cloudflared-write.sh` (only if you retire the dashboard connector).

Nightly sleep/wake stop the sequencer; the tunnel process stays up and the origin goes dark for **23:45–00:15** `America/Los_Angeles` (D-0026). That window is expected, not an outage of the tunnel daemon.

| Item | Value |
|---|---|
| **Tunnel** | `SuperForteL2_mini`, id `64c3a080-44fa-4af6-9591-aba07d849757`, connector `supermini.local` (darwin_arm64), Healthy. |
| **Origin** | `http://127.0.0.1:9555` only (`L2_WRITE_RPC_PORT`). Never `:9545`, never op-node `:9547`. |
| **Hostname** | `https://fortel2-write.ente.ltd` |
| **Access** | App `fortel2-write`, policies `settlementos` and `Dude Write` (both Service Auth, one service token each; D-0146). Unauthenticated → 403. Token → `eth_chainId` `0x354`. |
| **Audience** | `settlementos` Render (`srv-d9tafn3m8hqs73cks7cg`) and the operator's **Dude Test App** server (D-0146). Not the public internet, and never browser code. |
| **`L2_RPC_URL`** | Stays loopback (`http://127.0.0.1:9545`). Do not point it at the tunnel hostname (`lib.sh` loopback asserts). |
| **SOS Render env** | `FORTEL2_SEPOLIA_RPC_URL=https://fortel2-write.ente.ltd` plus `CF_ACCESS_CLIENT_ID` / `CF_ACCESS_CLIENT_SECRET` (operator-held; never git). |
| **Rollback** | Stop the dashboard connector and/or revoke a caller's Access service token (each caller has its own, so revoking one leaves the other working). Sequencer bind and chain state are untouched. |
| **rail-interface** | Write URL **unpublished** (D-0035). Public reads published (D-0045): replica + sequencer-tip. |

**Proven (2026-08-12):** unauthenticated curl → 403 Access HTML; mini token curl → `0x354`; Render Shell with live env → `0x354`.

**Operator dashboard (do not invent a hostname or paste secrets into git/chat/`.env.sepolia.example`):**

1. **Tunnel.** Live: Zero Trust → Networks → Tunnels → `SuperForteL2_mini` (remotely managed). Public hostname service **must** be `http://127.0.0.1:9555`. The yaml path (`cloudflared tunnel login` / `config/cloudflared-write.yml` / `scripts/08-run-cloudflared-write.sh`) is only if you switch off the dashboard connector first.
2. **Access application.** Zero Trust → Access → Applications → `fortel2-write`. Domain `fortel2-write.ente.ltd`. Policies: **Service Auth** `settlementos` and `Dude Write` (D-0146), one service token per caller. Do not use Bypass or Everyone. A new caller is a new token + Service Auth policy + decision record, never a shared token.
3. **Service token.** Held by the operator in Cloudflare + settlementos Render env (`CF-Access-Client-Id` / `CF-Access-Client-Secret`). Never in this repo. Never `VITE_*`.

## Phase 2d — QuickNode L1 RPC (US-025)

Phase **2d is QuickNode-only**. Native Mac mini Sepolia L1 is **Phase 3a** (deferred until after Phases **4–6** unless RPC forces earlier).

**Upgrade (no redeploy, no new keys):**

1. In [QuickNode](https://www.quicknode.com/), create **two** Ethereum Sepolia endpoints — one labeled for the Mac mini, one for the Render replica. Do **not** share one URL/token across both (credits and blast radius).
2. Paste the **Mac** HTTPS URL into local `.env.sepolia` as `L1_RPC_URL=…` (gitignored — do not commit).
3. Paste the **Render** HTTPS URL into fortel2-replica Render secrets as `L1_RPC_URL` (never into this repo).
4. Validate, then bounce the Sepolia L2 stack:

```bash
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-rpc-check.sh
# expects chain id 11155111

FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/status.sh
```

Before naming any L1 provider for a derivation catch-up, run the D-0123 gate and paste its output. The URL comes from `L1_PREFLIGHT_RPC_URL` / `L1_RPC_URL` / a prompt — never argv (`ps` exposes it):

```bash
./scripts/l1-provider-preflight.sh --l1.rpckind=standard --from-l1=<current L1 origin>
```

Optional later: `L1_BEACON_URL` if you leave calldata DA / beacon-ignore (not required for 2d).

**Credit budget (Build ~80M/mo):** Mac Sepolia start scripts default to a slower cadence so a learning stack stays nearer ~2M credits/day. **Render was the main burner** (L1 derivation `eth_getBlockByHash` / `eth_getBlockReceipts`) — do not leave the replica on QuickNode during catch-up without a tight rate limit.

| Knob | Default | Env override |
|---|---|---|
| Batcher poll | `60s` | `SEPOLIA_BATCHER_POLL_INTERVAL` |
| Batcher batch type | `span` (`--batch-type=1`) | `BATCHER_BATCH_TYPE` (`span`/`1` or `singular`/`0`) |
| Batcher max channel duration | `30` L1 blocks (~6 min) | `SEPOLIA_BATCHER_MAX_CHANNEL_DURATION` |
| Batcher txmgr receipt / rebroadcast | `36s` | `SEPOLIA_BATCHER_TXMGR_*_INTERVAL` |
| Proposer interval | `8h` | `SEPOLIA_PROPOSER_INTERVAL` (ignores legacy `PROPOSER_INTERVAL=12s`); D-0133 supersedes D-0074’s `1h` |
| Proposer poll | `120s` | `SEPOLIA_PROPOSER_POLL_INTERVAL` |
| Proposer txmgr receipt / rebroadcast / resubmission | `36s` / `36s` / `72s` | `SEPOLIA_PROPOSER_TXMGR_*` / `SEPOLIA_PROPOSER_RESUBMISSION_TIMEOUT` |
| Mac op-node L1 HTTP poll / rate limit | `12s` / `20` rps | `SEPOLIA_L1_HTTP_POLL_INTERVAL` / `SEPOLIA_L1_RPC_RATE_LIMIT` |
| Mac op-node L1 RPC kind | `standard` | `SEPOLIA_L1_RPC_KIND` selects the receipt method. Keep `standard` on QuickNode (D-0183). |
| Funding-gate second-opinion L1 | PublicNode (one-shot at the pinned block; **not** serving traffic — D-0106) | `SEPOLIA_L1_CORROBORATION_RPC_URL` (explicit same-origin as `L1_RPC_URL` is refused; unset default is `https://ethereum-sepolia-rpc.publicnode.com`, falling back to `https://rpc.sepolia.org` when that origin is also L1) |
| Challenger HTTP poll / min update | `300s` / `300s` | `SEPOLIA_CHALLENGER_HTTP_POLL_INTERVAL` / `SEPOLIA_CHALLENGER_MIN_UPDATE_INTERVAL` (binary defaults `12s` / `0s`; safe vs `FAULT_GAME_MAX_CLOCK_DURATION=7200`) |
| Challenger max concurrency | `1` | `SEPOLIA_CHALLENGER_MAX_CONCURRENCY` (binary default = NumCPU) |
| Challenger game window | binary `672h` (unset) | `SEPOLIA_CHALLENGER_GAME_WINDOW` — do not shrink; bond-claim buffer |
| **Render** op-node poll / rate limit | `24s` / `5` rps | `L1_HTTP_POLL_INTERVAL` / `L1_RPC_RATE_LIMIT` in fortel2-replica |
| **Render** daytime/night schedule | `L1_RPC_SCHEDULE=business` → QuickNode **09:00–17:00** `America/Los_Angeles`, publicnode overnight (in-container router) | Override with `L1_RPC_FORCE=public\|metered` or `L1_USE_PUBLIC_RPC=1` |
| **Render** pin public always | ~~`L1_USE_PUBLIC_RPC=1` / `L1_RPC_FORCE=public`~~ — **not for `fortel2-replica-reth` (D-0136)** | Measured 0.35 L1 blk/min vs Sepolia's ~5: the replica cannot recover from a restart on public. Keep `L1_RPC_FORCE=metered` and QuickNode in `L1_RPC_URL`. |

For a short fast demo: set `SEPOLIA_BATCHER_MAX_CHANNEL_DURATION=2`, `SEPOLIA_BATCHER_POLL_INTERVAL=2s`, `SEPOLIA_PROPOSER_INTERVAL=12s` then restart. Prefer stopping the stack when idle over burning credits overnight.

**Render L1 RPC schedule (observe):** keep the Render-only QuickNode URL in `L1_RPC_URL`, set `L1_RPC_SCHEDULE=business` + `TZ=America/Los_Angeles`. The replica’s JSON-RPC router switches upstream automatically at 09:00 / 17:00 Pacific — no redeploy. **Superseded for `fortel2-replica-reth` by D-0136:** the overnight publicnode leg (and `L1_RPC_FORCE=public` as an “emergency pin”) cannot hold this replica at the tip — measured 0.35 L1 blocks/min against Sepolia's ~5/min, so a restart on that leg is unrecoverable. This service runs `L1_RPC_FORCE=metered`. If you must shed cost, **Suspend** rather than pinning public.

**Sleep / wake (recommended overnight):**

```bash
FORTEL2_ENV=.env.sepolia ./scripts/dev-sleep.sh sleep   # stop Mac stack + dApp/viewer HTTP
# optional: Suspend fortel2-replica on Render
FORTEL2_ENV=.env.sepolia ./scripts/dev-sleep.sh wake    # start Mac stack again (credit-budget defaults)
FORTEL2_ENV=.env.sepolia ./scripts/dev-sleep.sh status
```

Does **not** wipe datadir. Does **not** pause QuickNode endpoints (stopping clients is enough).

**Scheduled on the Mac mini (launchd):** checked-in agents run health at **05:00**, Sepolia sleep at **23:45**, and wake at **00:15** local (`launchd/com.steve.fortel2-{health,sleep,wake}.plist`). `alert-watch.sh` and `pipeline-snapshot.py` take that window from the installed jobs, so a later launchd edit does not need a code change; machines without those plists assume 23:45–00:15 and label it a default (D-0144). They execute a pinned clone of `main` at `/Users/steveforte/fortel2-agents` (not the mutable `~/ForteL2` checkout — D-0113 Finding 2). `lib.sh` derives `FORTEL2_ROOT` from that tree (an env `FORTEL2_ROOT=` is ignored with a warning). Create or fast-forward that clone with `./scripts/deploy-agents.sh` before copying plists; see `launchd/README.md`. The write tunnel is a dashboard-managed system LaunchDaemon (not a user LaunchAgent) — see [Authenticated Cloudflare tunnel](#authenticated-cloudflare-tunnel-t5-step-3--d-0034). Install once per the steps in `launchd/README.md` (replace any old `crontab` entries so jobs do not double-fire). User LaunchAgents require a logged-in session on the mini. Render Suspend / QuickNode pause remain manual dashboard steps when you are remote. The 00:15 wake retries op-proposer init (`PROPOSER_START_GRACE_SEC=15` × `PROPOSER_START_ATTEMPTS=3`) so a QuickNode 429 during the resolve-games collision no longer leaves a partial stack.

After a scheduled cycle, [check the shutdown and wake logs](launchd/README.md#verify-a-scheduled-shutdown-and-wake). A successful exit code can include a forced stop.

**Hourly bond recovery (D-0074):** `com.steve.fortel2-resolve-games` runs `scripts/resolve-games-sepolia.sh --execute` at minute **0** of every hour, including the 23:45–00:15 sleep window. The script talks to Sepolia L1 only (DisputeGameFactory + DelayedWETH); it does not need the local L2 stack. Dry-run remains the script default — only this agent passes `--execute`. Logs: `~/Library/Logs/fortel2-resolve-games.{out,err}.log`.

**Ops alerting:** `scripts/alert-watch.sh` (hourly at **:30**, `com.steve.fortel2-alerts`) watches `data/funding-health.json` for a **FAIL** verdict and for a health pipeline older than 26 h, watches the resolve-games agent for silence (≤ 2 hourly cycles, with grace after a Mac-sleep gap) or persistent nonzero exits, and watches the dashboard-managed `com.cloudflare.cloudflared` system LaunchDaemon when its plist is present — `cloudflared-failing` on missing/unparseable `launchctl print` or any `not running` state (KeepAlive will not restart a clean exit); `cloudflared-no-edge` when that job reports `running` but loopback `cloudflared_tunnel_ha_connections` is 0; `cloudflared-restart-storm` when the launchd `runs` counter grows by more than 1 between watcher cycles (a single legitimate restart is quiet); `cloudflared-metrics-unreachable` on two consecutive failed loopback metrics reads (a later success resets the streak). Metrics URL comes from the err-log line `Starting metrics server on 127.0.0.1:…/metrics` (default `127.0.0.1:20241`); the write origin `:9555` and `fortel2-write.ente.ltd` are not probed (origin is dark 23:45–00:15 by design). No overnight-sleep grace (KeepAlive 24/7). A host without the tunnel plist is quiet, not an alert. It also watches the public replica JSON-RPC (`https://fortel2-replica-rpc.onrender.com`, one `eth_getBlockByNumber(latest)` per run, never a metered L1 URL) for a head that is **losing ground** (`replica-losing-ground`: age growing by more than a 600 s noise floor on two consecutive successful probes; one grown delta is quiet; the floor is one batcher channel plus margin so the ~6 min L1-derived sawtooth is not "losing ground"; a probe whose growth interval overlaps 23:45–00:15 PT, or the first probe within one watcher cycle after the wake, does not advance the streak — Render stays up, the Mac SOURCE does not), for a head older than **3 h** (`replica-head-stale`, exclusive, the backstop when trend has no prior sample), and for two consecutive probe failures (`replica-unreachable`; a later success resets the streak). `replica-head-stale` / `replica-unreachable` do not take Mac-sleep last_check grace. It also runs its own hourly L1 read against the DisputeGameFactory (two `eth_call`s — `gameCount` + `gameAtIndex` — the first metered dependency in this watcher, disclosed in D-0142) for `proposer-overdue`: the latest game's age, excluding any time inside 23:45–00:15 PT however many such windows it spans (reusing `in_dev_sleep_window`, never a second copy of the boundary), exceeding the configured `SEPOLIA_PROPOSER_INTERVAL` (default 8h; the legacy `PROPOSER_INTERVAL` key is ignored) plus a 2 h grace, exclusive — exactly at the threshold is quiet, one second past fires. A failed or inconclusive read (no games yet, missing factory, garbage/timeout, or an unparseable interval) is quiet once; the same condition id only fires as "cannot verify" after two consecutive such reads, and a later successful read resets that streak. On Sepolia (`L2_CHAIN_ID=852`) it also probes loopback op-node `optimism_syncStatus` (`L2_NODE_RPC_URL`; not a metered L1 URL and not `pipeline-snapshot.py`) for `sequencer-stalled`: unsafe-head age older than `SEQUENCER_STALL_SECS` (default 600 s, exclusive), and only outside the dev-sleep window and after one watcher cycle of post-wake grace. The same probe drives `sequencer-safe-lag`: `unsafe_l2` minus `safe_l2` at or above `SEQUENCER_SAFE_LAG_BLOCKS` (default 3600, about 2 h), which is the signal of a batcher outage now that op-node v1.20.1 no longer pauses on safe lag (D-0165). The `sequencer-stalled` alert names the unsafe number and age, plus `current_l1`, `head_l1`, and their gap. `sequencer-unreachable` fires when that probe fails on two consecutive runs while the op-node pid is up (one failure is quiet; a later success resets the streak); a missing op-node pid stays with `stack-missing` / `stack-down`. A probe error does not skip the other conditions (D-0148). On Sepolia it also watches pidfiles (`stack-missing` / `stack-down`); those still fire on their existing triggers, and when op-reth itself is among the missing processes a current ExEx panic in the last 64 KiB of `op-reth.log` (after that process's last start banner) is quoted in the same alert so `Proofs storage not initialized` (run `op-reth proofs init`) and `Parent hash mismatch` (delete `$DATADIR/historical-proofs`) are not conflated. A historical panic is ignored — the log is never the detector. **OK / WARN / INSUFFICIENT do not alert.** Channels are a macOS notification banner and a Resend email; either fires if the other is missing or broken. Fill `RESEND_API_TOKEN`, `ALERT_EMAIL_FROM` (optional; default `onboarding@resend.dev`), and `ALERT_EMAIL_TO` in local `.env.sepolia` — not in the tracked example. Merge of this script into `main` does not load it on the Mac mini — launchd runs `/Users/steveforte/fortel2-agents`; `./scripts/deploy-agents.sh` is what updates that clone.

Install & shakeout (Mac mini; file copy alone does not load the job):

```bash
cp /Users/steveforte/fortel2-agents/launchd/com.steve.fortel2-alerts.plist ~/Library/LaunchAgents/
```

```bash
UID_GUI="$(id -u)"
plist="$HOME/Library/LaunchAgents/com.steve.fortel2-alerts.plist"
launchctl bootout "gui/${UID_GUI}" "$plist" 2>/dev/null || true
launchctl bootstrap "gui/${UID_GUI}" "$plist"
```

To undo that install (unload; does not delete the copied plist):

```bash
UID_GUI="$(id -u)"
launchctl bootout "gui/${UID_GUI}" "$HOME/Library/LaunchAgents/com.steve.fortel2-alerts.plist"
```

```bash
FORTEL2_ENV=.env.sepolia ./scripts/alert-watch.sh --test
```

`--test` sends a synthetic alert tagged TEST on both channels. Banner still fires if `RESEND_API_TOKEN` / `ALERT_EMAIL_TO` are unset; email is skipped with a warning and the command exits nonzero until those are set.

**QuickNode security notes:** IP allowlist the **Mac** endpoint to your home/static IP. Render outbound IPs are not stably allowlistable on ordinary plans — rely on a **separate** Render-only endpoint token, rotate if leaked, and keep the replica **Private Service** (no public L2 RPC). Method-level rate limits need Accelerate+; on Build, use credit alerts instead.

**Not in 2d:** Render as L1 (Phase 3 = L2 replica only). Native geth/reth+consensus on the Mac mini (Phase **3a**, after 4–6).

## Phase 3 — Render L2 replica (US-030 / US-031) ✅

Stock **verifier** on Render: **op-reth** `v2.12.0` (commit `1f6ece60`) + `op-node` v1.22.0 (commit `f3c48c1d`), fortel2-replica R-0038, since 2026-12-10 (before that: op-reth v2.11.0 + op-node v1.22.0 under R-0037 from 2026-12-04; before that: op-reth v2.10.0 + op-node v1.21.0 under R-0036 from 2026-11-30; op-reth v2.9.0 + op-node v1.20.2 under R-0034 from 2026-11-19; op-reth v2.8.2 under R-0033 from 2026-11-11; op-reth v2.8.1 + op-node v1.20.1 under R-0032 from 2026-11-06; op-reth v2.8.0 under R-0030 and op-node v1.20.0 under R-0031), deriving ForteL2 (chain **852**) from **Sepolia L1** (live since Task 7, 2026-09-11; geth replica deleted in Task 9, 2026-09-14). Earlier images: op-reth `v2.6.1` (R-0028) and `v2.6.0` on the Wolfi base (D-0152, fortel2-replica R-0023); op-node `v1.19.8` until R-0029. Safe/finalized sync does **not** require opening the Mac mini sequencer — batches already live on L1. Sequencer P2P / Tailscale is stretch (**US-032**). Native Mac L1 is **Phase 3a** (after 4–6).

**Status:** Operator-verified after a fresh Phase 2b cutover (2026-07-22): Mac and Render share matching L2 block hashes (e.g. block 20). Package: [StephenForte/fortel2-replica](https://github.com/StephenForte/fortel2-replica). Use **≥2GB** RAM on Render (Starter 512MB OOMs). Prefer **Private Service**. Friends with a Render account: that repo's [`RUNNING.md` § On Render](https://github.com/StephenForte/fortel2-replica/blob/main/RUNNING.md) — do not copy operator archive/snapshot/gateway setup. Public read is `https://fortel2-replica-rpc.onrender.com`.

**Keep Mac + Render aligned:** the both-sides wipe (Mac `data-sepolia` **and** Render `/data`, after `pack-replica-artifacts` + pushing new genesis/rollup) is **not routine maintenance** — it is triggered **only by a redeploy**. A redeploy produces new L1 contracts, a new genesis, and a new `rollup.json`; the old replica state is then a different chain that can never catch up. With the deployment **pinned through Phase 6**, replica operators (Phase 3b friends) should **not** expect a coordinated wipe before Phase 7. The failure mode to avoid is wiping only one side **around a redeploy** — both nodes would then follow different chains under the same chain ID. See **Network reset procedure** below. A single node with a corrupted/stuck datadir can still be reset alone without coordination, as long as the deployment is unchanged: `reset-sepolia.sh` preserves `$DEPLOY_DIR` by default (only `WIPE_SEPOLIA_DEPLOY=1` clears it), so that node resyncs the same genesis/`rollup.json` — it does not fork.

**Batcher funding:** calldata posts burn Sepolia ETH on the batcher address. Keep a buffer (≥ ~0.15 ETH; more if you leave it running). Drip faucets into the **harvest** wallet, then top up batcher/proposer when `sepolia-fund-check.sh` shows NEED — not every day if the buffer is healthy. With the credit-budget batcher defaults (`max-channel-duration=30`), L1 posts are far less frequent than the old `=2` profile — gas spend drops with them.

**Automated top-ups — external dependency, not in this repo.** The batcher's L1 balance is topped up by the Render cron **`chainbank-wallet-reconciler`**, built from the separate **ChainBank** repo, running **every 6 hours** (`0 */6 * * *`); it assesses four wallets and sends a flat **0.6 ETH** when one is under policy. Nothing in this tree starts, monitors, or alerts on it. Three consequences: (1) `0.15` is the *tooling* floor — where batching actually breaks — while `~0.6` is the *funding* policy that triggers a refill, so `days_to_floor` measures time-to-breakage, not time-to-refill; (2) `gas-runway.sh` skips intervals where the balance rose, so each top-up erases a burn-measurement window — for a clean burn number (P7-0 cost model) let the balance draw down uninterrupted, or subtract the reconciler's own `weiTransferred`, which it already logs per run; (3) a silent failure of that cron would take this rail down — so this repo watches for it, see below. Detail and verified funding history: `tasks/hardening-findings.md` § "Batcher funding automation".

**Funder watch:** `./scripts/funding-watch.sh [--json <path>]` answers one question — *is the external funder still doing its job?* It reads only the local gas samples file (no RPC, no Sepolia env needed, safe in CI) and reports **OK** when the balance is at or above the `FUNDING_POLICY_MIN_ETH` (default 0.6) the funder maintains, **WARN** when below it but either inside the `FUNDING_STALE_HOURS` tolerance (default 12, two 6-hour funder cycles) or with a top-up seen in that window, and **FAIL** (exit 1, naming the cron) when the balance has sat below policy longer than that with no top-up — the signature of a dead funder. Runway/days-to-floor stays `gas-runway.sh`'s job. The daily launchd health agent (`refresh_health.sh`, 05:00) now records a gas sample and writes the verdict to `data/funding-health.json`, so a funding outage surfaces on its own instead of waiting to be noticed; both steps are additive and can never fail the pipeline-health snapshot. If L2 is down (typical after a failed scheduled wake), the agent still keeps today's error JSON and still samples gas — it does not delete the snapshot and skip the funder watch. When `CHAINBANK_FUNDING_HEALTH_URL` and `FUNDING_HEALTH_TOKEN` are set in `.env.sepolia` (never committed), it also queries the funder's own `/health/funding` endpoint — but derives from the **facts** it reports rather than its rollup labels, because that rollup covers four wallets (three of them ChainBank's own) and ChainBank has confirmed two bugs that under-report severity. Two conditions escalate to FAIL regardless of any label: the last *finished* run being older than the tolerance (the cron is dead), and our own wallet entry, matched by address, reading `blocked` or `failed` (funding is being attempted and not succeeding — invisible in a balance reading until the wallet has already drained). If our address is absent from the wallet list entirely, that is surfaced as a warning rather than read as health: it may mean the batcher is not covered by the funding policy at all. The list also carries `not_reconciled` entries — policy-holding wallets excluded from the reconciler. That is ordinary inventory for ChainBank's own wallets and ignored, but on **our** batcher it means auto-funding is switched off: it warns while the balance holds and fails once the balance is also under policy, since nothing will replenish it. Escalation only — a healthy label never de-escalates a local balance breach, and an unreachable, erroring, or unparseable endpoint falls back to local inference and says so. A broken ChainBank must not break ForteL2's own check. **Detection latency is bounded by sampling frequency** — roughly 24 h on the daily agent; run it by hand for a faster answer. Durations reported as "confirmed below policy for N h" are lower bounds, since the true crossing falls between two samples.

**Gas runway:** `FORTEL2_ENV=.env.sepolia ./scripts/gas-runway.sh` appends one L1 balance sample (batcher + proposer) to gitignored `$DATA_DIR/gas-samples.jsonl` each run; once ≥2 samples span ≥1 hour it reports burn/day and days-to-floor (same 0.15 ETH floors as `sepolia-fund-check.sh`, skipping top-up intervals). The first run only records a sample and prints `INSUFFICIENT SAMPLES` (exit 0); exit 2 means either role is under `GAS_RUNWAY_MIN_DAYS` (default 3) days of runway; exit 0 with a burn readout means the buffer looks healthy at the current rate.

**Bond recovery (respected type):** `FORTEL2_ENV=.env.sepolia ./scripts/resolve-games-sepolia.sh` dry-runs the in-flight working set (from a persisted low-water mark under `$DATA_DIR`) and sends nothing. `--full-scan` ignores the mark and re-reads every factory game. `--execute` broadcasts currently-ready legs (`resolveClaim` / `resolve` / the two `claimCredit`s) using ADMIN for gas; the 0.08 ETH still returns to `PROPOSER_ADDRESS`. The script does not sleep — re-run after the 1800s finality delay and the 3600s DelayedWETH delay. Games are selected by comparing each game's type to the snapshot's `respected_game_type` (one `AnchorStateRegistry.respectedGameType()` read per run — not a hardcoded 1 or 8). Missing type information on a game or snapshot is skipped, never selected. `RESOLVE_GAMES_MAX_TXS_PER_RUN` (default **5**) caps transactions actually sent each run so a backlog cannot burst in one unattended hourly pass; the remainder is picked up next hour via the watermark. `--max-games N` still caps selected games on a manual run. See `tasks/hardening-findings.md` § R-14 / § R-16.

Set Render’s `L1_RPC_URL` secret to the **Render-only** QuickNode endpoint (not the Mac mini URL). Near credit caps set `L1_USE_PUBLIC_RPC=1` so the replica uses publicnode without wiping the QuickNode secret (see Phase 2d).

```bash
# Only after a Sepolia redeploy (not before Phase 7): pack genesis/rollup then publish into fortel2-replica
FORTEL2_ENV=.env.sepolia ./scripts/pack-replica-artifacts.sh
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-fund-check.sh
```

| Piece | Where |
|---|---|
| Docker / compose / Blueprint | [fortel2-replica](https://github.com/StephenForte/fortel2-replica) only — not in this monorepo |
| Pack genesis/rollup (operator bridge) | `scripts/pack-replica-artifacts.sh` → `replica/config/` (gitignored staging) |
| Sync check | `scripts/replica-sync-check.sh` (needs reachable replica RPC) or Shell hash compare |
| Replica image pin | Live Render EL is `Dockerfile.reth` by digest in fortel2-replica. Geth `./Dockerfile` retired Task 9 (R-0019). |

This repo keeps only the **pack + sync-check bridge**. Runtime Docker lives in fortel2-replica — see `replica/README.md`.

See [fortel2-replica README](https://github.com/StephenForte/fortel2-replica#readme) for Render / friend quick start. Phase **3b** friend onboarding lives in [`replica/FRIENDS.md`](replica/FRIENDS.md) (recruiting is operator-owned; the runbook is the artifact).

### Phase 3b — Friend-operated verifiers

You give friends [fortel2-replica](https://github.com/StephenForte/fortel2-replica), not this monorepo and not `.env.sepolia`. They derive chain **852** from Sepolia L1 with Docker Compose **or their own Render Private Service** (see that repo's `RUNNING.md` § *On Render* — numbers live there). No role keys. Matching `safe_l2` hashes vs the Mac sequencer is the acceptance check. Close the phase only when **two** nodes in **different regions** are on the redeploy-gate notify list (US-034).

```text
replica/FRIENDS.md          ← hand this to a friend
fortel2-replica RUNNING.md  ← full laptop/VPS walkthrough
```

### Network reset procedure (redeploy-triggered only)

A Sepolia redeploy is an **operational event for every verifier operator**, not a Mac-only action — new L1 contracts mean a new genesis and `rollup.json`, so all nodes must reset together. Not expected before the **Phase 7 gate** while the deployment is pinned.

**Full Phase 7 order (knobs → notice → wipe → rail v7 → challenger):** [`tasks/prd-phase-7-fault-proofs.md`](tasks/prd-phase-7-fault-proofs.md) § “Operator sequence”. This section is that same runbook in operator-facing form (challenger stories stay in the PRD). Choose all six immutables in `.env.sepolia` **before** announcing (US-070). `ADMIN_PRIVATE_KEY` must derive `ADMIN_ADDRESS` (any case) — `02-deploy-contracts-sepolia.sh` refuses a mismatch or empty key before any spend or `$DEPLOY_DIR` wipe (F7-10). A duplicated *active* assignment of **any** variable in `.env` / `.env.sepolia` is refused when `scripts/lib.sh` loads the file (every script, including unattended recovery); the error names the variable only. F7-11 additionally refuses a duplicate of any of the six Phase 7 immutables on the deploy path, and an absent or empty one when `FORCE_SEPOLIA_REDEPLOY=1` or `FAULT_GAME_ABSOLUTE_PRESTATE` is set. Resolve the **prestate gate** (step 1b, D-0056) **before announcing** — it is a code change to `02-deploy-contracts-sepolia.sh`, not an operator edit, so it must land before the notice window opens. Leave `rail-interface.json` at **v6** until the new `bridge.*` proxies exist, then bump to **v7**.

> **STATUS 2026-08-22 — this reset has been EXECUTED. Steps 1 through 8 are complete (D-0068).**
> Chain 852 was re-genesised: writers stopped ≈21:05Z, apply completed 21:14:51Z (spend 0.10781 ETH),
> both datadirs wiped, stack restarted 21:44Z, hash cross-check matched first try 21:50Z,
> `rail-interface.json` bumped to v7 (#115). **Do not re-run steps 3–8 — step 4 would wipe the network again.**
> The SOS recovery (PRD step 10) is also **complete** — D-0069, **and step 8b (fault-proof game, gate F7-12) is complete — D-0077, 2026-08-24**: the type-8 Kona game is registered and respected and the proposer posts type-8, zero-bond games. **Step 11 (valid game watched, unattacked) is complete — D-0082, 2026-08-24. Step 12 (deliberate bad proposal defeated, CHALLENGER_WINS) is complete — D-0083, 2026-08-24. Step 13 (closeout note) is complete — D-0085, 2026-08-24; the full reset → fault-proof sequence is done.** No steps outstanding.
> The steps below are retained as the procedure for the *next* reset, which is the mainnet-pilot gate.

Order:

1. **Choose Phase 7 immutables in `.env.sepolia` first** (US-070) — edit `PROOF_MATURITY_DELAY_SECONDS`, `DISPUTE_GAME_FINALITY_DELAY_SECONDS`, `FAULT_GAME_CLOCK_EXTENSION`, `FAULT_GAME_MAX_CLOCK_DURATION`, `FAULT_GAME_WITHDRAWAL_DELAY`, and `PREIMAGE_ORACLE_CHALLENGE_PERIOD` directly in the file (sized minutes-to-hours for a realistic dispute game). Confirm `ADMIN_PRIVATE_KEY` still derives `ADMIN_ADDRESS` after that edit (F7-10; any case). **Confirmed values (D-0049, `tasks/spike-phase-7-immutables.md`):** `FAULT_GAME_CLOCK_EXTENSION=600`, `FAULT_GAME_MAX_CLOCK_DURATION=7200`, `PREIMAGE_ORACLE_CHALLENGE_PERIOD=3600`, `PROOF_MATURITY_DELAY_SECONDS=1800`, `DISPUTE_GAME_FINALITY_DELAY_SECONDS=1800`, `FAULT_GAME_WITHDRAWAL_DELAY=3600`. `PermissionedDisputeGame.initialize` requires `maxClockDuration >= max(2*clockExtension, clockExtension+preimageOracleChallengePeriod)` — leaving the preimage period at op-deployer’s `86400` while setting extension=`600` / max=`7200` cannot create a game (`InvalidClockExtension`). `02-deploy-contracts-sepolia.sh` refuses that combo before apply. Do **not** pass these as inline env overrides on the command line: `scripts/lib.sh` sources `.env.sepolia` *after* the process starts, so the file's values win and silently overwrite anything set inline for these six vars.
1b. **Phase 7 code gate — blocking, do not skip (D-0060 / D-0061).** Two facts drive this. (a) op-challenger binds the fault-proof *program* to the game type at compile time: types **0** and **1** run `op-program`, which is **absent** from the pinned monorepo, so they can never play a game whatever prestate they hold. Only **type 8** (`cannon-kona`) is playable here. (b) op-deployer's built-in prestate default is a **cannon32** artifact while the MIPS64 VM requires `stateVersion` 8. Before you announce, land and verify: the deploy script able to emit the `dangerousAdditionalDisputeGames` stanza, the CI prestate workflow, `kona-host` on the mini, the `ADMIN_PRIVATE_KEY` / `ADMIN_ADDRESS` pairing guard (F7-10), and the duplicate/absent-immutable guard (**F7-11**, D-0065). `02-deploy-contracts-sepolia.sh` refuses a duplicated assignment of any of the six immutables on every run (the last assignment would otherwise silently win), and refuses an absent or empty one when `FORCE_SEPOLIA_REDEPLOY=1` or `FAULT_GAME_ABSOLUTE_PRESTATE` is set. **The prestate itself is built later, at step 8b** — it commits to a rollup config that does not exist until after the redeploy. **Editing `deployments/sepolia/.deployer/intent.toml` by hand does not work** — the script rewrites that file from the environment on every run, before `op-deployer apply` reads it.
2. **Announce** the reset to all replica operators (Render + Phase 3b friends) **and to SettlementOS**, **only once all Phase 7 coding/config work is complete and reviewed** (D-0049). **Done for this reset: sent 2026-08-21 13:00 PDT / 20:00Z** to SettlementOS, SOS Explorer, L2Replica and ChainBank (D-0067); no Phase 3b friends are active. Once sent, wait **≥1 day** (operator policy: **≥24h**) before stopping writers — for this reset that gate is **2026-08-22T20:00Z**. Immediately before step 3, run **`scripts/phase7-preflight.sh`**; it must print `ALL CHECKS PASSED`. SOS needs the notice, and the new contract addresses once step 4 has produced them. A re-genesis expires every ForteL2 address they hold and breaks the ForteL2 rows in their explorer address book; forewarned it is one scheduled recovery cycle, discovered from a failing read it is an incident. **Expired does not mean empty.** Contract addresses derive from deployer + nonce, so a redeploy from the same deployer walks the same `CREATE` sequence: repeat it exactly and the old addresses come back holding the *same* contracts; shift it — a funding deposit, a changed deploy order — and they come back holding *different* ones. Either way an old address may be live, so revalidate code, type and decimals rather than assuming it is dead. In the 2026-08-22 reset a funding deposit consumed nonce 0 first, shifting every contract one slot along: two mock-token addresses landed on tokens with different decimals, which renders a plausible number instead of an error and is the one failure mode here that is silent (D-0069 Finding 2). The Access write path is already live and **unpublished** (D-0035). Do **not** hold the redeploy to coincide with publishing that hostname — SOS withdrew that request (D-0029); the two are independent.
3. ~~**Stop Mac writers**~~ **— DONE 2026-08-22 ≈21:05Z.** `FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh` — the old batcher/proposer/op-node/op-geth must not keep posting against the deployment about to be replaced.
4. ~~**Redeploy**~~ **— DONE 2026-08-22 21:14:51Z; do NOT re-run, this is the destructive step.** `FORTEL2_ENV=.env.sepolia FORCE_SEPOLIA_REDEPLOY=1 ./scripts/02-deploy-contracts-sepolia.sh` — `FORCE_SEPOLIA_REDEPLOY` is not set anywhere in `.env.sepolia`, so it's safe to pass inline. The script pairs `ADMIN_PRIVATE_KEY` to `ADMIN_ADDRESS` first (F7-10, case-insensitive); a mismatch or empty key aborts before `require_min_balance_eth` and before `rm -rf "$DEPLOY_DIR"`. It then refuses a duplicated assignment of any of the six immutables, and an absent or empty one, on this wipe path (F7-11). Leave `FAULT_GAME_ABSOLUTE_PRESTATE` unset (commented out in `.env.sepolia.example`); the script refuses that variable during the wipe because any hash present then commits to the old rollup config (D-0061). This is the step that actually produces the new L1 contracts, genesis, and `rollup.json` — `pack-replica-artifacts.sh` only copies whatever is already in `$DEPLOY_DIR`, so packing before redeploying just republishes the old (pinned) artifacts. Send the new proxy addresses to SOS from `deployments/sepolia/deployments.json`.
5. ~~**Pack + publish**~~ **— DONE 2026-08-22, published at `bebddc3`.** `FORTEL2_ENV=.env.sepolia ./scripts/pack-replica-artifacts.sh`, then push the new genesis/rollup into [fortel2-replica](https://github.com/StephenForte/fortel2-replica).
6. ~~**All operators wipe**~~ **— DONE 2026-08-22 ≈21:40Z.** Mac `data-sepolia` (`FORTEL2_ENV=.env.sepolia ./scripts/reset-sepolia.sh`) and every replica `/data`. All sides, never one.
7. ~~**All restart**~~ **— DONE 2026-08-22 21:44Z.** against the new artifacts (Mac: `FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh`).
8. ~~**Cross-check block hashes**~~ **— DONE 2026-08-22 21:50Z, matched first try; v7 bumped in #115.** (Mac vs each replica, same block number) before declaring the network healthy. Then bump `rail-interface.json` to **v7** with the new `bridge.*` proxies (leave v6 until this point). SOS redeploys-or-adopts on their side.
8b. **Register the fault-proof game (D-0061 / D-0063)** — only once the network is healthy, and deliberately *outside* the outage window. Four parts, in order. **(1)** Commit the new `rollup.json` to `deployments/sepolia/`, then run the CI workflow to build a Kona prestate with that config baked in. **(2)** Verify it locally with `cannon witness --input <file>` — this is a **gate, not a formality**: registration is once-only both in op-deployer's state check *and* on-chain (`SetDisputeGameImpl` requires `gameImpls(8) == address(0)`), so a wrong hash cannot be fixed by re-running apply. Correcting one means a manual L1ProxyAdminOwner `setImplementation` or another network-wide wipe. **(3)** Set `FAULT_GAME_ABSOLUTE_PRESTATE` in `.env.sepolia` to that commitment and run `FORTEL2_ENV=.env.sepolia ./scripts/02-deploy-contracts-sepolia.sh` **without** `FORCE_SEPOLIA_REDEPLOY`. That second apply registers the type-8 game with `MakeRespected`; the signing key must be **both** L1ProxyAdminOwner and Guardian, because `MakeRespected` calls `setRespectedGameType` and that is Guardian-gated. **(4)** Set `PROPOSER_GAME_TYPE=8`, then **stop and start** the proposer — a plain re-run of the start script is a silent no-op, because `start_bg` returns 0 when the pid is still alive (`scripts/lib.sh:122-125`) and the stock branch does not stop a live proposer first. Use the § Phase 5 kill switch: `kill "$(cat "$DATA_DIR/pids/op-proposer.pid")" && rm -f "$DATA_DIR/pids/op-proposer.pid"`, then `FORTEL2_ENV=.env.sepolia ./scripts/06-start-proposer-sepolia.sh`, and confirm the startup line reports `game-type=8`. The apply flips the chain's respected game type from 1 to 8 — games created *before* the flip keep their respected flag and nothing in flight breaks, but a proposer left on type 1 keeps posting games that cannot prove a withdrawal and cannot advance the anchor. Nothing here is time-pressured; the chain is up and writers are running.

Treat this as deliberate practice for coordinated network upgrades — the same choreography Phases 8–9 (decentralized sequencing, mainnet) will demand with higher stakes.

## Phase 2a — Sepolia scaffold (US-020–022)


Phase **2a is scaffold only** — no `op-deployer apply`, no funded broadcast. Learning L2 chain ID on Sepolia is **852** (local Anvil L2 stays **901**).

```bash
cp .env.sepolia.example .env.sepolia
# Fill ADMIN_/BATCHER_/… ADDRESS fields (and PRIVATE_KEY only locally, offline)
# Leave HARVEST_ADDRESS as the funded harvest wallet
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-fund-check.sh  # prefix Sepolia commands
```

| Piece | Path / behavior |
|---|---|
| Env example | `.env.sepolia.example` → local `.env.sepolia` (gitignored) |
| Deploy tree | `deployments/sepolia/` (separate from Phase 1 `deployments/.deployer/`) |
| Loader | `FORTEL2_ENV=.env.sepolia` — missing file fails closed |
| L1 RPC | Public HTTPS first; **Phase 2d** = QuickNode via same `L1_RPC_URL` |
| L2 RPC | Operator `L2_RPC_URL` loopback only (`assert_sepolia_rpc_urls`). Public reads are the two D-0047 gateways in `rail-interface.json`, not this env var. |
| Tripwire | Foundry defaults refused when `L2_CHAIN_ID != 901` (includes 852) |

**L1 RPC upgrade path (2d):** scripts only read `L1_RPC_URL`. Public → QuickNode is an env change + Sepolia stack restart (no redeploy). Native Mac mini Sepolia L1 is **Phase 3a** (after 4–6). **Render is not an L1 Sepolia node** — Phase 3 is an L2 replica.

### Agent-permission / tool-access audit (US-022)

Complete before any Sepolia private key exists in a file an agent might read:

- [x] No cloud agent with repo secrets / access to funded `.env.sepolia`
- [x] CODEOWNERS still requires human review for `scripts/lib.sh` `start_bg` / `stop_bg`
- [x] Foundry tripwire remains on for any `L2_CHAIN_ID != 901`
- [x] Never paste private keys into agent chat; never commit `.env.sepolia`
- [x] Phase 1 `.env` Foundry keys stay local-only (chain 901)

## MetaMask (US-008)

Add network:

- Network name: `ForteL2`
- RPC URL: `http://127.0.0.1:9545`
- Chain ID: `901`
- Currency: `ETH`

Import a throwaway key from `.env` that is L2-funded (e.g. `DEMO_A_PRIVATE_KEY` — **not** `ADMIN_PRIVATE_KEY`, which has 0 L2 balance). Genesis funding comes from `fundDevAccounts = true` in the deployer intent — **no bridge in Phase 1**.

Guestbook contract (current deploy): see `deployments/guestbook.txt` / `dapp/config.js`. Serve UI:

```bash
./scripts/serve-dapp.sh   # http://127.0.0.1:8080
```

If MetaMask shows a stuck/failed tx after a chain reset: **Settings → Developer tools → Delete activity and nonce data** (clears local nonce history; older UIs called this Advanced → Reset account), hard-refresh the dapp, then Sign again with `DEMO_A`.

### Why L1 block time must match L2

With Fjord active from genesis, op-node caps sequencer drift at a **constant 1800s** (not `max_sequencer_drift` in rollup.json). Origin advances at most one L1 block per L2 block. If L1 is faster than L2 (e.g. Anvil 1s vs L2 2s), drift grows ~1s/block; past 1800s the sequencer sets `NoTxPool` and only deposit txs land — MetaMask/user txs hang forever. Keep `L1_BLOCK_TIME >= L2_BLOCK_TIME` (both `2` here). If drift is already past the cap, `./scripts/reset.sh` then `./scripts/start-all.sh`.

## Logs & health lines

| Component | Log file | Known-good line |
|---|---|---|
| Anvil | `data/logs/anvil.log` | `Listening on 127.0.0.1:8545` |
| op-geth (not running since 2026-09-02; Render geth deleted 2026-09-14; not a rollback path) | `data/logs/op-geth.log` | `HTTP server started` / `Opened legacy database` |
| op-reth (**live EL** since 2026-09-02) | `data/logs/op-reth.log` | Known-good since the D-0165 swap (2026-11-06): `Starting op-reth version="2.8.1 (72207294)"`; v2.8.x logs `Using on-disk storage for proofs history` with no `(v2)` suffix. Rollback (repoint `bin/op-reth` at the v2.6.1 tree and restart) logs the 2.6.1 line again; the v2 proofs flag stays on. The v2.6.0 binary logs `Starting op-reth version="2.6.0 (da6d3252)"` / `Status … latest_block=`. The v2.5.0 binary logs `Starting op-reth version="2.5.0 (9f76a9d2)"`. The v2.3.3 binary logs `reth 2.3.0-dev (9384bc5) starting`. |
| op-reth-verifier / op-reth-verifier-node (sidecar) | `data/logs/op-reth-verifier.log`, `op-reth-verifier-node.log` | `Starting JSON-RPC` / `derived` / `Forkchoice` (`--l2.enginekind=reth`) |
| op-node | `data/logs/op-node.log` | `Created new L2 block` / `Sequencer` |

Mid-chain rewind on op-reth (PRD §11 Q6, interim): wipe the reth datadir and re-derive from 852 genesis. **On this Mac op-reth has been the live EL since D-0120.** `wipe_reth_datadir` refuses (before `rm -rf`) when the resolved path is the live slot `$DATA_DIR/l2/op-reth` (canonical) **and** live-op-reth evidence is present: an alive `$PID_DIR/op-reth.pid` / `op-reth-node.pid`, or a listener on `:9545`/`:9546`/`:9547`/`:9551`. Both entry points inherit that guard (`FORTEL2_EL=reth ./scripts/reset.sh` and `start-op-reth-verifier.sh --wipe`). `start-op-reth-verifier.sh` also refuses to **start** on that slot under the same evidence. A verifier sidecar on a reth-live host must set `FORTEL2_RETH_DATADIR=$DATA_DIR/l2/spike-op-reth`. The live sequencer start refuses the other direction (D-0151): `start-all-sepolia.sh` and the nightly wake will not come up if `FORTEL2_RETH_DATADIR` is not the live slot `$DATA_DIR/l2/op-reth`, or if that datadir has no `db/mdbx.dat` while `$DATA_DIR/safedb` is non-empty. That is the D-0150 misstart, which reset SafeDB to genesis. Clear the leftover variable. `FORTEL2_ALLOW_NONLIVE_SEQUENCER_DATADIR=1` opts in only to a non-live datadir; `FORTEL2_ALLOW_SEQUENCER_FRESH_DATADIR=1` opts in only to a fresh datadir under an existing SafeDB. **Never** `debug_setHead` on a keeper datadir (the live op-reth, or any candidate you intend to keep).
| op-batcher | `data/logs/op-batcher.log` | `publishing` / `Submit` / `Sent transaction` |
| op-proposer | `data/logs/op-proposer.log` | `dispute game` / `Proposing` |

Start scripts run `scripts/rotate-logs.sh` against `$LOG_DIR` (`$DATA_DIR/logs`) **before** `start_bg` opens the file. Mechanism is copy-then-truncate of the same inode so an `O_APPEND` writer actually frees space; `mv` of a live log does not. Default threshold is 100 MiB with five numbered copies (`.log.1` newest). Paths stay put — `alert-watch.sh` and `refresh_health.sh` keep reading the same `data/` files (D-0113 Finding 2). Rotation applies on the **next start**; merging does not truncate already-open logs or sweep the existing 3.9 GB. Retired `op-geth.log` is capped like any other file, not deleted. Optional knobs `FORTEL2_LOG_ROTATE_BYTES` / `FORTEL2_LOG_ROTATE_KEEP` ship commented in `.env.sepolia.example` (D-0065).

## Sequencer restart

`./scripts/stop-all.sh` then `./scripts/start-all.sh` (without `reset.sh`) resumes from the existing EL datadir (local 901: op-geth; Sepolia 852: op-reth) — no re-genesis. Deploy artifacts are reused.

## Proofs-history v1 → v2 rebuild (D-0155)

The live proofs store was created without `--proofs-history.storage-version`, so it is v1 (`Using on-disk storage for proofs history (v1)` on every boot). op-reth v2.8.0 refuses a proofs DB that holds only v1 data. This tree passes `--proofs-history.storage-version=v2` from `proofs_history_storage_version` in `scripts/lib.sh` on the `sequencer_faultproof` profile and both `proofs init` sites. The repository binary pin is op-reth v2.8.0 (D-0155). Live `./bin/op-reth` serves the v2.8.0 tree since the 2026-10-28 swap. Binary rollback is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.6.1` and restart; the explicit v2 flag keeps that binary on the v2 store. `eth_getLogs` with `fromBlock` past the head returns `-32602` on v2.8.0; v2.6.1 returned `[]`. That rebuild's Step 1 already ran on the v2.6.1 binary (2026-10-28 09:22 PT); the live proofs store is v2. The commands below are the record. Do not run them again.

After the rebuild, `eth_getProof` serves only blocks from the re-init tip forward. There is no archive fallback below the window (measured). The window stays the default 1,296,000 blocks and refills over about 30 days. A bare `op-reth node` with the v2 flag on a v1-only store logs `(v2)` and then exits on `Proofs storage not initialized`. The start script runs `proofs init` first, so that is not what an unmoved store does.

The mv already ran before the first v2 start. Starting before that mv would have written v2 into the v1 store in place: the node keeps running, but move-based rollback and cleanup are lost.

Each block was one command, from the repo root, in order.

```bash
git -C "$HOME/fortel2-agents" pull
```

```bash
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
```

```bash
DATA_DIR="$(grep '^DATA_DIR=' .env.sepolia | cut -d= -f2-)" && mv "$DATA_DIR/l2/op-reth/historical-proofs" "$DATA_DIR/l2/op-reth/historical-proofs.v1-pre-d0155"
```

```bash
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh
```

```bash
grep -F 'Using on-disk storage for proofs history (v2)' "$(grep '^DATA_DIR=' .env.sepolia | cut -d= -f2-)/logs/op-reth.log"
```

```bash
cast rpc eth_getProof 0x4200000000000000000000000000000000000016 '[]' "$(cast to-hex $(( $(cast block-number --rpc-url http://127.0.0.1:9545) - 10 )))" --rpc-url http://127.0.0.1:9545
```

Run it at least one minute after the start. The proofs store trails the head by 1–3 blocks, so `latest` always returns `-32603` on a healthy node, and a fresh v2 store starts at the re-init tip. A proof object means that block is served. `-32603` on this call means it is not.

**No longer available:** `historical-proofs.v1-pre-d0155` was deleted on 2026-11-06 (D-0164), so the restore below cannot run on this host. It is kept as a record. The steps below restore the v1 proofs store. They are not the v2.8.0 binary rollback, which keeps the v2 flag. For a v1 restore, the flag has to come off before the v1 store is opened. Starting with the flag still set runs `proofs init` and writes v2 back into the restored file. Move the fresh store aside, put the v1 store back, revert the storage-version flag, then start.

```bash
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
```

```bash
DATA_DIR="$(grep '^DATA_DIR=' .env.sepolia | cut -d= -f2-)" && mv "$DATA_DIR/l2/op-reth/historical-proofs" "$DATA_DIR/l2/op-reth/historical-proofs.v2-attempt" && mv "$DATA_DIR/l2/op-reth/historical-proofs.v1-pre-d0155" "$DATA_DIR/l2/op-reth/historical-proofs"
```

Revert this PR (the storage-version flag) in both this checkout and `~/fortel2-agents`, then:

```bash
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh
```

## Phase 2 readiness checklist (US-012 — complete in Phase 1b before Sepolia)

Full phase table is in [Roadmap](#roadmap) above; acceptance criteria live in `tasks/prd-l2-learning-chain.md`. Phases **0–6 done** (Sepolia + Render replica + custom batcher/proposer/derivation + block viewer). **3a** native Mac L1 stays deferred. Next learning work: Phase **7** fault proofs ([`tasks/prd-phase-7-fault-proofs.md`](tasks/prd-phase-7-fault-proofs.md)) via the redeploy gate, Phase **3b** friend replicas ([`replica/FRIENDS.md`](replica/FRIENDS.md); Render path in fortel2-replica `RUNNING.md`), or leftover op-reth follow-ups ([`tasks/prd-op-reth-migration.md`](tasks/prd-op-reth-migration.md); Tasks 1–7 and 9 executed — chain 852 sequences on op-reth since 2026-09-02; Task 8 clean-room deploy unrun; Task 9 friend-sync gate skipped; no geth rollback). Product track: expand/execute [`tasks/prd-mainnet-pilot.md`](tasks/prd-mainnet-pilot.md). Do **not** start Phase 2b+ until all of these are true:

- [x] **Fresh keys / Foundry tripwire:** scripts that broadcast call `refuse_foundry_defaults_unless_local_l2` and fail closed when `L2_CHAIN_ID != 901` if a Foundry/Anvil default private key is still configured. Before Sepolia: generate **new** keys (never fund or reuse the `.env.example` mnemonic accounts on a public net).
- [x] **Separate deploy tree (documented):** Phase 2 must **not** reuse the Phase 1 `.env` + `deployments/.deployer/` tree. Use `.env.sepolia` and `deployments/sepolia/.deployer/`. Replaced artifacts: L1 contracts, L2 genesis/`rollup.json`, RPC URLs, chain IDs (`L2=852`), funded accounts, JWT/engine secrets. Do not copy Phase 1 `deployments.json` to Sepolia.
- [x] **Non-loopback policy review (go/no-go):** was **no-go** through Phase 1b–6 — operator L2 RPCs, batcher/proposer HTTP, and the dApp/viewer on `127.0.0.1` / `localhost`; Sepolia **L1** may be a remote HTTPS URL (`assert_sepolia_rpc_urls`). **Superseded 2026-08-11** by the authenticated-write go/no-go below, and **2026-08-18** by the public-read exception (D-0045 / D-0047). Everything not named in those two verdicts stays loopback. An *unauthenticated write* JSON-RPC surface remains unacceptable.
- [x] **Sandbox / dry-run gate (prerequisite, execution in 2b/2c):** Phase 2 cutover requires a **disposable Sepolia** deploy + dry-run of deposit/withdraw scripts. Guestbook has **no** shadow/dual-write mode. Scaffold is 2a; spend starts in 2b.
- [x] **Agent-permission / tool-access audit:** see Phase 2a US-022 checklist above (complete before funded keys land in `.env.sepolia`).

### US-012 non-loopback go/no-go — Sepolia sequencer write path (2026-08-11)

**Verdict: GO**, superseding the Phase 1b no-go above, for **authenticated write access only**. D1 has shipped. Live tunnel is dashboard-managed to **:9555 only** (D-0034 / D-0035). Access is proven (2026-08-12). The write URL stays **unpublished** in `rail-interface.json` because other clients would hit Access with no headers. Options considered and rejected: [`tasks/spike-t5-write-path.md`](tasks/spike-t5-write-path.md). Rationale: `tasks/decisions.md` D-0030 / D-0034 / D-0035.

| US-012 item | Answer |
|---|---|
| **What is exposed** | The D1 write filter (`eth,net,web3` allowlist) on **`L2_WRITE_RPC_PORT` (default 9555)**, reached through a Cloudflare tunnel that dials `http://127.0.0.1:9555` only. op-geth itself stays bound to `127.0.0.1`; no raw bind leaves loopback and `scripts/lib.sh` loopback asserts are unchanged. Full `admin/debug/miner/txpool` stays on `:9545`. op-node's RPC is admin-enabled and is **never** published. |
| **To whom** | The `settlementos` Render service (`srv-d9tafn3m8hqs73cks7cg`) and the operator's **Dude Test App** server-side calls (D-0146). **Not** the public internet. Everyone else reads from the replica — see the public read path below. |
| **Auth model** | Cloudflare Access service token, held as a Render environment variable and sent as a header on outbound JSON-RPC. The token is a US-022 secret: gitignored, never in `.env.sepolia.example`, redacted in logs (`redact_rpc_url`). |
| **Rollback** | Revoke the service token, or stop the dashboard tunnel connector (do not also run a user LaunchAgent `cloudflared` while that connector is Healthy). Sequencer bind, chain state, and `L2_RPC_URL` are all untouched, so rollback is immediate and has no on-chain effect. |

**D1 (narrow write surface) has shipped.** [`scripts/04-start-sequencer-sepolia.sh`](scripts/04-start-sequencer-sepolia.sh) still serves the full `eth,net,web3,debug,txpool,admin,miner` surface on loopback `:9545` for operator tooling. The write-facing door is a separate loopback filter on **`L2_WRITE_RPC_PORT` (default 9555)** — see [Write RPC filter](#write-rpc-filter-t5-d1--ethnetweb3-allowlist). `cloudflared` must dial **:9555 only**, never :9545. Narrow first, tunnel second. Never the reverse.

**Writes stay authenticated; public reads are method-filtered — this is deliberate and must not be "fixed" by opening writes.** Every transaction becomes batcher calldata burning L1 ETH that an external funder refills (D-0027). An unauthenticated write endpoint is therefore a stranger's lever on your L1 spend, and it gets *worse* as L2 fees are tuned down (P7-0), because cheap transactions make spam cheap while leaving the cost with the operator. Permissioned writes plus public **read-only** gateways is the live posture (D-0045 / D-0035).

**Replica / sequencer-tip reads are a separate decision on a separate host.** US-012 on the mini still governs the sequencer bind: `L2_RPC_URL` stays `http://127.0.0.1:9545`, dApp/viewer stay loopback, op-geth never binds off loopback. Public **reads** are the two diskless method-filtered gateways below — that is an explicit scoped exception to the loopback-only guardrail (D-0047), not a claim that a method allowlist makes an HTTPS URL loopback. Live public URLs (D-0045): `https://fortel2-replica-rpc.onrender.com` (L1-derived replica) and `https://fortel2-sequencer-rpc.onrender.com` (sequencer tip). The Private Service stays private; do not convert it to Web. EL filter only, never op-node. Do not add a third public RPC without another go/no-go.

### US-012 non-loopback go/no-go — public L2 read gateways (2026-08-18)

**Verdict: GO**, for **these two unauthenticated read-only HTTPS JSON-RPC URLs only**. Rationale: `tasks/decisions.md` D-0045 / D-0047. This does **not** authorize publishing the Access write hostname, converting the replica Private Service to Web, or binding op-geth / dApp / viewer off loopback.

| US-012 item | Answer |
|---|---|
| **What is exposed** | Two diskless reverse-proxies: replica reads at `https://fortel2-replica-rpc.onrender.com` (L1-derived, ~3 min lag) and sequencer-tip reads at `https://fortel2-sequencer-rpc.onrender.com`. Both reject `eth_sendRawTransaction` (`-32601`). Operator `L2_RPC_URL` / op-geth / guestbook / pipeline viewer remain `127.0.0.1`. |
| **To whom** | Public clients and explorers named in `rail-interface.json`. SOS in-Render may keep private `http://fortel2-replica:10000` (D-0032). |
| **Auth model** | None on the read doors (method filter only). Writes stay Cloudflare Access (unpublished hostname). A method allowlist is not loopback-only — the authorization is this go/no-go. |
| **Rollback** | Delete or stop the two Render Web gateways; revert `rail-interface.json` `readRpcUrl` fields to `null`. Sequencer bind and the Private Service are untouched. |

**The replica is ~3 minutes behind and cannot serve read-your-own-write.** It derives from L1 batches rather than following the sequencer, so its latency floor is batcher cadence, not block time (measured 2026-08-11: 94 blocks / ~3m10s, corroborated by the node's own `age=` field). SOS must poll `eth_getTransactionReceipt` on the **write** endpoint. Pointing a settle-and-confirm loop at the replica will look like failed transactions.

**Availability is unchanged by any of this:** the sequencer RPC is stopped nightly **23:45–00:15** `America/Los_Angeles` (D-0026). A published URL does not imply uptime.

## Phase 7 challenger (US-073)

**Currently off (D-0132, D-0145):** the operator's `.env.sepolia` sets `SEPOLIA_START_CHALLENGER=0`, so start-all and the nightly wake skip the challenger and l1-batch-proxy, and `alert-watch.sh` does not expect them. Set `1` (or remove the line) and restart the stack to bring it back.

Started by `start-all-sepolia.sh` (and therefore by `dev-sleep.sh wake`) **after** the sequencer, write filter, batcher, and proposer are up. Not a launchd unit of its own — it rides the stack start. A challenger (or l1-batch-proxy) start failure is **degraded, not fail-closed**: the core stack stays up, the error is loud on stderr, and `alert-watch.sh` raises if the process is still missing. Sequencer/batcher/proposer start failures still tear down the partial stack. Watches the DisputeGameFactory as the **challenger** role (`CHALLENGER_PRIVATE_KEY` / `CHALLENGER_ADDRESS`), never the proposer. A valid game should not be attacked; a deliberately bad proposal is US-074.

```bash
# Cold start (proxy + challenger included; proxy only when CHALLENGER_L1_RPC_URL is set):
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh

# Standalone (stack already up):
FORTEL2_ENV=.env.sepolia ./scripts/09-start-challenger-sepolia.sh

# Stop (challenger is torn down before op-node / op-geth):
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
```

| Piece | Where |
|---|---|
| Log | `$DATA_DIR/logs/op-challenger.log` (Sepolia `DATA_DIR`, e.g. `~/src/fortel2/data-sepolia/logs/op-challenger.log`) |
| Pid | `$DATA_DIR/pids/op-challenger.pid` |
| Known-good | `starting monitoring` — it should **not** attack a valid game |

**Keys:** this process signs with `CHALLENGER_PRIVATE_KEY`, which must derive to `CHALLENGER_ADDRESS`. That is the inverse of the US-074 bad-proposal tool, which must sign with `PROPOSER_PRIVATE_KEY` because only the factory proposer role may `create()` a game. Putting the proposer key in the challenger slot would have the honest-party process signing as the party it is supposed to be disputing. The daemon receives the key via environment (`OP_CHALLENGER_PRIVATE_KEY`), not `ps` argv. Keys live only in local `.env.sepolia` (gitignored); nothing in this script or the committed tree is a secret.

**L1 batch proxy (QuickNode cap):** when the factory holds dozens of games, the pinned op-challenger enumerates them in JSON-RPC batches of 100 — each sub-call counts against QuickNode's per-second cap and the fetch fails before any window filtering. When `CHALLENGER_L1_RPC_URL` is set (typically `http://127.0.0.1:9549`), `start-all-sepolia.sh` starts the loopback splitter **before** the challenger (D-0081). Unset `CHALLENGER_L1_RPC_URL` keeps direct `L1_RPC_URL` (no proxy). Standalone: `FORTEL2_ENV=.env.sepolia ./scripts/start-l1-batch-proxy-sepolia.sh` then `09-start-challenger-sepolia.sh`. If op-challenger is already running, stop it before re-running the start script with a new `CHALLENGER_L1_RPC_URL` (`stop-all-sepolia.sh` stops challenger then proxy). Money-path services (batcher, proposer, recovery) stay on direct `L1_RPC_URL` — this proxy is challenger-only.

**Trace type / prestate (no defaults):** set `CHALLENGER_TRACE_TYPE` to what the **post-wipe** factory actually registers (`alphabet`, `cannon`, `cannon-kona`, `permissioned`, `fast`, `super-cannon-kona`, `zk`). For Cannon-family types (`cannon`, `permissioned`, `cannon-kona`, `super-cannon-kona`) also set `CHALLENGER_PRESTATE` (local file) and/or `CHALLENGER_PRESTATES_URL` (base URL). A relative `CHALLENGER_PRESTATE` is resolved to an absolute path before the daemon starts (`start_bg` chdirs to `/`). The prestate is a **Kona** artifact built in CI and registered post-wipe at step 8b (D-0059 / D-0061); it is not the op-deployer default, which is a stale cannon32 hash (D-0056). `L1_BEACON_URL` is required for this binary's CheckRequired (`--l1-beacon`); it does not turn on blob DA — op-node still uses `--l1.beacon.ignore` (D-0037 / D-0053). For `cannon` / `permissioned` the script also passes `--cannon-rollup-config` and `--cannon-l2-genesis` from the Sepolia deploy tree (`$DEPLOY_DIR/rollup.json`, `$DEPLOY_DIR/genesis.json`); `cannon-kona` uses the matching `--cannon-kona-*` flags on the same files.

**What can start, and what can actually play (D-0054 / D-0060 / D-0062):** starting is not playing. op-challenger binds the fault-proof *program* to the game type at compile time, and **`op-program` is absent from the pinned monorepo** — so game types **0 (`cannon`) and 1 (`permissioned`) can never generate a trace**, whatever prestate they hold. `permissioned` starts cleanly and is therefore the most misleading option here. `alphabet` / `fast` / `zk` also start and also prove nothing about fault proofs. **`cannon-kona` (game type 8) is the playable path**, and its pre-image server now exists: `kona-host` 1.0.2 at `~/src/fortel2/bin/kona-host` — set `CHALLENGER_KONA_SERVER` to that absolute path or the script refuses to start. `cannon` remains refused unless `CHALLENGER_CANNON_SERVER` names an executable, and no `op-program` build exists to supply one. `super-cannon-kona` (game type 9) is startable: the script passes `--superroot-rpc` (the loopback op-node) and a one-chain `--cannon-kona-depset-config`, plus the kona prestate, server, rollup, and genesis flags. Do not start it against Sepolia. The challenger stays stopped (`SEPOLIA_START_CHALLENGER=0`, D-0132 / D-0145). The challenge demonstration runs on an Anvil fork only (OD-1, D-0161; OPU-5d). After the U20 upgrade no type-9 game can be disputed until the first honest type-9 game is finalized and closed, which moves the anchor off the last type-8 game (OD-8, D-0161).

**Safe-head database (prerequisite for judging games):** `op-challenger` verifies a root claim by asking op-node for the safe head at the game's L1 head (`optimism_safeHeadAtL1Block`), which answers only when op-node runs with a safe-head database. Set `OP_NODE_SAFEDB_PATH` in `.env.sepolia` (e.g. `$DATA_DIR/safedb` — derived data, wipe-safe) **before** starting the stack; without it the challenger starts cleanly but every judgment fails with `safe head database not enabled`, and it can only skip or resolve, never verify (D-0082). The start scripts are cold-start-only (`assert_l2_ports_free` requires the whole stack down), so enabling it on a running stack means a full `stop-all-sepolia.sh` / `start-all-sepolia.sh` cycle, not an op-node-only restart. Games created before safedb was enabled stay un-judgeable forever — their L1 head predates the recording — and log judge-errors until they leave the game window; that is noise, not a fault.

**Preflight:** before launch the script looks up `gameImpls` for trace types it maps confidently (`cannon=0`, `permissioned=1`, `cannon-kona=8` — on-chain fact for type 8 as of step 8b, D-0077 — and `super-cannon-kona=9`). Other types skip factory lookup rather than guess (D-0055). For mapped types it reads `vm` and `absolutePrestate` from `DisputeGameFactory.gameArgs(gameType)` (clone-with-immutable-args tail). If `gameArgs` is empty it falls back to the implementation getters (older immutable layout). Either source must yield a non-zero VM and a non-zero prestate or the script exits. When `CHALLENGER_PRESTATE` is set, the script runs `cannon witness --input` on that file: a computed match proceeds, a computed mismatch refuses, and an inability to compute (unparseable version, `.json` artifact, etc.) warns and proceeds (D-0057). Bypass only if you mean it: `CHALLENGER_SKIP_PREFLIGHT=1`.

Spec: [`tasks/prd-phase-7-fault-proofs.md`](tasks/prd-phase-7-fault-proofs.md) US-073.

## Fork challenge demo (type 9)

`scripts/opu5-fork-challenge-demo.sh` is a fork-only rehearsal of the type-9 challenge loop. It starts an Anvil fork of public Sepolia at chain id 900852, runs `opu-u20-upgrade-sepolia.sh --fork`, and then does two phases. Phase A posts one honest type-9 game (`propose-loop -once`), warps past the 7200s clock, resolves it `DEFENDER_WINS`, warps past the 1800s finality delay, and closes it. That close is what moves `AnchorStateRegistry` off the last type-8 anchor. Phase B, only after that new anchor is on chain, starts `op-challenger` and posts one more honest type-9 game plus one false one (`create-bad-proposal-sepolia.sh`). The challenger must move on the false game and not on the honest one. After another clock warp the false game resolves `CHALLENGER_WINS` and the honest one `DEFENDER_WINS`. The false game never becomes the anchor, and `isGameClaimValid` stays false for it. Bonds are claimed with `claimCredit`.

The script refuses to sign unless its L1 is loopback and reports chain id 900852. Pids and logs stay under a temp `DATA_DIR`. On exit it deletes the key copy (`fork.env`). When the script created that temp dir itself, it deletes the dir too. It does not edit `.env.sepolia`, does not read a QuickNode URL, and does not stop or start the live stack. The live challenger stays stopped (D-0132 / D-0145). Operator decision OD-1 is fork only.

After the U20 upgrade the anchor stays on the old type-8 game until the first honest type-9 game is finalized and closed. A type-9 game copies that anchor when it is created, so no type-9 game can be disputed before the heal: the old sequence is an L2 block number, and the challenger treats it as a timestamp that is still before L2 genesis.

Measured wall time on this Mac: 4.5 minutes (263 seconds, 2026-10-29). Phase B waits if the safe head has not moved past the phase-A timestamp; that wait is capped at 25 minutes.

## Fault proofs: what this proved, and what I still trust (US-075)

On 2026-08-24 I ran both halves of a fault-proof dispute against the live chain 852 and watched them resolve the way the design says they should.

**The honest case (D-0082).** The stock proposer posted an ordinary output root; `op-challenger`, running the Kona prestate for game type 8, watched it and left it alone. Game 66 (`0xBEBDC78fA5BcBCfB9a31510036718eD8B6c27609`) ran its full clock with one claim and resolved DEFENDER_WINS. The challenger's only transactions were resolution bookkeeping — it never attacked a game it agreed with.

**The dishonest case (D-0083).** I posted a deliberately corrupted output root as the proposer (`create-bad-proposal-sepolia.sh`, double-gated so it can't fire by accident). The challenger detected it within three minutes, countered at depth 1 with the *true* root, and won: game 69 (`0xd39B5353e3A9bbc3547160407F1CE427E73B9349`) resolved CHALLENGER_WINS, and the false root never touched the anchor. Transactions: create `0xe669394f…55ac`, challenger counter `0x95fe72bb…7b36`, resolve `0x27afa0fd…9e32`.

**How to reproduce.** The honest case needs nothing beyond a running stock proposer and a running challenger — see [§ Phase 7 challenger (US-073)](#phase-7-challenger-us-073) above for the challenger's start/stop, its `OP_NODE_SAFEDB_PATH` prerequisite, and the small ETH balance it needs for a counter-claim bond.

The dishonest case is a one-shot tool. Stop the stock proposer first (it shares the proposer key), fire the bad proposal, then restart the proposer:

```bash
# 1. stop the stock proposer (shared PROPOSER_PRIVATE_KEY nonce)
kill "$(cat "$DATA_DIR/pids/op-proposer.pid")" && rm -f "$DATA_DIR/pids/op-proposer.pid"

# 2. post one deliberately corrupted output root (double-gated; PROPOSER_GAME_TYPE must be the respected type)
CONFIRM_BAD_PROPOSAL_SEPOLIA=1 I_UNDERSTAND_THIS_POSTS_A_FALSE_CLAIM=true   FORTEL2_ENV=.env.sepolia ./scripts/create-bad-proposal-sepolia.sh

# 3. restart the stock proposer so honest proposing resumes
FORTEL2_ENV=.env.sepolia ./scripts/06-start-proposer-sepolia.sh
```

The tool prints the game `index`, `proxy`, and create `tx`, then exits — it never keeps running. A pass looks like: the honest game resolves DEFENDER_WINS with the challenger silent; the bad game resolves CHALLENGER_WINS after the challenger posts a single counter-claim carrying the real output root. The challenger judges a game only once its L1 head postdates `OP_NODE_SAFEDB_PATH` being enabled.

**What this proved:** an independent party running `op-challenger` against this chain can catch a false state claim on the respected game type and defeat it permissionlessly, before it finalizes. That is the one thing fault proofs are for, and it now works here.

**What I still trust — this is not trustless yet:**

- **Sequencer honesty for ordering and liveness.** The fault proof only judges whether an output root is *correct*. It does nothing about a sequencer that censors or reorders transactions — that remains trusted. A won dispute stops a wrong state, not an unfair one.
- **Data availability.** Batches are posted as calldata to Sepolia L1. Derivation — and therefore any challenge — depends on that L1 history staying retrievable. On Sepolia I am trusting that; it is not a guarantee I control.
- **Key custody.** Proposer, challenger, and the ADMIN key that also holds L1ProxyAdminOwner and Guardian are single operator-held keys, not a multisig. Since 2026-11-30 (D-0176) the respected game is the permissioned type 5, which has no dispute window: a stolen proposer key **can** post a bad root that becomes usable for withdrawals after the 1800 s finality delay, and only a Guardian blacklist stops it. A stolen L1PAO/Guardian key can change the implementation or the respected game type outright. That is the sharpest remaining single point of failure.
- **The verifier still compares to my own node.** `derivation/` checks the chain against the operator's op-node, not against an independent trust-minimized source. A dispute I win proves *I* can win — it is not, by itself, independent verification for a counterparty. A counterparty who wants that assurance must run their own challenger, or wait for US-P7-005.

Phase 7 is complete as a demonstration. It is a bridge to a trust-minimized chain, not the destination.

