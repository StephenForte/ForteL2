# AGENTS.md — ForteL2

Guidance for coding agents working in this repository.

## What this is

Personal **OP Stack L2 learning rollup** on a single Apple Silicon Mac. Phase 1 runs **native binaries only** (no Docker, OrbStack, or Kurtosis on this host). Throwaway Anvil keys only for local chain **901** — never real funds. Phase **2a** scaffolds Sepolia (L2 chain **852**) without broadcasting; funded Sepolia keys stay operator-local in `.env.sepolia`.

Canonical product/roadmap context: `tasks/prd-l2-learning-chain.md` and `README.md`. Money-rail / SettlementOS: `tasks/prd-money-rail.md`, `tasks/coordination-settlementos.md`, `deployments/rail-interface.json`. **SOS may integrate on chain 852 now.** Replica is Phase 3 done — republish artifacts only on Sepolia redeploy (Phase 7); see `replica/README.md`.

## Non-negotiables

- **No containers** on this workstation for Phase 1 (see Phase 0 verdict in `tasks/spike-notes.md`).
- **Never commit** `.env`, `.env.sepolia`, private keys, JWT secrets, or live datadir contents.
- **Never ask the operator to paste private keys** into chat; never write keys into committed files.
- **Operator L2 RPCs, guestbook, and pipeline/block viewers stay loopback** (`127.0.0.1` / `localhost`; `assert_l2_loopback_urls` / `assert_local_rpc_urls`). Sepolia **L1** may be remote HTTPS (`assert_sepolia_rpc_urls`). **Scoped exception (D-0047 / D-0045):** advertise only the two diskless public **read** JSON-RPC gateways in `rail-interface.json` (`replica.readRpcUrl` = `https://fortel2-replica-rpc.onrender.com`, `sequencerReads.readRpcUrl` = `https://fortel2-sequencer-rpc.onrender.com`). They reject writes. Do **not** bind op-geth / dApp / viewer off loopback, convert the replica Private Service to Web, or publish the Access write hostname. A method allowlist does not make an HTTPS URL loopback — the exception is the go/no-go, not the filter.
- Prefer **small, reversible diffs**. Phases **0–6** are done (including `batcher/`, `proposer/`, `derivation/`, `blocks/`). Phase **3** Render replica is done. Do **not** execute a Sepolia redeploy, wipe replica genesis, or start Phase **3a** unless asked. Phase **7** spec is `tasks/prd-phase-7-fault-proofs.md` (learning; wipe is operator-owned; order is § Operator sequence; `rail-interface.json` stays v6 until post-wipe proxies). Phase **3b** friend runbook is `replica/FRIENDS.md` (recruiting is operator-owned). **op-reth migration** (`tasks/prd-op-reth-migration.md`): Tasks 1–7 and Task 9 executed. Chain 852 sequences on **op-reth** since 2026-09-02, promoted 2026-09-08 (D-0122; D-0120 cutover; `FORTEL2_EL=reth` in `.env.sepolia`). **Task 8 engineering landed** (R-0018, #53/#55/#56, #58 / R-0020); **clean-room deploy still unrun** — do not read Task 8 as verified. **Task 7 closed 2026-09-12 (D-0127–D-0129):** the Render replica is `fortel2-replica-reth` (op-reth archive from snapshot 811872, `L1_RPC_FORCE=public` + `L1_RPC_KIND=standard`); public read `fortel2-replica-rpc` and SettlementOS private read point at `http://fortel2-replica-reth:10000` by env value. **Task 9 executed 2026-09-14 (fortel2-replica R-0019):** geth EL files deleted from that repo; the operator deleted the geth pserv `fortel2-replica` (`srv-d9fsgi3rjlhs73ceh6tg`, 50 GB disk) and staging gateway `fortel2-replica-reth-rpc` (`srv-dagr42tbedkc73c5mp80`). Re-verified after: public read `reth/v2.3.0-9384bc5`, SettlementOS `/api/networks` 200 — but the tip recorded alongside (982723) was a **stalled** head: the Render replica was wedged 12.7 h on a corrupt PublicNode L1 header (11703708) and was recovered 2026-09-14 by pointing `L1_RPC_URL` at QuickNode with `L1_RPC_FORCE=metered`. **Do NOT return it to `public` (D-0136):** measured 2026-09-15, `public` derives at 0.35 L1 blocks/min against Sepolia's ~5/min, so the replica cannot recover from any restart on it. `metered` is the standing configuration at ~$0.19/day. A tip number is not a liveness check; record head *age*. **There is no geth rollback:** files return from git; the Render disk does not — recovery is a new disk and a full resync. Do not treat `rollback-to-geth-sepolia.sh` or `FORTEL2_EL=geth` as a supported recovery. **The friend-sync gate was skipped, not met:** Task 9 Instructions required at least one friend clean sync; none has happened; two candidates expected the week of 2026-09-21; the operator chose to proceed. **R-0017 disk follow-up CLOSED:** `fortel2-replica-reth-data` resized 10 → 50 GB the same day (Render offers fixed sizes; 25 is not one). Render private hostnames are immutable slugs — never rename Render services to move traffic (D-0128). Do **not** wipe or `debug_setHead` the live reth datadir, re-apply the fortel2-replica Blueprint, set `karst_time`, or create `fortel2-node` unless asked. D-0125 script fixes landed (#217, D-0130): sidecar pid names are `op-reth-verifier` / `op-reth-verifier-node`; never stop the sidecar by the live name. **Live-datadir wipe/start guard landed:** `wipe_reth_datadir` and `start-op-reth-verifier.sh` refuse `$DATA_DIR/l2/op-reth` when live op-reth evidence is present (alive `op-reth` / `op-reth-node` pidfile, or a listener on `:9545`/`:9546`/`:9547`/`:9551`); a sidecar on a reth-live host must set `FORTEL2_RETH_DATADIR=$DATA_DIR/l2/spike-op-reth`. **op-challenger is intentionally STOPPED since 2026-09-13 (D-0132)**, held by `SEPOLIA_START_CHALLENGER=0` in `.env.sepolia` since 2026-09-29 (D-0145; before that every nightly wake restarted it) — QuickNode quota exhaustion; it had been failing every cycle since 2026-08-24 and its scan cost grows with the cumulative game count. Do not restart it as routine recovery; resolution and bond claims are handled by the hourly `resolve-games-sepolia.sh` launchd job, not the challenger. Do **not** set `SEPOLIA_CHALLENGER_GAME_WINDOW` — shrinking it saves nothing (D-0111 Finding 3, D-0132). **op-reth v2.12.0 (D-0181), op-node v1.22.0 (D-0180), op-proposer v1.18.0 (D-0178), op-batcher v1.19.1 (D-0182):** op-reth v2.12.0 is pinned at `1f6ece60` (clone `~/src/fortel2/optimism-op-reth-v2.12.0`; the tag object is `4f5cb465`, not the commit); op-node v1.22.0 at `f3c48c1d` (clone `~/src/fortel2/optimism-op-reth-v2.11.0`, which also holds the op-reth rollback binary: do not delete it); op-proposer v1.18.0 at `cc9e7187` (clone `~/src/fortel2/optimism-op-proposer-v1.18.0`); op-batcher v1.19.1 at `9d19e7e9` (clone `~/src/fortel2/optimism-op-batcher-v1.19.1`; the tag object is `05856b9f`; v1.19.0 removed `--txmgr.cell-proof-time` and rejects a successful RPC response that carries `"error": null`). op-node and op-reth no longer share a commit. op-reth v2.12.0 runs live since 2026-12-10 07:06 PT, op-node v1.22.0 since 2026-12-04 08:47 PT, op-proposer v1.18.0 since 2026-12-03 08:27 PT, op-batcher v1.19.1 since 2026-12-10 17:46 PT. op-proposer v1.18.0 exits at startup unless `--game-type` is one of 1/5/8/9/254 (5 and 9 need `--superroot-rpcs`, the others `--rollup-rpc`), and it rejects `--txmgr.cell-proof-time`. The `v1.18.0-rc.2` tag is on the same commit; the pin check tells them apart by version string. Build the Go binaries with `GOTOOLCHAIN=go1.26.11` (the tags' `go.mod` says go1.26.10). Chain 852 is a custom chain and is not in the Lagoon schedule: do **not** add `lagoon_time` (op-node v1.21.0 rejects it without `karst_time`). op-node v1.21.0 rejects `blobSchedule.osaka` in `config/l1-chain-config.json` (local Anvil stack only). op-reth since v2.9.0 caps `eth_estimateGas` at `--rpc.gascap` (default 50M), so `reth_profile_flags sequencer_faultproof` passes `--rpc.gascap=60000000` (the chain gas limit); do not drop it. **op-node v1.20.1 removed `--sequencer.max-safe-lag` and exits 1 if it is passed.** The sequencer no longer pauses on safe lag, so `alert-watch.sh` condition `sequencer-safe-lag` (`SEQUENCER_SAFE_LAG_BLOCKS`, default 3600) is the only signal of a batcher outage: the head keeps moving, so `sequencer-stalled` stays quiet. Rollback for op-reth is repoint `bin/op-reth` at `~/src/fortel2/optimism-op-reth-v2.11.0/rust/target/release/op-reth` and run sleep/wake; PIN-2.12 G1 proved v2.11.0 reopens a snapshot datadir v2.12.0 has opened. No datadir clone remains: the operator deleted `op-reth.pre-v2.11.0` on 2026-12-10 and `op-reth.pre-v2.12.0` on 2026-12-15 (D-0181), so the binary repoint on the live datadir is the only rollback, and G1 did not test it on the live datadir. op-reth v2.12.0 rejects interop transactions on chains that schedule Lagoon unless `--rollup.interop-http` is set; chain 852 schedules no Lagoon, so do not add that flag. Rollback for op-node is repoint `bin/op-node` at `~/src/fortel2/optimism-op-node-v1.21.0/op-node/bin/op-node` (v1.21.0); for op-batcher, at `~/src/fortel2/optimism-op-batcher-v1.18.1/op-batcher/bin/op-batcher` (v1.18.1), then run `05-start-batcher-sepolia.sh` alone (it stops the running batcher first). op-proposer rollback is repoint at `~/src/fortel2/optimism-op-proposer-v1.17.1/op-proposer/bin/op-proposer` (v1.17.1) and restart the proposer only (`stop_bg op-proposer`, then `06-start-proposer-sepolia.sh`). The pin check stays red until that pin is reverted too. **2026-12-03 (operator, disk space):** deleted from `~/src/fortel2`: `optimism-op-reth` (v2.3.3), `optimism-op-reth-v2.5.0`, `-v2.6.0`, `-v2.6.1`, `-v2.8.1`, `-v2.8.2`, `optimism-v1.19.8`, `optimism-v1.19.9`, `optimism-v1.19.11`, `op-deployer-v0.8.1`, and the datadir clone `$DATA_DIR/l2/op-reth.pre-v2.6.1`. The only rollback trees left are `optimism-op-reth-v2.9.0`, `optimism-op-reth-v2.8.0` and `optimism-op-proposer-v1.17.0`; any mention of the deleted trees as on disk or as a rollback is history. Since 2026-12-10 (D-0181) `optimism-op-reth-v2.11.0` is the op-reth rollback tree; since 2026-12-04 (D-0180) `optimism-op-node-v1.21.0` is the op-node rollback tree (`optimism-op-reth-v2.10.0` is an older op-reth tree). `~/fortel2-agents/bin` is a symlink to `~/ForteL2/bin`: one repoint serves both checkouts. The live op-reth command does not pass `--ws.origins` (only the op-geth commands do), so op-reth's enforcement of that flag (since v2.11.0) does not apply. The Render replica runs op-reth v2.12.0 (`1f6ece60`) and op-node v1.22.0 (`f3c48c1d`), the same pair as the sequencer, since fortel2-replica R-0038 (deploy live 2026-12-10 08:31 PT; no canary service). Before that it ran op-reth v2.11.0 and op-node v1.22.0 (both `f3c48c1d`) since fortel2-replica R-0037 (deploy live 2026-12-04 09:19 PT; no canary, operator waiver recorded in R-0037). It passes `--rpc.gascap=60000000` too. `fortel2-replica-reth` has auto-deploy off (Manual Deploy only); the gateway `fortel2-replica-rpc` and `fortel2-sequencer-rpc` auto-deploy on every merge to fortel2-replica main. The replica follows the safe head, which moves about every six minutes; a head age of a few minutes between batches is normal. Before that it ran op-reth v2.10.0 and op-node v1.21.0 (R-0036, 2026-11-30), op-reth v2.9.0 and op-node v1.20.2 (R-0034, 2026-11-19), op-reth v2.8.2 (R-0033, 2026-11-11) and op-reth v2.8.1 + op-node v1.20.1 (R-0032, 2026-11-06; D-0166). Its earlier image was op-reth v2.6.0 (`da6d3252`) on OP Labs' Wolfi-based image since 2026-10-07 13:49 PT (D-0152, fortel2-replica R-0023; the replica's op-node stayed v1.19.8 at that decision). The published op-reth binaries need glibc ≥ 2.44, so the replica image must not go back to an `ubuntu:24.04` runtime with a newer op-reth. fortel2-replica CI builds `Dockerfile.reth` and runs its boot pin check inside the image on every PR; a replica bump is deployable only after that job and a throwaway Render canary pass, with the canary's new persistent disk mounted at `/data` (not Render's default `/var/data`) and the chain surviving a manual restart (`skipping restore`, same block 811872 hash) (D-0152, R-0023). Remaining: friend recruiting (Phase 3b, operator-owned); learning-oracles keep-on-geth vs follow-up (not settled). MR-3/4/5 stay parked until SOS asks. **U21 (op-contracts v9, our own OPCM 9.0.3 from op-deployer v0.9.0) is live on Sepolia since 2026-11-12 (OPU-6b, D-0170)**, on top of U20 (2026-10-30, OPU-4, D-0162): super roots, delays 1800/1800 kept. **Since 2026-11-30 (SEC-1, D-0176) the respected game type is 5 (SuperPermissioned) and the proposer runs `PROPOSER_GAME_TYPE=5`.** Type 9 was respected from U20 until then. A type-5 game is resolved at creation: no dispute window, no bond, nothing for the resolver to send. Do **not** switch back to type 9 or 8 (anyone can create those and no challenger runs), and never call `updateRetirementTimestamp` (it retires every game). `resolve-games-sepolia.sh` never acts on a game whose creator is not PROPOSER. `alert-watch.sh` condition `foreign-game-creator` fires for any non-proposer game that is not blacklisted; respond with `scripts/blacklist-game-sepolia.sh <game>` (dry-run by default). Portal ETH now sits in the ETHLockbox `0xD0bf2CF7bAD74AaDabF2BA69648EE153E03a6685`; read the lockbox, not the portal, for bridge liquidity. The fork dry pass undercounts op-deployer bootstrap gas about 7× (D-0162, D-0170): budget from the last live run (≈196M gas). There is no rollback. Run live scripts from `~/fortel2-agents` or a checkout verified at main.
- Keep `L1_BLOCK_TIME >= L2_BLOCK_TIME` on the **local Anvil** stack (both `2` today) or the sequencer hits Fjord drift / `NoTxPool` — `assert_block_times` enforces this on start. Sepolia L1 is ~12s; local L2 may stay 2s.
- **`scripts/lib.sh` `start_bg` / `stop_bg` are privileged.** Any edit needs human review (see `.github/CODEOWNERS`), even when the rest of a change is AI-authored. (`serve_static_loopback` is not privileged process control.)

## Layout

| Path | Role |
|---|---|
| `scripts/` | Start/stop/deploy helpers; shared logic in `scripts/lib.sh` |
| `contracts/` | Foundry project (`Guestbook` demo) |
| `dapp/` | Static guestbook UI (`index.html`, `styles.css`, `app.js`, `config.js`) |
| `viewer/` | Phase 1c pipeline viewer (sequencer / batcher / proposer / aggregate) |
| `blocks/` | Phase 6 Blockchair-style block viewer (US-063) — not Blockscout |
| `derivation/` | Phase 6 derivation verifier + sequencer stub |
| `deployments/` | Phase 1 checked-in addresses + local `.deployer` artifacts |
| `deployments/sepolia/` | Phase 2 deploy tree (separate; `.deployer/` gitignored) |
| `replica/` | Thin Phase 3 bridge: pack staging + pointer to [fortel2-replica](https://github.com/StephenForte/fortel2-replica); friend runbook `replica/FRIENDS.md` |
| `batcher/` | Phase 4 custom batcher (Go); stock `op-batcher` remains default; `USE_CUSTOM_BATCHER=1` opt-in |
| `proposer/` | Phase 5 custom proposer (Go); stock `op-proposer` remains default; `USE_CUSTOM_PROPOSER=1` opt-in |
| `config/` | L1 chain config fragments |
| `bin/` | Symlinks to built OP Stack binaries (gitignored) |
| `.env.sepolia.example` | Phase 2a Sepolia template (no keys); load via `FORTEL2_ENV=.env.sepolia` |

Runtime data defaults to `DATA_DIR` outside Dropbox (`~/src/fortel2/data`). Sepolia uses a separate `DATA_DIR` (see `.env.sepolia.example`).

## Everyday commands

```bash
cp .env.example .env          # once
./scripts/start-all.sh
./scripts/status.sh
./scripts/smoke-transfer.sh
./scripts/deposit-eth.sh      # Phase 1b L1→L2 (ADMIN)
./scripts/withdraw-initiate.sh && ./scripts/withdraw-prove.sh && ./scripts/withdraw-finalize.sh
./scripts/deploy-guestbook.sh # after Guestbook ABI changes
./scripts/serve-dapp.sh       # http://127.0.0.1:8080
./scripts/serve-viewer.sh     # http://127.0.0.1:8081 pipeline viewer
FORTEL2_ENV=.env.sepolia ./scripts/serve-viewer.sh  # same UI against Sepolia L1 + local L2 852
./scripts/demo-checklist.sh   # auto smokes + Phase 1→1c verification checklist
FORTEL2_ENV=.env.sepolia ./scripts/demo-checklist.sh  # Sepolia checklist (or --sepolia)
./scripts/demo-live.sh --local  # guided demo: health, talk track, open :8080/:8081
FORTEL2_ENV=.env.sepolia ./scripts/demo-live.sh --sepolia
python3 scripts/pipeline-snapshot.py -o /tmp/fortel2-health.json  # one-shot JSON mini-viewer
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-fund-check.sh
FORTEL2_ENV=.env.sepolia ./scripts/02-deploy-contracts-sepolia.sh  # Phase 2b after ADMIN funded
FORTEL2_ENV=.env.sepolia ./scripts/start-all-sepolia.sh            # Phase 2c (no Anvil)
FORTEL2_ENV=.env.sepolia ./scripts/deposit-eth-sepolia.sh
FORTEL2_ENV=.env.sepolia ./scripts/sepolia-rpc-check.sh          # Phase 2d QuickNode/public L1 check
FORTEL2_ENV=.env.sepolia ./scripts/stop-all-sepolia.sh
# Task 5 already ran (2026-09-02). These scripts remain in-tree as history.
# rollback-to-geth-sepolia.sh is not a supported recovery — the Render geth disk is gone.
./scripts/cutover-to-reth-sepolia.sh --rehearse
./scripts/rollback-to-geth-sepolia.sh --rehearse
./scripts/sequencer-admin.sh --help
FORTEL2_ENV=.env.sepolia ./scripts/dev-sleep.sh sleep            # overnight: stop stack + HTTP; wake with … wake
# Mac mini schedule: launchd health 05:00 / sleep 23:45 / wake 00:15 — see launchd/README.md (not cron)
FORTEL2_ENV=.env.sepolia ./scripts/pack-replica-artifacts.sh      # Phase 3: genesis/rollup → replica/config/ (publish to fortel2-replica)
# FORTEL2_ENV=.env.sepolia REPLICA_L2_RPC_URL=… ./scripts/replica-sync-check.sh
./scripts/stop-all.sh
./scripts/reset.sh            # wipe datadir + redeploy next start (needed after portal delay overrides)
```

## Tests (run before claiming done)

```bash
# Solidity
export PATH="$HOME/.foundry/bin:$PATH"
cd contracts && forge test

# Script helpers (no chain required)
./scripts/test-helpers.sh

# Pipeline viewer + dApp + block viewer
node --test viewer/lib.test.js dapp/lib.test.js blocks/lib.test.js

# Phase 4 / 5 / 6 Go modules
(cd batcher && go test ./...)
(cd proposer && go test ./...)
(cd derivation && go test ./...)

# Bridge helpers (viem deps)
(cd scripts/bridge && npm ci && node --test lib.test.js)
```

CI runs the same suite on every PR (`.github/workflows/ci.yml`).

Install Solidity deps once: `cd contracts && forge install foundry-rs/forge-std --no-git --shallow`.

**A verification step you prescribe or claim must be one you have confirmed can run — and can fail.** This applies to your own work and to any brief you write for someone else. Two ways it has gone wrong here, both caught by review rather than by us: a worker brief prescribed a CI smoke test against a file that turned out not to be tracked, so the run could never have started (`git ls-files` would have shown it in one command); and a decision record asserted that pinning a monorepo commit made a build config-correct, which nothing had been run to establish. Before writing "run X to check Y": confirm X executes in the environment it will run in, and that it goes red when Y is false. An assertion that passes against broken input is worse than no assertion, and a check that cannot start is worse still — it reads as green.

## dApp / viewer conventions

- Static ESM only — no bundler. Guestbook config from `deploy-guestbook.sh`; viewer config from `gen-viewer-config.sh`.
- Render user content with `textContent` (never `innerHTML` for on-chain strings).
- Validate `GUESTBOOK_ADDRESS` with `isAddress` before contract calls.
- Pin wallet fee floors for quiet local base fees (see `dapp/app.js`).
- Message length is **UTF-8 bytes** (contract `MAX_TEXT_BYTES=280`), not HTML `maxlength` characters.
- After contract changes: redeploy, then MetaMask **Delete activity and nonce data** if txs stick post-reset.
- Pipeline viewer: four panels (Aggregate includes mempool pending/queued); `connect-src` comes from the HTTP `Content-Security-Policy` header (`viewer/.csp-header` via `serve-viewer.sh`), not a hard-coded Sepolia host in `index.html`. `viewer/config.js` is gitignored.

## Security expectations (learning stack)

- Keys in `.env.example` are **public Foundry test keys** — fine for local Anvil chain **901**; never fund them on public nets. Broadcast scripts refuse those keys when `L2_CHAIN_ID != 901` (including Sepolia L2 **852**).
- Sepolia keys live only in local `.env.sepolia` (gitignored). Agents must not request, log, or commit them.
- Treat guestbook storage as unbounded demo state (DoS/growth is acceptable locally; do not ship as production).
- Do not expose Anvil / op-geth / dApp / viewer beyond loopback without an explicit hardening task (Phase 1b US-012). Public L2 JSON-RPC is only the two named diskless read gateways (D-0047); never bind op-geth off loopback or publish the Access write hostname.
- `ethers` is **vendored** under `dapp/vendor/` and copied into `viewer/vendor/` (CSP `script-src 'self'`). Do not use a symlink for the viewer copy — static serve roots at `viewer/` and symlink-as-text checkouts break the import. Bump both files via `dapp/vendor/README.md` — do not reintroduce CDN script tags.

## When editing scripts

- Source `scripts/lib.sh`; use `require_bin`, `redact_rpc_url`, `wait_for_rpc` (logs redacted URLs), `start_bg` / `stop_bg`, `serve_static_loopback`, `assert_loopback_url` / `assert_local_rpc_urls` / `assert_sepolia_rpc_urls` / `assert_l2_loopback_urls`, `assert_block_times`, `refuse_foundry_defaults_unless_local_l2`.
- Phase 2 scripts (when added) must set/require `FORTEL2_ENV=.env.sepolia` and call `assert_sepolia_rpc_urls` — never `assert_local_rpc_urls` against a remote L1. `L2_RPC_URL` / `L2_NODE_RPC_URL` stay loopback; published public-read URLs live only in `deployments/rail-interface.json` (D-0047).
- Validate addresses with `is_eth_address` / `require_eth_address`.
- Keep `set -euo pipefail` and avoid printing private keys.
- Sidecar pid names are `op-reth-verifier` / `op-reth-verifier-node`; never stop the sidecar by the live name (`op-reth` / `op-reth-node`).
- The live sequencer start (`04-start-sequencer-sepolia.sh`, reth path) calls `refuse_live_sequencer_datadir` (D-0151). It refuses a non-live `FORTEL2_RETH_DATADIR` unless `FORTEL2_ALLOW_NONLIVE_SEQUENCER_DATADIR=1`, and a datadir with no `db/mdbx.dat` while the live SafeDB is non-empty unless `FORTEL2_ALLOW_SEQUENCER_FRESH_DATADIR=1`. Each opt-in covers only its own case.
- **L1 provider preflight (D-0123).** Before naming ANY L1 RPC provider for a derivation catch-up (replica sync, verifier bootstrap, friend node), run `scripts/l1-provider-preflight.sh` and paste its output. The script runs the two capability calls against the candidate URL: `eth_getBlockByNumber` for the L1 genesis origin (11545587) and `eth_getBlockReceipts` for a block ≥3 weeks old — both must return data. Then compute cost = remaining L1 blocks × measured per-block price vs the plan cap and put the number in front of the operator. Measured: publicnode prunes old receipts (tip-following only); Alchemy free ≈340 CU per L1 block (30M cap ≈ 88k blocks); Chainstack free refuses old headers; QuickNode ≈40 credits per L1 block and is not to be spent without an explicit operator go. "Free tier" is not a capability claim — say "unverified" until the calls have run. Prefer snapshot bootstrap over re-derivation for read replicas. **Two independent failure causes (D-0124):** pruning (old receipts come back `null`) and rpckind (`quicknode` calls `debug_getRawReceipts`, which PublicNode answers with `-32601`). State whether the provider is for tip-follow or catch-up, and set the URL and its matching `--l1.rpckind` together in every environment (`SEPOLIA_L1_RPC_KIND` on the Mac, `L1_RPC_KIND` on Render) — a URL swapped without its kind stalls derivation quietly.

## Docs to update with behavior changes

- Operator-facing behavior → `README.md`
- Roadmap / acceptance criteria → `tasks/prd-l2-learning-chain.md`
- Agent workflow / guardrails → this file
- **A new pre-redeploy gate touches four places — update them in one commit. This applies the moment a gate is *reserved*, not only when it is implemented** (D-0065): recording "F7-N is required before the announcement" in the decisions log while the four runbooks still enumerate the gate as complete leaves every operator-facing document telling the operator to proceed. That failure occurred four times in a single session before the rule was written down. The Phase 7 wipe precondition is restated in `tasks/prd-phase-7-fault-proofs.md` § Operator sequence (**binding and complete** — the authority), `README.md` § "Network reset procedure" (asserts parity with it), `.env.sepolia.example` (pointer), and `tasks/prd-l2-learning-chain.md` `:19` glossary + `:51` Phase 7 row (both self-declared **summaries**, not closed lists). Missing one leaves a reader routed to an irreversible network-wide wipe with an incomplete gate. Search by **concept** ("precondition", "redeploy", "immutables"), not by the string `FORCE_SEPOLIA_REDEPLOY` — the roadmap describes the gate without naming that command. Do **not** edit dated records (`tasks/review-*.md`, `tasks/worker-prompts/`) to match; they are history.

## Cursor Cloud specific instructions

This repo was authored for macOS/`darwin-arm64`, but the Cursor Cloud VM is **Linux `x86_64`**. The toolchain and built OP Stack binaries are installed into the VM snapshot during environment setup, so a fresh session already has them — the startup update script does not rebuild anything.

- **Do NOT `cp .env.example .env` here.** `.env.example` hard-codes `/Users/steveforte/...` paths that fail on Linux (`mkdir: cannot create directory '/Users'`). A Linux `.env` already exists (gitignored) pointing at `FORTEL2_ROOT=/workspace`, `BIN_DIR=/workspace/bin`, `DATA_DIR=/home/ubuntu/src/fortel2/data`, `DEPLOY_DIR=/workspace/deployments/.deployer`. If it is ever missing, recreate it from `.env.example` with those four path overrides (keys are the public Foundry test keys).
- **Toolchain locations** (all on PATH via `~/.bashrc`): Foundry `~/.foundry/bin`, Go 1.26.7 `~/go1.26/bin`, `just` + mikefarah `yq` `~/.local/bin`. Note `/usr/bin/yq` is the unrelated Python `yq`; the mikefarah `yq` (needed by `just build-superchain-go`) must precede it on PATH.
- **OP Stack binaries** are built from source under `~/src/fortel2/{optimism,op-geth}` and symlinked into `/workspace/bin` (`op-geth`, `op-node`, `op-batcher`, `op-proposer`, plus the `op-deployer` release binary). `scripts/lib.sh` prepends `$BIN_DIR` and `$HOME/.foundry/bin` to PATH, so the scripts find them. To rebuild after a version bump: `just build-superchain-go && just op-node op-batcher op-proposer` in the optimism tree, `make geth` in op-geth.
- **Running the stack:** `./scripts/start-all.sh` (see README/AGENTS everyday commands). Processes are daemonized via a Python double-fork in `start_bg`, so they survive shell/agent teardown; check `./scripts/status.sh` and `data/logs/*.log`. `./scripts/stop-all.sh` / `./scripts/reset.sh` to stop / wipe.
- **dApp reads without a wallet:** `dapp/app.js` calls `refresh()` on load through a read-only `JsonRpcProvider`, so `./scripts/serve-dapp.sh` (http://127.0.0.1:8080) shows on-chain guestbook entries even with no MetaMask. Ethers is vendored under `dapp/vendor/` (CSP `script-src 'self'`).
- **Pipeline viewer:** `./scripts/serve-viewer.sh` (http://127.0.0.1:8081) polls L1/L2/op-node; run after deploy so `gen-viewer-config.sh` can read `rollup.json`.
- **Tests / lint:** Solidity `cd contracts && forge test`; shell helpers `./scripts/test-helpers.sh`; viewer + dApp `node --test viewer/lib.test.js dapp/lib.test.js`; bridge `(cd scripts/bridge && npm ci && node --test lib.test.js)`; L2 end-to-end `./scripts/smoke-transfer.sh`. There is no dedicated linter wired up (`forge fmt --check` is the closest option).
