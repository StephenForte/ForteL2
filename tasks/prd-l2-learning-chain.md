# PRD: Learning L2 — Base-Style Optimistic Rollup

## Introduction

Build and operate a personal Ethereum L2 modeled on Base's architecture (the OP Stack). The strategy is **run first, rebuild later**: Phase 1 stands up the real production OP Stack against a local L1 devnet on a Mac mini, so the operator learns how a rollup actually works by running one. Later phases progressively replace individual OP Stack components (batcher, proposer, derivation) with from-scratch reimplementations, migrate the L1 to Sepolia, add remote replica nodes operated by friends, and eventually explore fault proofs and decentralized sequencing.

**Phases 1–8 are learning phases** — no real funds, no external users, no uptime commitments. **Phase 9 (tentative)** explores graduating the chain to Ethereum mainnet as a real L2; that decision is not locked and depends on completing earlier phases successfully and recruiting geographically distributed node operators.

**Phase 0 decision (locked):** Phase 1 uses **native binaries only** on this host. Kurtosis / Docker / OrbStack are out of scope here — OrbStack disrupted host networking during the Phase 0 spike (`tasks/spike-notes.md`). Native arm64 builds of `op-node` and `op-geth` were verified.

**Terminology note (used throughout):** Base-style rollups do not have PoS-style validators. The roles are:
- **Sequencer** — orders transactions and builds L2 blocks (op-node + op-geth or op-reth in sequencer mode)
- **Batcher** — compresses L2 transaction data and posts it to L1 (op-batcher)
- **Proposer** — posts L2 state output roots to L1 (op-proposer)
- **Replica / verifier node** — syncs the L2 by deriving it from L1 data (op-node + execution client in non-sequencer mode)

**Phase glossary (used throughout):**
- **Phase 7 (learning)** — fault proofs / op-challenger, per the roadmap table.
- **Redeploy gate** — the coordinated Sepolia (or mainnet) contract redeploy + network-wide wipe. An *event*, not a phase; it is the precondition for Phase 7 and for the mainnet pilot. It has its own prerequisites, which must be complete **before the announcement**, not merely before the redeploy — including that the deploy script pairs `ADMIN_PRIVATE_KEY` to `ADMIN_ADDRESS` before the wipe (F7-10) and refuses duplicate or absent/empty Phase 7 immutables (F7-11). `tasks/prd-phase-7-fault-proofs.md` § Operator sequence is the binding list. **Executed for Sepolia on 2026-08-22 (D-0068); steps 2–9 are complete and must not be re-run.** The gate above now describes only the *next* redeploy, the mainnet pilot.
- **Mainnet pilot (Phase 9 track)** — the D-0018 program in `tasks/prd-mainnet-pilot.md`.

## Goals

- Stand up a fully functioning OP Stack devnet (L1 + L2) on a single Mac mini using **native processes** (no containers on this host)
- Observe the full data pipeline: L2 block production → batch submission to L1 → state root proposal to L1
- Inspect the chain with `cast` / RPC tooling in Phase 1; DIY **pipeline viewer** in Phase 1c (+ mempool polish in 1d); Phase 6 adds a simple Blockchair-style **block viewer**; defer containerized explorers (Blockscout) to a much later stage
- Deploy and interact with a simple demo dApp on the L2
- Establish a phase roadmap that explicitly sequences: bridging, pipeline viewer, Phase 2 funding gate, Sepolia cutover (2a–2d done), Render replica (Phase 3 done), friend-operated nodes (3b), per-component reimplementation (batcher → proposer → derivation + block viewer), **then** optional native Mac L1 (3a), fault proofs, decentralized sequencer
- **(Tentative)** If learning phases succeed and friend-operated node network is established: explore graduating the chain to Ethereum mainnet as a real L2 (Phase 9)

## Phase Roadmap

| Phase | Scope | Status |
|---|---|---|
| **0** | Deployment-path spike: timeboxed test of Kurtosis `optimism-package` on Apple Silicon; decide Kurtosis vs. manual builds | **Done — verdict: manual builds** (OrbStack/Docker disrupted host networking; see `tasks/spike-notes.md`) |
| **1** | OP Stack devnet on Mac mini via **native binaries**: local L1 (Anvil), op-deployer, sequencer, batcher, proposer, demo dApp (genesis-funded accounts, no bridge); no Docker/Kurtosis on this host | **Done** — stack running; MetaMask guestbook verified; batcher 5‑min stop/restart observed |
| **1b** | Bridging: L1→L2 deposits via the Standard Bridge; L2→L1 withdrawals with a shortened challenge window (devnet config); **Phase 2 readiness gate** (new keys, separate deploy config, non-loopback review, sandbox/dry-run) | **Done** — deposit/withdraw scripts + US-012 docs/tripwires (operator runs against live stack) |
| **1c** | **Pipeline viewer**: loopback-only static UI showing sequencer / batcher / proposer / aggregate tx activity (not a full block explorer); hosted explorers remain deferred until non-loopback | **Done** — `viewer/` + `serve-viewer.sh` (US-013 / US-014); operator-verified on live stack |
| **1d** | **Viewer polish + Phase 2 funding gate**: L2 mempool signal on the pipeline viewer; Sepolia ETH harvest checklist + fresh keys (never Foundry defaults / never project-exposed keys); Blockchair-style block viewer deferred to Phase 6 | **Done** — Aggregate mempool + README US-016 faucet/key gate |
| **2a** | **Sepolia scaffold**: `.env.sepolia` tree, `deployments/sepolia/`, `FORTEL2_ENV` loader, split L1/L2 RPC asserts, agent-permission checklist; L2 chain ID **852**; public L1 RPC placeholders; **no on-chain spend** | **Done** — scaffold + docs |
| **2b** | Disposable `op-deployer apply` on Ethereum Sepolia + genesis/rollup under `deployments/sepolia/`; fund role addresses from harvest wallet | **Done** — L1 contracts on Sepolia; artifacts under `deployments/sepolia/`; 2026-07-22 deploy **pinned through Phase 6** (next redeploy = redeploy gate (Phase 7 / mainnet-pilot entry)) |
| **2c** | Start L2 against Sepolia L1 (no Anvil); short batcher/proposer run; deposit dry-run; calldata DA | **Done** — operator dry-run: L2 tip advances, batcher L1 tx, deposit 0.01 ETH |
| **2d** | Dedicated L1 RPC via **QuickNode** (env swap only; no redeploy). Render stays Phase 3 (L2 replica, not L1) | **Done** — runbook + `sepolia-rpc-check.sh` |
| **3** | Deploy a **replica node on Render** — stock `op-geth` + `op-node` verifier deriving from Sepolia L1 (safe/finalized path). Sequencer peering / tunnel optional stretch. Containers OK **on Render only** | **Done** — [fortel2-replica](https://github.com/StephenForte/fortel2-replica); operator-verified matching block hashes after fresh 2b cutover |
| **MR** | **Money rail (parallel):** SettlementOS onboards to chain **852** — see `tasks/prd-money-rail.md` + `deployments/rail-interface.json`. **SOS gate = now** (after 2c+3). Replica genesis republish still only on the redeploy gate (Phase 7 / mainnet-pilot entry) | **MR-0 done** (2026-08-04); **MR-1 done** (2026-08-13, D-0036); **MR-2 done** (2026-08-18, D-0045). MR-3/4/5 parked (D-0005) |
| **EL** | **op-geth → op-reth** (parallel; not a phase number). Spec `tasks/prd-op-reth-migration.md`. **Tasks 1–7 and 9 executed. Task 8 engineering landed; clean-room deploy unrun.** Evidence `tasks/spike-op-reth.md`, `tasks/task5-op-reth-cutover.md`. **Not** a Phase 7 wipe; do not set `karst_time`. Do not publish a new friend node on op-geth. **No geth rollback resource** after Task 9 (Render disk deleted; files return from git). **Task 9 friend-sync gate skipped, not met** (no friend has synced; two candidates expected week of 2026-09-21; operator chose to proceed). | **P:0 done** (2026-08-29) — Mini sidecar `--blocks 5` hash-matched replica; **Tasks 1–6 done — op-reth promoted 2026-09-08 (D-0122)**; Task 7 Render replica: **DONE — cut over to op-reth 2026-09-11 (D-0128)**; **Task 9 executed 2026-09-14 (fortel2-replica R-0019):** geth pserv + 50 GB disk and staging gateway deleted; public read re-verified `reth/v2.3.0-9384bc5` (recorded tip 982723 was a **stalled** head — 12.7 h replica outage from a corrupt PublicNode L1 header, recovered 2026-09-14; see PRD § Task 9). **R-0017 disk follow-up CLOSED** (reth disk 10 → 50 GB; Render has no 25 GB size). Friend Render path: fortel2-replica `RUNNING.md` § *On Render* (#58) |
| **OPU** | **OP contract upgrades (parallel; not a phase number):** Upgrade 20 (op-contracts v8, super-root dispute games, type 8 → 9) then Upgrade 21 (v9, ETHLockbox), in place: no redeploy, no wipe, no L2 hard fork. Spec `tasks/prd-op-upgrades-u20-u21.md`; D-0157. Rehearsed on an Anvil fork before any live `OPCM.upgrade()` | **Planned** — live contracts are v7.0.0 (measured 2026-10-29); OPU-0 / OPU-1 dispatchable |
| **3b** | **Friend-operated replica nodes**: recruit geographically distributed friends to run verifier nodes; onboard on **Sepolia testnet first**; proves distributed operation and shared infra ownership before any mainnet consideration | Planned — runbook `replica/FRIENDS.md`; recruiting operator-owned. Friend runbook is on **op-reth** since 2026-09-14 (`replica/FRIENDS.md`); the `fortel2-node` extraction was rejected — friends use stock `fortel2-replica` compose or **their own Render Private Service** (fortel2-replica R-0018 / #58). No friend has clean-synced yet (Task 9's skipped gate). |
| **4** | **Reimplement the batcher** from scratch (read L2 blocks, compress, frame, submit to L1; swap out op-batcher) — against the **pinned** Sepolia deployment; no redeploy | **Done** — `batcher/` + `USE_CUSTOM_BATCHER=1` opt-in; stock remains default (`tasks/prd-phase-4-batcher.md`) |
| **5** | **Reimplement the proposer** from scratch (compute/fetch output roots, submit to the L2OutputOracle / DisputeGameFactory; swap out op-proposer) — against the **pinned** Sepolia deployment; no redeploy | **Done** — `proposer/` + `USE_CUSTOM_PROPOSER=1` opt-in; stock remains default (`tasks/prd-phase-5-proposer.md`) |
| **6** | **Derivation / minimal sequencer** (read batches from L1, derive L2 blocks) **plus a simple Blockchair-style block viewer** (latest-blocks list → per-block detail) — against the **pinned** Sepolia deployment; accumulated L1 batch history is the derivation test data. Blockscout stays much later | **Done** (2026-08-04) — US-060 spike, US-061 verifier (901 + Sepolia 852 anchored window verified, golden fixture in CI), US-062 sequencer stub, US-063 block viewer |
| **3a** | **(Deferred)** Native Mac mini Sepolia L1 (geth/reth + consensus client, no Docker) — disk/sync heavy; not required for calldata DA. Was briefly labeled 2e; scheduled **after** Phases 4–6 unless QuickNode fails earlier | Future (optional) |
| **7** | **Fault proofs**: run op-challenger, exercise a dispute game manually against a deliberately bad proposal. **Precondition (summary — `tasks/prd-phase-7-fault-proofs.md` § Operator sequence is binding and complete):** coordinated Sepolia redeploy with deliberately chosen immutables (fault-game clocks, `preimageOracleChallengePeriod`, `proofMaturityDelaySeconds`, `disputeGameFinalityDelaySeconds` — minutes-to-hours scale; all six knobs in one sitting), **plus the Phase 7 *code* gate closed before the announcement — the deploy script able to emit the type-8 stanza, the CI Kona-prestate workflow, `kona-host` on the mini, the deploy script pairing `ADMIN_PRIVATE_KEY` to `ADMIN_ADDRESS` before spend or wipe (F7-10), and the deploy script refusing duplicate or absent/empty immutables (F7-11) (D-0056/D-0060/D-0065, step 0b). The stateVersion-8 Kona prestate itself is built and the type-8 game registered *after* the wipe, in a second apply at step 8b, because the prestate commits to the post-wipe `rollup.json` (D-0061/D-0063)**, + completed network reset across all replica operators. **Order:** `tasks/prd-phase-7-fault-proofs.md` § Operator sequence (`rail-interface.json` stays v6 until new proxies, then v7) | **In progress — the redeploy is DONE 2026-08-22 (D-0068), steps 2–9 complete; do not re-run them.** Step 10 (SOS recovery) is done 2026-08-22 (D-0069). Step 8b (type-8 game) is done 2026-08-24 (D-0077). Step 11 (valid game watched, unattacked) is done 2026-08-24 (D-0082). Step 12 (bad proposal defeated) is done 2026-08-24 (D-0083). Step 13 (closeout note) is done 2026-08-24 (D-0085) — **demonstration complete**. Spec `tasks/prd-phase-7-fault-proofs.md` (never execute a wipe from this row) |
| **8** | **Decentralized sequencer** exploration (multiple sequencer candidates, leader election) | Future |
| **9** | **Mainnet production (tentative)**: graduate the L2 to Ethereum mainnet as L1; real ETH for batcher/proposer gas; production key management; requires successful completion of earlier phases + committed friend-operated node network | Future (tentative — decision not locked) |
| **Pilot** | **Mainnet pilot (Phase 9 track)** — D-0018; see `tasks/prd-mainnet-pilot.md` | P7-0 leftovers expanded (US-P7-001..005); later blocks still unscoped |

Decision recorded: fault proofs deferred (Q4 = A). On a solo devnet with one trusted proposer there is no adversary; the challenge game is best learned after Phase 5, when output roots are understood from the inside.

Decision recorded: Phase 1 deployment path = **manual native builds** (Phase 0 verdict). No Docker Desktop, OrbStack, or Kurtosis on the operator's workstation.

Decision recorded (2026-07-22): the Phase 2b Sepolia deployment is **pinned through Phases 4–6** — no longer disposable. Phases 4–6 are client-side rebuilds against unchanged L1 contracts; no redeploy is needed or permitted during them, and the accumulating L1 batch history becomes Phase 6 derivation test data. The next redeploy is the **redeploy gate** (Phase 7 / mainnet-pilot entry) (current fault-game immutables, e.g. `faultGameMaxClockDuration=10`, are too short for a real dispute game and only change via redeploy).

## User Stories — Phase 0

### US-000: Deployment-path spike (timeboxed)
**Description:** As the operator, I want a short, disposable test of the Kurtosis `optimism-package` on the Mac mini so Phase 1 starts on a known-working path instead of discovering ARM issues mid-build.

**Acceptance Criteria:**
- [x] Timebox set at 2 hours; if Kurtosis path is not producing L2 blocks by then, record where it failed and stop
- [x] Attempted: Kurtosis CLI install + `optimism-package` launch with default config on Apple Silicon
- [ ] Recorded for each launched service: image architecture (arm64 native vs. amd64 under Rosetta) — this predicts Phase 1 stability and performance *(N/A — enclave never became stable; networking stop)*
- [x] Verdict written in `tasks/spike-notes.md`: **Kurtosis** or **manual builds**, with one paragraph of reasoning and the exact versions tested
- [x] Everything from the spike is torn down afterward (`kurtosis clean -a`); Phase 1 starts from a clean machine *(OrbStack quit + Kurtosis killed; daemon down so final `kurtosis clean -a` N/A)*
- [x] If Kurtosis fails: a 30-minute secondary check that op-geth and op-node build from source on ARM before committing to the manual path *(PASS — native arm64 binaries; see `tasks/spike-notes.md`)*

## User Stories — Phase 1

Phase 1 runs entirely as **native host processes** (launchd, shell scripts, or a process supervisor). No Docker Desktop, OrbStack, Kurtosis, or other container runtime on this workstation.

### US-001: Provision the Mac mini toolchain
**Description:** As the operator, I want all required tooling installed so the devnet can be built and run locally without containers.

**Acceptance Criteria:**
- [x] Go toolchain + `just` + `yq` installed (versions recorded; sufficient to rebuild monorepo Go binaries)
- [x] Optimism monorepo checked out at a pinned tag/commit; `just build-superchain-go` + native builds succeed for at least: `op-node`, `op-batcher`, `op-proposer`, and `op-deployer` (or equivalent deploy tooling)
- [x] L2 execution client built natively: **op-geth** (verified in Phase 0) and/or **op-reth** if Rust tooling is installed
- [x] Foundry installed (`cast --version` and `anvil --version` succeed)
- [x] A `README.md` in the project repo records exact versions of every tool and the pinned monorepo / op-geth tags
- [x] Explicitly documented: **no Docker/OrbStack/Kurtosis** on this host for Phase 1

### US-002: Launch the local L1 devnet
**Description:** As the operator, I want a local Ethereum L1 running so the L2 has a settlement layer I fully control.

**Acceptance Criteria:**
- [x] Local L1 via **Anvil** (Foundry) producing blocks as a native process (preferred for simplicity); native geth/reth acceptable if Anvil proves insufficient for op-deployer / blob needs
- [x] At least one prefunded L1 account with known private key, documented in `.env.example` (throwaway keys only — this is a devnet)
- [x] `cast block-number --rpc-url <L1_RPC>` returns increasing values
- [x] L1 RPC endpoint and chain ID documented in README
- [x] Start/stop is a process (script or documented command), not a container

### US-003: Deploy L1 rollup contracts and generate L2 genesis
**Description:** As the operator, I want the OP Stack L1 contracts deployed and an L2 genesis created so the rollup has its on-chain anchor.

**Acceptance Criteria:**
- [x] OP Stack L1 contracts deployed to the local L1 via **native `op-deployer`** (or documented Foundry/`op-chain-ops` equivalent) — OptimismPortal, SystemConfig, L2OutputOracle or DisputeGameFactory, Standard Bridge contracts
- [x] Contract addresses captured in a checked-in `deployments.json`
- [x] L2 genesis file includes at least 3 prefunded L2 accounts (this replaces bridging for Phase 1)
- [x] `rollup.json` / chain config present and its key fields (chain ID, block time, batcher/proposer addresses) explained in README in the operator's own words

### US-004: Run the sequencer stack
**Description:** As the operator, I want the execution client + op-node running as native processes in sequencer mode so the L2 produces blocks.

**Acceptance Criteria:**
- [x] L2 blocks produced at the configured block time (verify: `cast block-number --rpc-url <L2_RPC>` increases)
- [x] A simple ETH transfer between two prefunded L2 accounts confirms in an L2 block
- [x] Sequencer survives a restart (stop processes, restart, chain resumes from prior head — no re-genesis)
- [x] README documents which process plays which role (execution client = execution; op-node = consensus/derivation) and the `--l2.enginekind` value used (`geth` or `reth`)

### US-005: Run the batcher and verify data lands on L1
**Description:** As the operator, I want op-batcher posting L2 transaction data to L1 so I can see the DA pipeline that makes a rollup a rollup.

**Acceptance Criteria:**
- [x] Native `op-batcher` process running and submitting batch transactions to L1
- [x] At least one batch transaction located on L1 by inspecting the batcher address's transactions (`cast` query documented in README)
- [x] Written in README (own words, ~1 paragraph): what is inside a batch, and what "the L2 is derivable from L1" means
- [x] Observed and noted: what happens to batch submission when the batcher is stopped for 5 minutes, then restarted

### US-006: Run the proposer and verify output roots on L1
**Description:** As the operator, I want op-proposer posting state roots to L1 so withdrawals become possible later (Phase 1b) and I understand the trust model.

**Acceptance Criteria:**
- [x] Native `op-proposer` process running and submitting output roots on its configured interval
- [x] At least one output root read back from the L1 contract via `cast call` (command documented)
- [x] Written in README (own words): why the proposer is trusted in this setup, and what fault proofs would change (references Phase 7)

### US-007: Chain inspection without Blockscout
**Description:** As the operator, I want to inspect L2 blocks, transactions, and the demo contract without standing up a containerized explorer on this host.

**Acceptance Criteria:**
- [x] Documented `cast` / RPC recipes to: get block number, fetch a tx by hash, read contract storage/call, and list recent blocks (enough to find the US-004 test transfer)
- [x] Blockscout (and any docker-compose explorer stack) is **explicitly deferred** to a **much later** stage — requires containers; revisit only after Phase 8 learning goals / non-loopback policy allows a reachable RPC, or on a different machine / native single-binary (e.g. Otterscan)
- [x] If a non-Docker explorer is added later, it must run as a native process and stay LAN-only until the US-012 non-loopback review says otherwise
- [x] DIY **pipeline viewer** (ops dashboard, not a full explorer) is scoped to **Phase 1c**, after bridging so deposits/withdrawals are observable; a simple Blockchair-style **block viewer** is **Phase 6** (US-063)

### US-008: Deploy and use a demo dApp
**Description:** As the operator, I want a simple contract + minimal frontend on my L2 so the chain is demonstrably usable end to end.

**Acceptance Criteria:**
- [x] A simple Solidity contract (e.g., guestbook or counter) deployed to the L2 via Foundry (`forge create` or `forge script`)
- [x] Deployment tx hash and contract address recorded; readable via `cast` (Blockscout not required)
- [x] Minimal frontend (single static page, ethers.js/viem + injected wallet) can read state and send a write transaction to the L2 — served by a trivial native static server (e.g. `python -m http.server`) or opened as a local file
- [x] MetaMask (or equivalent) configured with the custom L2 network; config steps documented
- [x] Verify write path in MetaMask (operator browser; guestbook messages confirmed on-chain)

### US-009: Operator's runbook
**Description:** As the operator, I want start/stop/reset procedures documented so the devnet is reproducible after weeks away from it.

**Acceptance Criteria:**
- [x] Documented: cold start from nothing, clean shutdown, full reset/re-genesis — all as **process** start/stop (scripts preferred), never containers
- [x] Documented: where each component's logs live (files or stdout redirection) and one known-good log line per component to confirm health
- [x] A diagram (hand-drawn or mermaid) of the Phase 1 topology: L1 (Anvil), sequencer (op-node + EL), batcher, proposer, dApp, and the arrows between them

## User Stories — Phase 1b (Bridging)

### US-010: Deposit ETH from L1 to L2
**Description:** As the operator, I want to deposit ETH through the OptimismPortal/Standard Bridge so I understand how value enters an L2.

**Acceptance Criteria:**
- [x] ETH deposited from a fresh L1 account (not genesis-funded on L2) via the bridge contract
- [x] Balance appears on L2 for the corresponding address within the expected confirmation window
- [x] The deposit transaction traced on both sides: L1 bridge tx → L2 deposit tx (tx hashes recorded)
- [x] Written in README: how deposits differ from normal L2 txs (deposited transactions come via L1, cannot be censored by the sequencer)

### US-011: Withdraw ETH from L2 to L1
**Description:** As the operator, I want to complete a full withdrawal so I understand the prove/finalize flow and the challenge window.

**Acceptance Criteria:**
- [x] Devnet chain config uses a shortened finalization/challenge window (seconds–minutes, not 7 days); the config parameter changed is named in README
- [x] Full withdrawal executed: initiate on L2 → prove on L1 → finalize on L1 (three distinct transactions, hashes recorded)
- [x] Written in README: why mainnet uses 7 days, and what the honest-proposer assumption means without fault proofs

### US-012: Phase 2 readiness gate (before Sepolia)
**Description:** As the operator, I want Phase 1b to leave a hard gate before Phase 2 so local throwaway keys, loopback assumptions, and deploy config cannot accidentally follow the stack onto Sepolia.

**Acceptance Criteria:**
- [x] **New keys for any non-local chain:** document and enforce that Foundry/Anvil default mnemonic keys must never be funded or reused on Sepolia (or any public net). Scripts that broadcast fail closed when `L2_CHAIN_ID != 901` (local learning ID) if a known Foundry default private key is still configured
- [x] **Separate deploy config:** Phase 2 uses a distinct env/deploy artifact set (not a reused Phase 1 `.env` + `deployments/.deployer` tree). README names what is replaced: L1 contracts, L2 genesis/rollup, RPC URLs, chain IDs, funded accounts
- [x] **Non-loopback policy review:** before any RPC, batcher, proposer, or dApp bind/advertise moves off `127.0.0.1`/`localhost`, record an explicit go/no-go in README (what is exposed, to whom, auth model, and rollback). Default remains loopback-only until that review is written
- [x] **Sandbox / dry-run gate (not shadow mode):** Phase 2 cutover is validated on a disposable Sepolia deployment + dry-run scripts first; guestbook has no meaningful shadow mode — do not invent dual-write production shadowing
- [x] Agent-permission / tool-access audit (deferred from Phase 1) is scheduled as a Phase 2 prerequisite checklist item in README, not skipped

## User Stories — Phase 1c (Pipeline viewer)

Phase 1c comes **after** Phase 1b so the viewer can show bridge-related activity (deposits advancing the L2, proposer output roots enabling withdrawals) as well as the steady-state sequencer → batcher → proposer pipeline. It is an **ops / learning dashboard**, not a Blockscout/Etherscan replacement.

### US-013: Pipeline viewer UI
**Description:** As the operator, I want a polished, loopback-only **pipeline viewer** screen so I can watch sequencer block building, batcher L1 posts, proposer output activity, and aggregate L2 transaction throughput without standing up a full block explorer.

**Acceptance Criteria:**
- [x] A static frontend (same class as the guestbook: ESM, vendored ethers or equivalent, no bundler) is served on loopback only (e.g. `127.0.0.1`, assert via existing serve helpers)
- [x] The UI is named and documented as the **pipeline viewer** (not “explorer”)
- [x] Four live panels, each fed by L1/L2 RPC polls (no Docker indexer, no log-tail daemon required):
  1. **Sequencer** — L2 head / recent blocks, block interval, unsafe vs safe (and finalized if available) from `optimism_syncStatus` or equivalent
  2. **Batcher** — recent L1 submissions from the batcher address to the batch inbox (cadence + last tx hash / age)
  3. **Proposer** — recent output-root / dispute-game activity on L1 (last proposal age + pointer into DisputeGameFactory or equivalent)
  4. **Aggregate transactions** — L2 tx rate / empty vs non-empty blocks over a short rolling window
- [x] After a Phase 1b deposit and withdrawal, the operator can point at the viewer and relate: deposit → L2 inclusion / sync heads; withdrawal → need for proposer output before prove/finalize
- [x] README documents how to start the viewer, which RPCs it uses, and what each panel means in one short paragraph
- [x] Hosted / SaaS explorers (e.g. Ethernal) and containerized explorers (e.g. Blockscout) remain **out of scope** for Phase 1c — deferred until a non-loopback RPC is deliberately allowed (US-012 review) or a container-capable host is used; optional native single-binary explorers (e.g. Otterscan) may be noted but are not required to close 1c

### US-014: Pipeline viewer polish and runbook fit
**Description:** As the operator, I want the pipeline viewer to feel intentional (clear hierarchy, readable refresh, failure states) and to sit cleanly next to `status.sh` / the guestbook in the everyday runbook.

**Acceptance Criteria:**
- [x] Layout is a single composition with the four panels above — not a generic multi-widget “dashboard” cluttered with unrelated stats
- [x] RPC / process-down failures surface as plain status text (no silent stale panels); refresh cadence is visible or documented
- [x] Start path is a documented script or extension of existing serve helpers (loopback assert); stop does not require tearing down the chain
- [x] Topology / roadmap docs mention Phase 1c and the viewer’s place relative to guestbook vs deferred explorers
- [x] Visual hierarchy is deliberate (brand-first hero, live status, stage flow, readable metric panels) — still named **pipeline viewer**, not explorer

## User Stories — Phase 1d (Viewer polish + Phase 2 funding gate)

Phase 1d sits **between** the closed pipeline viewer (1c) and Sepolia cutover (2). It does **not** deploy to Sepolia. It hardens the local ops UI slightly and makes Sepolia funding / key hygiene an explicit gate so Phase 2 does not start underfunded or with project-exposed keys.

**Out of scope for 1d:** Blockchair-style latest-blocks + block detail pages (those land in **Phase 6**), hosted/container explorers, non-loopback RPCs, custom execution clients.

### US-015: Pipeline viewer mempool signal
**Description:** As the operator, I want a small **L2 mempool** readout on the pipeline viewer so I can see pending local txs (e.g. after MetaMask submit, before inclusion) without turning the viewer into a block explorer.

**Acceptance Criteria:**
- [x] Pipeline viewer shows L2 mempool summary from existing loopback EL RPC (e.g. `txpool_status` pending/queued counts; optional short pending-tx sample — **not** full mempool dump / search)
- [x] Signal lives in the existing composition (extend Aggregate or a slim fifth strip) — still one ops surface, not a multi-widget dashboard
- [x] RPC failure for mempool is isolated (same plain-status pattern as other panels); refresh cadence unchanged or documented
- [x] README notes what the mempool signal means vs Sequencer heads / Aggregate inclusion
- [x] Explicit non-goal remains: no Blockchair-like block list or block detail pages in 1d (scoped to **Phase 6** US-063); no address search / full tx explorer / Blockscout in 1d

### US-016: Sepolia funding + key harvest gate (before Phase 2)
**Description:** As the operator, I want a written funding and key checklist so I accumulate enough **Ethereum Sepolia** ETH on **fresh** keys that never touch this repo’s Foundry defaults or agent-visible `.env`, before Phase 2 deploy burns gas.

**Acceptance Criteria:**
- [x] README (or linked runbook section) states: **Base Sepolia ≠ Ethereum Sepolia** — L2 testnet balances cannot pay L1 Sepolia deploy/batcher gas
- [x] Documented target balances before Phase 2 start: **≥ ~0.5 ETH** Sepolia to attempt L1 contract deploy; **~1.0 ETH** recommended before running batcher+proposer for any sustained period (buffer for retries / gas spikes)
- [x] Operator generates **new** Sepolia keys **outside** this project tree (e.g. `cast wallet new` locally; private keys in a password manager or encrypted store — **never** committed, never pasted into agent chat, never written to `.env.example`)
- [x] Funding path documented: faucet(s) → operator-controlled harvest address → transfer only to the Sepolia deployer/batcher/proposer addresses when ready; project scripts continue to refuse Foundry defaults when `L2_CHAIN_ID != 901`
- [x] Phase 2 remains blocked until US-012 items + this funding floor are met; 1d does not run `op-deployer` against Sepolia

## User Stories — Phase 2a (Sepolia scaffold)

Phase 2a prepares a **separate** Sepolia env/deploy tree and hardens loaders/asserts. It does **not** broadcast to Sepolia. L2 learning chain ID on Sepolia is **852** (local Anvil L2 remains **901**).

### US-020: Separate Sepolia env + deploy tree
**Description:** As the operator, I want a distinct Sepolia configuration tree so Phase 1 Anvil artifacts and Foundry keys cannot be reused by accident.

**Acceptance Criteria:**
- [x] `.env.sepolia.example` exists with L1=11155111, L2=852, harvest address, role address placeholders, public L1 RPC placeholder, calldata DA, short delay knobs — **no private keys**
- [x] `deployments/sepolia/` exists (separate from `deployments/.deployer/`); `.deployer/` gitignored
- [x] Root `.gitignore` includes `.env.sepolia` and `deployments/sepolia/.deployer/`
- [x] README documents: copy example → `.env.sepolia`, generate keys offline, fund roles from harvest later (2b)

### US-021: FORTEL2_ENV loader + Sepolia RPC asserts
**Description:** As the operator, I want scripts to load `.env.sepolia` explicitly and allow a remote L1 RPC while keeping L2 on loopback.

**Acceptance Criteria:**
- [x] `scripts/lib.sh` respects `FORTEL2_ENV` (basename or absolute path); missing file fails closed
- [x] `assert_l2_loopback_urls` / `assert_sepolia_rpc_urls` / `assert_remote_l1_rpc_url` exist; Phase 1 keeps `assert_local_rpc_urls` (L1+L2 loopback)
- [x] Foundry default keys still refused when `L2_CHAIN_ID != 901` (including 852)
- [x] `scripts/test-helpers.sh` covers Sepolia asserts + `FORTEL2_ENV` load

### US-022: Agent-permission audit checklist (before funded keys)
**Description:** As the operator, I want a written agent/tool access audit before any Sepolia private key exists in a file an agent might read.

**Acceptance Criteria:**
- [x] README checklist: (1) no cloud agent with repo secrets for funded keys, (2) CODEOWNERS review still required for `start_bg`/`stop_bg`, (3) Foundry tripwire on for non-901, (4) never paste keys into chat, (5) `.env.sepolia` stays local/gitignored
- [x] AGENTS.md notes Phase 2a scaffold is in-scope when asked; agents must not request private keys

## User Stories — Phase 2b / 2c / 2d

### US-023: Disposable Sepolia L1 contract deploy (Phase 2b)
**Description:** As the operator, I want a one-shot `op-deployer apply` against Ethereum Sepolia writing artifacts under `deployments/sepolia/`.

**Acceptance Criteria:**
- [x] `scripts/sepolia-fund-check.sh` shows role balances + recommended floors; does not print private keys
- [x] `scripts/02-deploy-contracts-sepolia.sh` requires `FORTEL2_ENV=.env.sepolia`, refuses Foundry defaults, refuses writing Phase 1 `deployments/deployments.json`
- [x] Role addresses funded from harvest; ADMIN ≥ ~0.70 ETH before apply (operator action)
- [x] Intent: `fundDevAccounts=false`, L2 chain id 852, learning-short portal delays (`faultGameClockExtension` + `faultGameMaxClockDuration`)
- [x] `deployments/sepolia/deployments.json` + genesis/rollup produced; Phase 1 tree untouched; gas spend recorded
- [x] Deploy is disposable (safe to abandon and redeploy) — *design-time criterion; superseded 2026-07-22: the current deploy is **pinned through Phase 6**, next redeploy is the redeploy gate (Phase 7 / mainnet-pilot entry)*

### US-024: Sepolia-backed L2 dry-run (Phase 2c)
**Description:** As the operator, I want the sequencer/batcher/proposer running against Sepolia L1 long enough to confirm batches and one deposit.

**Acceptance Criteria:**
- [x] No Anvil; `FORTEL2_ENV=.env.sepolia`; L2 loopback only
- [x] Calldata DA; public L1 RPC acceptable for short run
- [x] L2 blocks advance; at least one batcher L1 tx; one L1→L2 deposit dry-run
- [x] Runbook for stop without wiping Phase 1 datadir

### US-025: Dedicated L1 RPC via QuickNode (Phase 2d)
**Description:** As the operator, I want to swap the public Sepolia RPC for a QuickNode endpoint by changing env URLs only, so batcher/proposer polling is not rate-limited.

**Acceptance Criteria:**
- [x] README documents QuickNode as drop-in `L1_RPC_URL` upgrade (create endpoint → paste HTTPS URL into `.env.sepolia` → restart Sepolia L2; **no redeploy**)
- [x] `scripts/sepolia-rpc-check.sh` verifies `L1_RPC_URL` reaches chain **11155111** and returns a block number (does not print API keys if embedded in URL — redacts query/path secrets in logs)
- [x] Render explicitly **not** used for L1 Sepolia (Phase 3 = L2 replica only)
- [x] Native Mac mini Sepolia L1 **deferred** to Phase **3a** (optional; after Phases 4–6 unless RPC forces earlier) — not in 2d scope

### US-026: Native Mac mini Sepolia L1 (Phase 3a — deferred until after Phases 4–6)
**Description:** As the operator, I may later run a native Sepolia execution + consensus client on the Mac mini (no Docker) if hosted RPC limits or learning goals require it. (Formerly labeled Phase 2e.)

**Acceptance Criteria:**
- [ ] Out of scope until explicitly started; prefer **after Phases 4–6** unless QuickNode/public RPC becomes unusable earlier
- [ ] Would require EL + CL sync (large disk), `L1_RPC_URL=http://127.0.0.1:…`, and likely a real `L1_BEACON_URL` if leaving calldata/beacon-ignore
- [ ] Must not reintroduce Docker/OrbStack on this host

## User Stories — Phase 3 (Render L2 replica)

Phase 3 deploys a **stock** verifier on Render. Primary sync is **L1 derivation** from Sepolia (same `rollup.json` / genesis as Phase 2b) — no Mac mini port exposure required for safe/finalized heads. Sequencer P2P / tunnel is optional stretch (US-032). Containers are allowed **on Render**; the Mac mini stays native-only.

### US-030: Replica artifact pack + local verifier smoke
**Description:** As the operator, I want a checked-in recipe that packages Sepolia genesis/rollup for a verifier and a local (non-Render) smoke path so the Docker compose file is proven before cloud spend.

**Acceptance Criteria:**
- [x] Verifier package published as separate repo [fortel2-replica](https://github.com/StephenForte/fortel2-replica) (root Dockerfile + compose + baked genesis/rollup) for Render and friend clones
- [x] `scripts/pack-replica-artifacts.sh` copies `deployments/sepolia/.deployer/{genesis,rollup}.json` into `replica/config/` (gitignored) for publishing into that repo
- [ ] Documented local `docker compose` up smoke on a Docker-capable host (see fortel2-replica README; not required on the Mac mini) *(N/A — no container runtime on this host per the Phase 0 verdict; smoke covered on Render)*
- [x] Verifier has `--sequencer.enabled=false`; no batcher/proposer on the replica

### US-031: Render deploy + sync verification
**Description:** As the operator, I want the verifier running on Render against Sepolia L1 long enough to confirm safe L2 head advances and matches the Mac mini sequencer’s safe head within a documented lag.

**Acceptance Criteria:**
- [x] Render Blueprint / runbook lives in fortel2-replica (`render.yaml`, root Dockerfile); `L1_RPC_URL` from Render secrets (QuickNode); never commit API keys
- [x] Replica HTTP RPC may be private (Render private network / auth) — public unauthenticated L2 RPC is a deliberate go/no-go (defaults to **private** / restricted)
- [x] `scripts/replica-sync-check.sh` compares replica `optimism_syncStatus` (or EL block) to the Mac mini Sepolia sequencer safe/unsafe heads; exits non-zero on stuck sync
- [x] README Phase 3 section points at fortel2-replica; tear-down does not touch Phase 1/`data-sepolia` sequencer datadir
- [x] Mac mini L2 binds stay loopback; Phase 3 does **not** flip US-012 non-loopback for the sequencer
- [x] Operator: service live on Render + sync verified (matching L2 block hashes vs Mac after fresh Phase 2b cutover; Shell/`geth attach` comparison — private service cannot use public `replica-sync-check.sh` without a proxy)

### US-032: Optional sequencer peering via tunnel (stretch)
**Description:** As the operator, I may later expose unsafe-head gossip from the Mac mini sequencer to the Render replica via Tailscale/cloudflared if L1-only lag is too painful for demos.

**Acceptance Criteria:**
- [ ] Out of scope for closing Phase 3 core (US-030/031); document as optional follow-up
- [ ] If pursued: tunnel only (no raw public bind of sequencer Engine/P2P on the Mac mini without a fresh US-012 review)
- [ ] Replica can follow unsafe head with documented lag vs L1-only mode

## User Stories — Phase 3b (Friend-operated verifier nodes)

Friends run the same stock verifier as Phase 3 Render. Docker is allowed **on their machines**. No Sepolia redeploy. Recruiting is operator-owned.

### US-033: Friend runbook
**Description:** As a friend, I want a self-contained runbook so I can derive chain 852 from Sepolia L1 without operator keys or a meeting.

**Acceptance Criteria:**
- [x] `replica/FRIENDS.md` exists and points at [fortel2-replica](https://github.com/StephenForte/fortel2-replica) + `RUNNING.md`
- [x] Documents: Docker Compose quick start, chain id `0x354`, ~3 min lag, nightly sequencer sleep, no keys, redeploy-gate wipe order
- [x] README Phase 3 section links the runbook
- [ ] Operator: at least one friend completes the quick start without a private walkthrough *(operator-owned)*

### US-034: Two geographically distributed verifiers
**Description:** As the operator, I want two friend-operated verifiers in different regions matching Mac block hashes so distributed operation is real before any mainnet talk.

**Acceptance Criteria:**
- [ ] ≥2 friend (or friend-owned VPS) verifiers, different regions
- [ ] Each reports `safe_l2` number+hash that matches the Mac sequencer
- [ ] Both are on the redeploy-gate notify list
- [ ] No operator role keys left on friend machines

## User Stories — Phase 6 (Derivation / minimal sequencer + block viewer — scaffold)

Phase 6 has two tracks:

1. **Derivation / sequencer rebuild** — replace (parts of) the rollup derivation path and/or a minimal sequencer using the **OP Stack specs** and the running reference stack as the oracle. **Phase 3 does not require this** — a Render replica uses stock `op-geth`/`op-reth` + `op-node` in verifier mode.
2. **Simple block viewer** — a loopback static UI in the spirit of [Blockchair Optimism blocks](https://blockchair.com/optimism/blocks) (latest first) with drill-down to a per-block page like [Blockchair block detail](https://blockchair.com/optimism/block/2). Complements the Phase 1c pipeline viewer; it is **not** a full explorer and **not** Blockscout.

**Deployment constraint (applies to Phases 4–6):** all work runs against the **pinned** 2026-07-22 Sepolia deployment. Acceptance for Phases 4–6 must **not** include or permit a Sepolia redeploy — the rebuilds target unchanged L1 contracts, and the pinned deployment's accumulated batch history is the derivation test data. Redeploy is the redeploy gate (Phase 7 / mainnet-pilot entry).

Before derivation implementation starts, either expand US-060–062 in-place **or** spin out a dedicated PRD (recommended if splitting EL vs `op-node`-shaped work). The block viewer (US-063) can ship independently of the derivation track.

### US-060: Spec-aligned derivation spike
**Description:** As the operator, I want a timeboxed spike that reads L1 batches for this learning chain and derives a short L2 span offline, so Phase 6 scope is grounded in the real frame/channel format—not guesswork.

**Acceptance Criteria:**
- [x] Spike notes cite ethereum-optimism/specs sections used (batch/frame/channel, derivation pipeline stages)
- [x] Tooling can decode at least one real batch from the Phase 1/2 L1 history and relate it to known L2 blocks from the reference `op-node`
- [x] Explicit decision: implement a **verifier-only** derivation tool first vs a **block-building sequencer** stub; recorded in spike notes (`D-T2-1`)
- [x] Non-goal for the spike: production performance, P2P, full EVM reimplementation

### US-061: Minimal derivation verifier (replace op-node verifier path for a demo window)
**Description:** As the operator, I want a from-scratch (or substantially custom) derivation verifier that can advance a safe/unsafe head over a bounded window by reading L1, comparable to `optimism_syncStatus` from reference `op-node`.

**Acceptance Criteria:**
- [x] Separate binary/crate/module with its own README; does not patch upstream `op-node` in place for the learning demo
- [x] Inputs: L1 RPC + rollup config / batch inbox / deposit contract addresses from the active deploy tree
- [x] Outputs: derived L2 block numbers / hashes for a documented window; mismatch vs reference `op-node` is detectable and logged
- [x] Runbook: how to start reference stack, run custom verifier, interpret diffs
- [x] Safe to run alongside Phase 1/2 stack on loopback without replacing sequencer until US-062

### US-062: Optional minimal sequencer stub (after verifier)
**Description:** As the operator, I want an optional next step that builds L2 blocks (sequencer path) only after the verifier path is trustworthy, so sequencing complexity does not block derivation learning.

**Acceptance Criteria:**
- [x] Sequencer stub is explicitly gated on US-061 acceptance *(D-0009 operator approval; builds on merged US-061)*
- [x] Engine API integration target named (`op-geth` or `op-reth`) with `--l2.enginekind` equivalent documented *(`op-geth` / `geth`; FCU V3 + getPayload V4/V3 + newPayload V4/V3)*
- [x] Can produce at least N consecutive L2 blocks that the reference verifier (or US-061 tool) can follow *(N≥10 empty blocks on isolated EL; follow-validate via rebuilt attrs + L1-info match, D-T6-2)*
- [x] Clear kill switch: revert to stock `op-node` sequencer without re-genesis if possible; else documented reset procedure *(reference never displaced — stop stub + wipe `$DATA_DIR/l2/sequencer-stub-op-geth`)*
- [x] Out of scope unless separately approved: full tx-pool policy parity, P2P block gossip, decentralized sequencing (Phase 8)

### US-063: Simple Blockchair-style block viewer
**Description:** As the operator, I want a small loopback **block viewer** so I can browse L2 blocks newest-first and open a single block’s detail page—enough to inspect height, hash, timestamp, tx count, and basic tx rows—without standing up Blockscout or a full Etherscan clone.

**Reference shape (keep it simple):**
- List view ≈ [blockchair.com/optimism/blocks](https://blockchair.com/optimism/blocks) — table of recent blocks, **sorted by latest**
- Detail view ≈ [blockchair.com/optimism/block/2](https://blockchair.com/optimism/block/2) — one block’s header fields + its transactions

**Acceptance Criteria:**
- [x] Loopback-only static UI (same constraints as the pipeline viewer: client-side RPC polls, no indexer DB, no containers)
- [x] **Blocks list** page: recent L2 blocks newest-first (height, hash/short hash, timestamp, tx count at minimum); paginate or “load more” is enough — no search required
- [x] **Block detail** page/route: given a block number (or hash), show header fields + a simple list of txs in that block (hash, from/to if available, value or type)
- [x] Works against local L2 **901** and Sepolia L2 **852** via existing `FORTEL2_ENV` / viewer-config pattern *(operator-verified live on both chains 2026-08-04: list + block detail render, deposit-tx rows populated — closes the R1/F1 visual check too)*
- [x] Documented as the **block viewer** (distinct from the Phase 1c **pipeline viewer**); README links both
- [x] Explicit non-goals for Phase 6: address pages, token/NFT views, full-text / advanced search, contract verification UI, hosted SaaS explorers
- [x] **Blockscout** (and any docker-compose explorer stack) remains **out of scope** for Phase 6 — deferred to a much later stage (post–Phase 8 / when non-loopback + containers are deliberately allowed)

## Functional Requirements

- FR-1: The system must run the unmodified OP Stack (`op-node`, `op-batcher`, `op-proposer`, plus a supported execution client — `op-geth` and/or `op-reth`) — no forks or custom patches in Phase 1
- FR-2: The L1 must be a local devnet chain fully controlled by the operator; no public networks in Phase 1
- FR-3: All Phase 1 components must run as **native binaries/processes** on a single Apple Silicon Mac (this workstation). **No Docker Desktop, OrbStack, Kurtosis, or other container runtime** for Phase 1 on this host
- FR-4: The L2 must use a distinct chain ID not colliding with any public chain
- FR-5: L2 accounts must be funded via genesis allocation in Phase 1; the bridge is not used until Phase 1b
- FR-6: Batch data and output roots must be independently verifiable on L1 using `cast` commands documented in the runbook
- FR-7: Chain inspection for Phase 1 is via documented `cast`/RPC recipes. Phase 1c adds a DIY loopback **pipeline viewer**; Phase 1d may add a small L2 mempool signal. Phase 6 adds a simple Blockchair-style **block viewer** (latest blocks → block detail; US-063). Full explorers (hosted SaaS such as Ethernal, or containerized such as Blockscout) are not required on this host and stay deferred to a much later stage
- FR-8: The demo dApp must perform at least one read and one write against the L2 through a browser wallet
- FR-9: All keys used are throwaway learning keys; nothing in the repo may ever hold value. Phase 2+ keys are generated outside the project and never committed
- FR-10: Every phase boundary in the roadmap table must be preserved in this document as phases complete (edit status column, don't delete rows)
- FR-11: L1 contract deployment and L2 genesis generation must use native tooling (`op-deployer` or documented equivalent), not Kurtosis-generated artifacts
- FR-12: Before Phase 2, Foundry/Anvil default keys must be rejected for any `L2_CHAIN_ID` other than the local learning ID (901); Phase 2 must use a separate deploy/env tree and an explicit non-loopback policy review (US-012); Phase 1d adds the Sepolia ETH funding floor checklist (US-016); Phase 2a scaffolds `.env.sepolia` + L2 chain **852**
- FR-13: Phase 3 replica uses unmodified OP Stack EL + `op-node` (verifier). Custom derivation/sequencer work is Phase 6 (US-060–062), optionally a separate PRD; the Phase 6 block viewer is US-063

## Non-Goals (Out of Scope for Phase 1 / 1b / 1c / 1d / 2a)

- No Docker Desktop, OrbStack, Kurtosis, docker-compose, or other container runtime on this workstation (Phase 0 verdict)
- No Blockscout (or other containerized explorer) on this host in Phase 1 / 1b / 1c / 1d / 2a / 4–6 — Blockscout is a **much later** stage (post–Phase 8 / when non-loopback + containers are deliberately allowed)
- No hosted / SaaS block explorers (e.g. Ethernal) against this stack until the US-012 non-loopback policy review allows a reachable RPC (hosted explorers cannot see `127.0.0.1`)
- No full address/tx search explorer and no Blockchair-style “latest blocks” pages in Phase 1c / 1d — those pages are **Phase 6** (US-063); the early deliverable is a **pipeline viewer** (+ mempool signal), not Etherscan/Blockscout feature parity
- No Sepolia cutover in Phase 1d (funding/key prep only); Phase **2a** is scaffold only (no `op-deployer apply` / no funded broadcast); deploy is **2b**
- No QuickNode required in 2a–2c (public RPC OK); Phase **2d** documents QuickNode upgrade; native Mac L1 is **3a (deferred after 4–6)**; Render is Phase 3 L2 replica only (never L1)
- No node on Render or any remote infrastructure until Phase 3
- No custom/reimplemented batcher, proposer, or derivation — Phases 4–6
- No Sepolia redeploy during Phases 4–6 — the 2026-07-22 Phase 2b deployment is **pinned**; redeploy happens only as the redeploy gate (Phase 7 / mainnet-pilot entry) (new immutables + coordinated network reset)
- No custom execution client required for Phase 3 (stock op-geth/op-reth)
- No fault proofs, op-challenger, or dispute games (Phase 7)
- No decentralized or shared sequencing (Phase 8)
- No ERC-20 bridging (ETH only in Phase 1b)
- No public RPC exposure, no external users, no uptime targets
- No alt-DA (blobs vs. calldata tuning is fine to observe, but no EigenDA/Celestia experiments)
- No mainnet in **learning phases (1–8)**; Phase 9 mainnet is **tentative** and gated on successful distributed operation with friend-operated nodes
- Phase 6 block viewer is **not** address search, token pages, contract verification, or Blockscout — keep the Blockchair-shaped list + detail only

## Technical Considerations

- **Deployment path (locked):** Phase 1 is **manual native builds**. Kurtosis + `optimism-package` was attempted in Phase 0 and abandoned on this host (OrbStack killed networking). Build from the optimism monorepo + op-geth (and optionally op-reth) using Go/`just`/`yq`; orchestrate with shell scripts. The monorepo's old `make devnet-up` flow remains deprecated — do not rely on it; use `op-deployer` + process scripts instead.
- **op-node build prerequisite:** `just build-superchain-go` must run before Go binaries that `//go:embed` `superchain-configs.zip` will compile (needs `yq`, `zip`, and the `superchain-registry` submodule). Documented in `tasks/spike-notes.md`.
- **Execution client choice:** Phase 0 verified **op-geth** on arm64. Upstream is moving public networks to **op-reth** (op-geth end-of-support for Karst-era mainnets). For a private learning L1/L2, op-geth is acceptable in Phase 1; prefer op-reth if/when Rust tooling is installed, and set `--l2.enginekind` accordingly.
- **Apple Silicon:** native `darwin/arm64` binaries only — no Rosetta container emulation path.
- **Resources:** without Blockscout/Postgres, RAM needs are modest (Anvil + op-node + EL + batcher + proposer + optional static pipeline / block viewers). Keep logs on disk with rotation so long runs stay manageable.
- **Pipeline viewer (Phase 1c / 1d):** prefer client-side RPC polls against existing loopback L1/L2 endpoints (same pattern as the guestbook). Do not introduce an indexer DB or container stack. Phase 1d may add `txpool_*` mempool signals; Blockchair-style block list/detail lands in **Phase 6** (US-063).
- **Block viewer (Phase 6):** same static loopback pattern as the pipeline viewer. Newest-first blocks list + expandable/navigable per-block page. No indexer, no Postgres, no Blockscout. Can share serve/config helpers with `viewer/` or live as a sibling static app — decide at implementation time.
- **Explorer deferral:** Blockscout / hosted SaaS explorers need containers and/or a non-loopback RPC. Both wait until a **much later** stage (after Phase 8 learning goals, or when US-012 explicitly allows non-loopback). Optional native single-binary explorers (e.g. Otterscan) remain an open later choice, not a Phase 6 requirement.
- **L1 / blobs open question:** Anvil may or may not cover every batcher DA mode (calldata vs 4844 blobs). If blobs are required and Anvil cannot provide them, fall back to native geth/reth as L1 — still no containers.
- **Phase 2 dependency:** the local-L1 contract deployment in Phase 1 does not carry to Sepolia; Phase 2 is a fresh contract deployment and fresh L2 genesis (L2 chain ID **852**). The Phase 1 chain will not "migrate" — it gets replaced. Structure the runbook so redeployment is cheap. Phase 1d US-016 funding floor applies before cutover; 2a scaffolds the env tree; 2b spends gas.
- **Phase 3 note:** a Render replica may use containers *on Render*; that does not reintroduce Docker on this Mac mini for Phase 1. Replica = stock EL + `op-node` verifier. Custom client/derivation is Phase 6.
- **Phase 4–6 dependency:** the OP Stack's rollup node exposes RPCs (`optimism_syncStatus`, etc.) and the spec repo (ethereum-optimism/specs) defines batch/frame formats — reimplementation phases should target the spec, using the running stack as the reference implementation to diff against. Phase 6 derivation may be split into a separate PRD before coding starts; the Phase 6 **block viewer** (US-063) is independent of that split. All three phases run against the **pinned** 2026-07-22 Sepolia deployment (unchanged L1 contracts, no redeploy) — keeping it accumulates months of real batch history on L1, which is exactly the Phase 6 derivation test data.
- **Phase 3b (friend-operated nodes):** friends run stock `op-geth`/`op-reth` + `op-node` verifiers, same as Phase 3 Render replica. Docker is acceptable **on their machines** (the "no containers" rule is for this workstation in Phase 1). Onboarding docs should be self-contained; consider a dedicated runbook or README section. Start on Sepolia so mistakes cost only testnet ETH.
- **Phase 9 (mainnet — tentative):** requires a hosted L1 RPC (QuickNode, Alchemy, or similar) for Ethereum mainnet rather than a local node. Batcher/proposer keys need production-grade management (hardware wallet, multisig for admin). Monthly ETH budget depends heavily on blob fee market and L2 activity — estimate after Phase 2 Sepolia experience. Fault proofs (Phase 7) significantly improve trust model but may not be strictly required for a low-stakes personal L2.
- **GO-2026-6278 tracked and accepted (2026-11-30, D-0177):** `gorilla/websocket` stays at v1.5.3 in `batcher/`, `proposer/`, and `derivation/`; the advisory's only fix is an unreleased upstream commit. `govulncheck` reports this one finding per module.
- **GO-2026-5932 closed (2026-11-06):** `golang.org/x/crypto` in `batcher/`, `proposer/`, and `derivation/` is pinned to `v0.58.1-0.20261009181718-2f1f834330b2`, the untagged pseudo-version that drops `openpgp` ([pkg.go.dev/vuln/GO-2026-5932](https://pkg.go.dev/vuln/GO-2026-5932)). No `v0.58.1` tag exists, and `v0.58.0` still contains `openpgp`, so the pin must stay on that pseudo-version. `github.com/klauspost/compress` is v1.20.3 (GO-2026-6865 / GHSA-fpmh-frq8-7rj8, fixed in v1.20.2). Neither path is imported here. On each Go dep bump re-run `govulncheck`; never add `openpgp` imports — use ProtonMail/go-crypto if OpenPGP interoperability is ever needed. Operator-facing note: `README.md` → Tracked dependency advisories.

## Success Metrics

- Cold start to producing L2 blocks in under 30 minutes using only the runbook
- The full pipeline demonstrable in one sitting: L2 tx → batch on L1 → output root on L1, each step shown with a `cast` command
- Operator can explain, without notes, what each of the four OP Stack components does and what breaks when each one stops
- Phase 1b: one deposit and one full withdrawal completed with all tx hashes recorded
- Phase 1c: pipeline viewer shows live sequencer / batcher / proposer / aggregate tx panels on loopback; operator can narrate a deposit→batch→propose path from the screen
- Phase 1d: mempool signal visible on the viewer; operator has ≥ ~1.0 Sepolia ETH (or documented floor) on fresh keys before Phase 2
- Phase 2a: `.env.sepolia.example` + `deployments/sepolia/` + `FORTEL2_ENV` / Sepolia RPC asserts; L2 chain ID 852; no Sepolia broadcast
- Phase 6 (done 2026-08-04): custom verifier derives a bounded window that matches reference `op-node`; block viewer shows latest L2 blocks and a per-block detail page on loopback
- Phase 7 (when started): see `tasks/prd-phase-7-fault-proofs.md` — one honest game watched, one bad game challenged, coordinated wipe with matching replica hashes
- Phase 3b (when started): at least 2 friend-operated verifier nodes syncing successfully on Sepolia; nodes in different geographic regions (e.g. different continents or distant cities)
- Phase 9 (if pursued): L2 producing blocks on Ethereum mainnet with stable batcher/proposer operation; friend-operated nodes syncing mainnet L2; monthly ETH burn within documented budget

## Open Questions

- Blob transactions vs. calldata for the batcher on Anvil — if Anvil lacks 4844, use calldata-only batches in Phase 1 or switch L1 to native geth/reth?
- L2 block time: 2s (Base-like) or slower to make log-watching easier while learning?
- op-geth vs op-reth for Phase 1 EL — stick with verified op-geth, or invest in Rust tooling for op-reth now?
- After non-loopback is allowed (much later): hosted explorer (e.g. Ethernal) vs Blockscout vs native single-binary (e.g. Otterscan) vs staying on `cast` + pipeline/block viewers only?
- ~~Phase 3b: what is the minimum number of friend-operated nodes for meaningful geographic distribution? How do friends run nodes — Docker on their machines, or cloud VPS?~~ — **resolved 2026-08-18:** minimum **2** nodes in **different regions** (existing success metric). Docker on their laptop **or** a VPS are both fine; stock `fortel2-replica` compose either way.
- ~~Phase 3b: how are friend node operators onboarded? Runbook + sync call, or more formal documentation?~~ — **resolved 2026-08-18:** self-contained runbook [`replica/FRIENDS.md`](../replica/FRIENDS.md). Optional sync call is courtesy, not required. Recruiting remains operator-owned (US-034).
- Phase 9: what is the monthly batcher/proposer ETH budget that makes mainnet viable? (Depends on blob fees and activity level)
- Phase 9: fault proofs (Phase 7) required before mainnet, or acceptable to launch with trusted proposer + upgrade path?
- Phase 9: legal/regulatory considerations for operating a public L2?

### Resolved decisions

- **MR-0 closeout (2026-08-04):** `deployments/rail-interface.json` v1 + SOS/replica lifecycle docs verified; SettlementOS may integrate on chain **852** now. Remaining MR-1/MR-2 work (deploy + settle demo) lives in the SOS repo.
- **Parallel-integration program (D-0017):** Learning-chain Phases 0–6 and money-rail ForteL2 in-scope work closed and operator-verified live; remaining roadmap is future work outside that plan.
- **Explorer path (Phase 1c):** DIY **pipeline viewer** on loopback after bridging (US-013 / US-014). Operator-verified on live stack.
- **Phase 1d scope:** mempool signal + Sepolia funding/key gate only. Blockchair-style latest blocks/detail **deferred to Phase 6** (US-063), not 1d.
- **Phase 6 block viewer (2026-07-24):** simple Blockchair-shaped UI — latest-blocks list + per-block detail — on loopback via RPC polls. **Blockscout** and full explorers stay **much later** (post–Phase 8 / non-loopback + containers).
- **Phase 6 block viewer location (D-0003):** sibling static app under `blocks/` (not a `viewer/` route).
- **Phase 6 derivation PRD (D-0004):** spin out US-060–062 into `tasks/prd-phase-6-derivation.md` before US-061 coding.
- **Phase 3 Render MVP sequencing (resolved for MVP):** L1-derived verifier first (US-030/031); sequencer peering only via tunnel if needed (US-032 stretch). No raw port-forward of Mac mini sequencer.
- **Phase 3 vs Phase 6:** Render replica uses **stock** OP Stack EL + `op-node` verifier. Custom derivation/sequencer is **Phase 6** (optional separate PRD); block viewer is Phase 6 US-063.
- **Sepolia funding:** Base Sepolia balances do not count; target ~**1.0 ETH** on Ethereum Sepolia before sustained Phase 2 batcher/proposer; ~**0.5 ETH** minimum to attempt deploy. Keys generated **outside** this repo; never Foundry defaults; never paste private keys into agent chats.
- **Phase 2 sub-phases:** **2a–2d done** (scaffold → disposable deploy → Sepolia L2 dry-run → QuickNode RPC path). Learning L2 chain ID = **852**.
- **Phase 3a:** optional native Mac Sepolia L1 (was 2e) — **deferred until after Phases 4–6** unless hosted RPC fails earlier.
- **Phase 3:** **done** — stock verifier on Render via [fortel2-replica](https://github.com/StephenForte/fortel2-replica); operator-verified matching L2 block hashes after a fresh Phase 2b cutover. `reset-sepolia` alone (deployment unchanged, `DEPLOY_DIR` preserved) is safe for a single corrupted/stuck node — it resyncs the same genesis/`rollup.json`. Only a **redeploy** requires the full coordinated cutover: redeploy + pack + wipe every operator's datadir (Mac and Render `/data`), never one side alone.
- **Sepolia deployment lifecycle (2026-07-22):** the Phase 2b deploy (current `deployments/sepolia/deployments.json`) is **pinned through Phases 4–6** — no longer disposable. Next redeploy is the **redeploy gate** (Phase 7 / mainnet-pilot entry): choose all six new immutables in one sitting (fault-game clocks, `preimageOracleChallengePeriod`, `proofMaturityDelaySeconds`, `disputeGameFinalityDelaySeconds`) sized minutes-to-hours for realistic dispute games, then run the coordinated network reset (announce → publish artifacts → all operators wipe → all restart → cross-check hashes). A forgotten parameter — including the preimage-oracle period, whose stock 86400 makes a 2h max clock illegal — means a second redeploy and a second network-wide wipe.
- **Harvest wallet (operator):** `0x5128889F20Ec13e0Be38b2BeBC568594159B652d` — harvest-only; fund role addresses from it in 2b.
