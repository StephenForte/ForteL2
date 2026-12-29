# launchd — ForteL2 Mac mini jobs

Checked-in LaunchAgents for the operator Mac mini. They execute a **pinned clone** of `main` at `/Users/steveforte/fortel2-agents`, not the mutable `~/ForteL2` checkout (D-0113 Finding 2). Parallel workers check branches out of `~/ForteL2` at will; a stale or broken branch there would silently change overnight sleep/wake.

Deploy / update that clone with `./scripts/deploy-agents.sh` (fast-forward-only; refuses dirty / diverged / not-main / wrong origin). `.env.sepolia` in the pinned tree is a symlink back to the dest checkout — one source of secrets. `data/` is also a symlink so `refresh_health.sh` (writes repo-relative `data/`) and `alert-watch.sh` (reads `$FORTEL2_ROOT/data`) share the same files. `bin/` is a symlink as well (gitignored, so a clone never has one, while every plist puts `$PINNED/bin` on `PATH`). `deployments/sepolia/.deployer` is a symlink too (untracked challenger `rollup.json` / `genesis.json`); tracked `deployments/sepolia/deployments.json` and `rollup.json` stay as copies from `main`. `lib.sh` derives `FORTEL2_ROOT` from the script location and ignores a `FORTEL2_ROOT=` line in the env file (warns once). You may delete that leftover line from `.env.sepolia`. The pinned tree does **not** self-update; agents never refuse-if-not-main (a fail-closed guard at the scheduled wake is worse than the hazard).

User agents only run while that user session is logged in (auto-login on the mini is fine).

| Label | When (local) | What |
|---|---|---|
| `com.steve.fortel2-health` | load + daily **05:00** | `refresh_health.sh` → `data/pipeline-health.json` |
| `com.steve.fortel2-sleep` | daily **23:45** | `run_dev_sleep.sh` → Sepolia `dev-sleep sleep` |
| `com.steve.fortel2-wake` | daily **00:15** | `run_dev_wake.sh` → Sepolia `dev-sleep wake` |
| `com.steve.fortel2-resolve-games` | load + hourly at **:00** | `resolve-games-sepolia.sh --execute` (L1 bond recovery; runs through the sleep window) |
| `com.steve.fortel2-alerts` | load + hourly at **:30** | `alert-watch.sh` |

Checked-in plists under `launchd/` are the **source of truth**. Editing a plist (or copying an updated one into `~/Library/LaunchAgents/`) does nothing until you `bootout` + `bootstrap` that agent — launchd keeps the previously loaded job (H4-004). Run `./scripts/check-launchd.sh` to verify installed agents match the repo schedule and script paths, and that the pinned tree exists, is this repo, is on `main`, and is clean (read-only; it never mutates launchd state). A host still pointing at `~/ForteL2` is **FAIL** (half-migrated). The same script also reports the **system** Cloudflare tunnel daemon (`com.cloudflare.cloudflared`: plist present/absent, `launchctl print system/…` state and last exit code). Plist absent is informational, not a FAIL. That section is read-only (no `gui/$UID`, no sudo, no restart).

**Logs** go to `~/Library/Logs/fortel2-{health,sleep,wake,resolve-games,alerts}.{out,err}.log` (not repo `data/`).  
launchd opens those paths *before* starting the script, so the parent directory must already exist — `~/Library/Logs` always does on macOS; gitignored `data/` does not on a fresh clone.

`run_dev_wake.sh`, `run_dev_sleep.sh`, and `refresh_health.sh` prefix every line they print with local ISO-8601 (`YYYY-MM-DDThh:mm:ss±hhmm`) and merge stderr into that stream so a reader can date a line without `launchctl print` (D-0138). Shebang stays `#!/bin/zsh` (launchd: `fdautil exec /bin/zsh`); the bodies are also valid bash so CI without zsh can `bash -n` and exercise the prefixer. Editing wrapper **contents** does not change the fdautil allowlist (that authorises the command string); do not rename or move them. Merge is not deploy — `./scripts/deploy-agents.sh` then the next scheduled run (D-0113 Finding 2 / D-0134).

Sleep/wake stop and start the **Mac** stack only. They do **not** Suspend Render or pause QuickNode — do those in the dashboards when you want zero credit burn while remote. They also do **not** stop the dashboard-managed `cloudflared` system LaunchDaemon: the tunnel stays up while the write-filter origin goes dark for 23:45–00:15 (D-0034 / D-0035; D-0144).

**Cloudflare tunnel (D-0035):** the live write tunnel is **dashboard-managed** (`SuperForteL2_mini`, Healthy on `supermini.local`) as a system LaunchDaemon at `/Library/LaunchDaemons/com.cloudflare.cloudflared.plist`. Do **not** run a user LaunchAgent `cloudflared` — a second process fights the dashboard connector. The manual yaml path (`scripts/08-run-cloudflared-write.sh` + `config/cloudflared-write.yml`) exists only if you retire the dashboard connector.

## Verify a scheduled shutdown and wake

After the 23:45 sleep and the following 00:15 wake, review both jobs without running either one manually. Match the local dates across midnight and check the latest `begin` and `end rc=0` for each job.

```bash
for job in sleep wake; do
  grep -E 'fortel2-(sleep|wake) (begin|end rc=)|Stopping |Stopped |attempting SIGKILL|cannot confirm shutdown' \
    "$HOME/Library/Logs/fortel2-$job.out.log" | tail -30
done
```

For each running managed service, look for a `Stopped` line with `graceful` and elapsed seconds. Under [D-0186](../tasks/decisions.md#d-0186--give-managed-services-time-to-stop-and-confirm-exit-before-cleanup), the helper polls after SIGTERM and moves on as soon as the process exits. The grace limits are 15 seconds for op-reth and op-node, 30 for op-batcher and op-proposer, 5 for the RPC filter and 10 for other managed services.

- **`attempting SIGKILL` or `forced`** — Review that service’s log around the timestamp. The helper allows up to five more seconds to confirm exit after SIGKILL. A confirmed forced stop can still return `rc=0`.
- **`stale pidfile`** — The recorded process was already gone. Check for an earlier exit if you expected it to be running.
- **`cannot confirm shutdown`** — The stop fails and retains the PID file. Wake checks for leftovers before starting and aborts if that check fails. Inspect process ownership, start time and stdout/stderr log paths before retrying. Preserve the PID file while investigating.

## Install / reload

Wrappers (`run_dev_sleep.sh`, `run_dev_wake.sh`, `refresh_health.sh`) `cd "$(dirname "$0")"`, so they run from the pinned tree without edits. `scripts/dev-sleep.sh` and `scripts/*-sepolia.sh` resolve the repo via `lib.sh` (`FORTEL2_ROOT` is the tree that contains the sourced `lib.sh`, not a value from `.env.sepolia`).

The installed **wake** plist is wrapped by LaunchControl `fdautil exec`. A blind `cp` of the repo template drops that wrapper; the failure mode is silent (job "ran" and did nothing). Patch paths in place for wake; `cp` the others.

**Privilege-wrapped jobs: two mandatory rules (D-0118, learned from a ~6 h outage).**
1. **Test-fire before the first scheduled run.** fdautil authorizes *exact command strings* from LaunchControl's private allowlist — invisible to the plist, `launchctl print`, `check-launchd.sh`, and CI. After any change to a wrapped job's script path or arguments, update the allowlist in LaunchControl and then run `launchctl kickstart "gui/$(id -u)/com.steve.fortel2-wake"` supervised, confirming the run reaches the script (a fresh line in `~/Library/Logs/fortel2-wake.out.log`, and no "You don't have permission to run this command via fdautil" in the err log). Never leave that proof to the scheduled wake.
2. **Never re-edit the job in LaunchControl's job editor afterwards.** It saves its stale view of the job over the installed plist (it reverted `ProgramArguments` to the old path and wrote the script path into the `PATH` environment variable, producing exit 127 "command not found"). Edit only the allowlist there; rebuild the plist from the repo template + re-add the wrapper, then `bootout`/`bootstrap`.

```bash
# 1. Create / fast-forward the pinned clone; symlink secrets.
./scripts/deploy-agents.sh

# 2. Copy templates except wake (wake keeps LaunchControl fdautil).
cp /Users/steveforte/fortel2-agents/launchd/com.steve.fortel2-health.plist \
   /Users/steveforte/fortel2-agents/launchd/com.steve.fortel2-sleep.plist \
   /Users/steveforte/fortel2-agents/launchd/com.steve.fortel2-alerts.plist \
   /Users/steveforte/fortel2-agents/launchd/com.steve.fortel2-resolve-games.plist \
   ~/Library/LaunchAgents/

# Wake: substitute the checkout path only. Do not cp — that drops fdautil.
sed -i '' 's|/Users/steveforte/ForteL2|/Users/steveforte/fortel2-agents|g' \
  ~/Library/LaunchAgents/com.steve.fortel2-wake.plist

# 3. Reload every job (file copy is not enough — H4-004).
UID_GUI="$(id -u)"
for label in fortel2-health fortel2-sleep fortel2-wake fortel2-resolve-games fortel2-alerts; do
  plist="$HOME/Library/LaunchAgents/com.steve.${label}.plist"
  launchctl bootout "gui/${UID_GUI}" "$plist" 2>/dev/null || true
  launchctl bootstrap "gui/${UID_GUI}" "$plist"
done

# 4. Confirm loaded + audit (must PASS pinned tree; must not mention ~/ForteL2).
./scripts/check-launchd.sh
launchctl print "gui/${UID_GUI}/com.steve.fortel2-sleep" | head -20
launchctl print "gui/${UID_GUI}/com.steve.fortel2-wake" | head -20
launchctl print "gui/${UID_GUI}/com.steve.fortel2-resolve-games" | head -20
```

Change `Hour` / `Minute` in the plists if you want different local times, then re-copy (wake: re-patch paths, keep fdautil) and re-bootstrap.

## Manual kick / unload

```bash
UID_GUI="$(id -u)"
# run once now (does not change the schedule)
launchctl kickstart -k "gui/${UID_GUI}/com.steve.fortel2-sleep"
launchctl kickstart -k "gui/${UID_GUI}/com.steve.fortel2-wake"
launchctl kickstart -k "gui/${UID_GUI}/com.steve.fortel2-resolve-games"

# leave stack up overnight (unload sleep only)
launchctl bootout "gui/${UID_GUI}" ~/Library/LaunchAgents/com.steve.fortel2-sleep.plist

# disable morning auto-start
launchctl bootout "gui/${UID_GUI}" ~/Library/LaunchAgents/com.steve.fortel2-wake.plist
```

## Replace a one-off crontab

If you previously used `crontab` for `dev-sleep`, remove those lines (`crontab -e`) so you do not double-stop / double-start, then install the LaunchAgents above.

## Health snapshot output

```bash
ls -la data/pipeline-health.json
```

That `data/` is the **dev checkout's** `data/` (symlinked from the pinned tree). `refresh_health.sh` writes repo-relative `data/pipeline-health.json`; `alert-watch.sh` reads `$FORTEL2_ROOT/data` (now the pinned tree). The symlink is what keeps those two paths the same file. The snapshot scans **60** L1 blocks for batcher posts (~12 min of Sepolia); `batcher.verdict` is `healthy` or `no-posts` (D-0141). `replica-losing-ground` uses a 600 s noise floor (D-0140) and does not advance its streak on a probe interval that overlaps the dev-sleep window (or within one watcher cycle after the wake) (D-0141 / D-0144). The window is the installed sleep and wake jobs, not a constant; without those plists the readers assume 23:45–00:15 and say so. `alert-watch.sh` also runs its own hourly L1 read (two `eth_call`s, `proposer-overdue` in `com.steve.fortel2-alerts`) against the DisputeGameFactory — the first metered dependency in this watcher — and fires when the last game's age, excluding any time inside that same window, exceeds the configured `SEPOLIA_PROPOSER_INTERVAL` plus a 2 h grace; a failed or inconclusive read is quiet once and only alerts (as "cannot verify") after two consecutive such reads (D-0142).

After `deploy-agents.sh` adds or retargets a runtime symlink (`data/`, `deployments/sepolia/.deployer`), supervised-kickstart the wake job before the next 00:15 — this changes what the wake reads (privilege-wrapped-job rule above). Success:
- a fresh wake line in `~/Library/Logs/fortel2-wake.out.log` (err log has no fdautil denial)
- one `WARN: FORTEL2_ROOT=... differs from script-derived root /Users/steveforte/fortel2-agents` if `.env.sepolia` still assigns `FORTEL2_ROOT` (harmless; you may delete the line)
- challenger `rollup=` is a readable `$DEPLOY_DIR/rollup.json` — today's operator env keeps `DEPLOY_DIR` as the dest-checkout absolute path (`~/ForteL2/deployments/sepolia/.deployer/...`), which is the same untracked files the new symlink points at. `canonical_abs_path` will print that dest path, not `fortel2-agents/...`, unless you also change `DEPLOY_DIR` to the pinned symlink (optional; not required)
- all services RUNNING
