# Nightly QA (T-309)

`qa/nightly.ps1` runs the whole QA chain without an LLM session: build, G0 to G4, digest, clean shutdown. Settings are in `config/nightly.json`. Registering it in Task Scheduler (01:00) is `qa/nightly_task.ps1`, not this script.

## What runs

| Stage | What | Gate |
|---|---|---|
| prepare | source worktree at `-Ref`, MapNG at the pin plus the belfast patches, `npm ci` only if `package-lock.json` changed | none |
| build | `tools/mapng_export.py export <area> --dem <dem> --level <level> --out-dir <run>\build` | none |
| G0 | `qa/static_checks --zip <zip> --out-dir <run>\static` (exit 1 = high findings: recorded, run continues unless `stop_on_g0_fail`) | G0 |
| install | copies the zip to `H:\BeamNG-QA\profile\current\mods\<level>.zip` only; hashes of the new and the replaced zip are recorded, the replaced zip is kept under `nightly\previous\` | none |
| G1G2 | `gamectl start`, `load-level`, `mapng_ingame.py tests`, `gamectl log-errors`, `gamectl stop` (always) | G1 load and console, G2 surface probes |
| G3 | `qa/drive_suite.py run --gate` (starts and stops its own game) | G3 |
| sweep | `qa/junction_sweep.py run` | none (frames for G4) |
| G4 | `qa/image_judge.py --manifest <sweep>` (local Qwen; the game is closed by now) | G4: no findings (the review queue is not counted) |
| digest | `qa/digest.py` over the static, probe, drive and sweep folders, cards into `issues_dir`, `DIGEST.md` into `<run>\digest` | none |
| cleanup | always: `gamectl stop` if a game state file exists, `vlm.py unload`, stop the LM Studio server only if it was down before the night, remove the lock, then the leftovers check | none |

If the build fails the install and all game stages are skipped (digest and cleanup still run). A game that does not start or a level that does not load skips G3, the sweep and G4. Stages not started by the deadline (08:30) are skipped with a reason; a running stage's timeout is cut to the hard stop (08:55), so nothing is running at 09:00. `-AllowDaytime` removes both limits and is for supervised runs only.

Each command is a child process with a timeout (`timeouts_s` in the config). On timeout only that child's process tree is killed (`taskkill /T`), then the run goes on to the next stage that can still run and, at the end, to cleanup.

## Where things are

| What | Path |
|---|---|
| Run folder | `H:\BelfastData\nightly\runs\<yyyy-MM-dd_HHmmss>\` with `nightly.log`, `summary.json`, `build\`, `static\`, `game\`, `digest\`, `logs\` (stdout and stderr of every command) |
| Latest copy | `H:\BelfastData\reports\latest\` (`nightly.log`, `summary.json`, `DIGEST.md`) |
| Source worktree | `H:\BelfastData\nightly\src` (detached at the ref; the script only ever resets and cleans this folder, after asserting the path) |
| MapNG clone | `H:\BelfastData\nightly\mapng` (a plain clone of the local module repository, no network; `BELFAST_MAPNG_ROOT` points the tools at it) |
| Lock | `H:\BelfastData\nightly\nightly.lock` (`pid=...`; a lock whose pid is dead is stale) |
| QA outputs | `H:\BelfastData\qa\probe\<stamp>`, `...\drive\<stamp>`, `...\sweep\<stamp>` (same stamp as the run folder) |
| Build zips | kept for 14 days under `runs\*\build\`, then deleted (logs and summaries stay) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | ran to the end and nothing is left running. Gate results are in `summary.json`, not here |
| 1 | tool error: the script failed, or a stage ended in `error` or `timeout` (a failed gate is not a tool error) |
| 2 | a BeamNG process already exists; nothing was touched |
| 3 | 09:00-18:00 without `-AllowDaytime`; nothing was touched |
| 4 | another nightly run holds `nightly.lock`; nothing was touched |
| 5 | something was left running after cleanup (named in `summary.json` `leftovers` and in the log) |

## Reading summary.json

- `gates`: `G0` to `G4`, each `{result: pass | fail | not-run, reason}`. `not-run` always says why (build failed, level did not load, deadline, not selected).
- `stages`: per stage `started`, `ended`, `seconds`, `exit_code`, `result` (`ok`, `error`, `timeout`, `skipped`, `not-selected`), `reason`, `outputs` (paths) and `commands` (each command's exit code and seconds). A gate that fails is still stage result `ok`.
- `installed_zip`: `sha256` of what is now installed, `replaced_sha256` of what it replaced, `replaced_copy` where that was kept.
- `leftovers`: empty when the end state is clean. Checked: BeamNG processes, `gpu.lock`, `game.state.json`, loaded models (`lms ps --json`), the LM Studio server (if it was down before), live child processes of the script.
- `exit_code` and `exit_meaning`, `ref` and `ref_sha`, `mapng.pin`.

## Running it by hand

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qa\nightly.ps1 -DryRun                       # plan only, creates and launches nothing
powershell -NoProfile -ExecutionPolicy Bypass -File qa\nightly.ps1 -Only build,G0 -Ref dev      # quick check, no game
powershell -NoProfile -ExecutionPolicy Bypass -File qa\nightly.ps1                               # the full night (refuses 09:00-18:00)
```

Parameters: `-Ref` (default `ref_default`, local `dev`), `-AllowDaytime`, `-NoUpdate`, `-Only` and `-Skip` (stage names `build,G0,install,G1G2,G3,sweep,G4,digest`; `G1` and `G2` mean `G1G2`), `-DryRun`, `-Zip` (use this zip instead of building), `-IssuesDir` (write issue cards here instead of the config's `issues_dir`, for tests).

`-Only G3` and the like use the zip that is already installed. `-Only G0` without `build` uses `-Zip`, or else the newest `runs\*\build\<level>.zip`.

Self-update: after checking out the ref the script compares its own file with `qa\nightly.ps1` in the checkout. If they differ it releases the lock and runs the checked-out copy once as a child with `-NoUpdate`, and exits with that copy's exit code.

## Notes

- The digest writes issue cards into `issues_dir` (the main checkout's `issues\`), so a night leaves uncommitted card changes there for the triage run. Tests should pass `-IssuesDir`.
- Known G0 baseline on the t406i build: `qa/static_checks` exits 1 (high findings from known residuals). The night records it and carries on.
- Console errors that are the game's own are listed in `log_error_ignore`.
- Never pass the game's remote-MCP flag; `gamectl.py` never does.
