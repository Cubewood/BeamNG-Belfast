# QA run (T-309)

`qa/run_qa.ps1` runs the whole QA chain without an LLM session: build, G0 to G4, regression gate, digest, clean shutdown. It is started by hand or with `/qa` (in the background from a Claude session); nothing schedules it and it can run at any hour. It needs no console input. Settings are in `config/qa_run.json`.

## What runs

| Stage | What | Gate |
|---|---|---|
| prepare | source worktree at `-Ref`, MapNG at the pin plus the belfast patches, `npm ci` only if `package-lock.json` changed | none |
| build | `tools/mapng_export.py export <area> --dem <dem> --level <level> --out-dir <run>\build` | none |
| G0 | `qa/static_checks --zip <zip> --out-dir <run>\static` (exit 1 = high findings: recorded, run continues unless `stop_on_g0_fail`) | G0 |
| install | copies the zip to `H:\BeamNG-QA\profile\current\mods\<level>.zip` only; hashes of the new and the replaced zip are recorded, the replaced zip is kept under `qa_run\previous\` | none |
| G1G2 | `gamectl start`, `load-level`, `mapng_ingame.py tests`, `gamectl log-errors`, `gamectl stop` (always) | G1 load and console, G2 surface probes |
| G3 | `qa/drive_suite.py run --gate` (starts and stops its own game) | G3 |
| sweep | `qa/junction_sweep.py run` | none (frames for G4) |
| G4 | `qa/image_judge.py --manifest <sweep>` (local Qwen; the game is closed by now) | G4: no findings (the review queue is not counted) |
| regress | `qa/regress.py compare` (T-310): this run's metrics against `qa/accepted/<level>.json` at the ref; verdict `pass`, `blocked` or `not-run` goes into `summary.json` (`regression`), `<run>egression.json` and `DIGEST.md`. Exit code of the run is unchanged | regression gate |
| digest | `qa/digest.py` over the static, probe, drive and sweep folders, cards into `<run>\issues` (seeded with the ref's committed cards), `DIGEST.md` into `<run>\digest` | none |
| cleanup | always: `gamectl stop` if a game state file exists, `vlm.py unload`, stop the LM Studio server only if it was down before the run, remove the lock, then the leftovers check | none |

If the build fails the install and all game stages are skipped (digest and cleanup still run). A game that does not start or a level that does not load skips G3, the sweep and G4. The run has one overall timeout (`overall_timeout_s`, default 3 h): no stage starts after it, and a stage's own timeout is cut to what is left.

Each command is a child process with a timeout (`timeouts_s` in the config). On timeout only that child's process tree is killed (`taskkill /T`), then the run goes on to the next stage that can still run and, at the end, to cleanup.

The run ends by printing a short block: run folder, ref, G0 to G4, the installed zip and its sha256 (and the one it replaced), leftovers, the path to `DIGEST.md`, the exit code.

## Where things are

| What | Path |
|---|---|
| Run folder | `H:\BelfastData\qa_run\runs\<yyyy-MM-dd_HHmmss>\` with `qa_run.log`, `summary.json`, `build\`, `static\`, `game\`, `digest\`, `logs\` (stdout and stderr of every command) |
| Latest copy | `H:\BelfastData\reports\latest\` (`qa_run.log`, `summary.json`, `DIGEST.md`) |
| Source worktree | `H:\BelfastData\qa_run\src` (detached at the ref; the script only ever resets and cleans this folder, after asserting the path) |
| MapNG clone | `H:\BelfastData\qa_run\mapng` (a plain clone of the local module repository, no network; `BELFAST_MAPNG_ROOT` points the tools at it) |
| Lock | `H:\BelfastData\qa_run\qa_run.lock` (`pid=...`; a lock whose pid is dead is stale) |
| QA outputs | `H:\BelfastData\qa\probe\<stamp>`, `...\drive\<stamp>`, `...\sweep\<stamp>` (same stamp as the run folder) |
| Build zips | kept for 14 days under `runs\*\build\`, then deleted (logs and summaries stay) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | ran to the end and nothing is left running. Gate results are in `summary.json`, not here |
| 1 | tool error: the script failed, or a stage ended in `error` or `timeout` (a failed gate is not a tool error) |
| 2 | a BeamNG process already exists; nothing was touched |
| 3 | retired (it meant "09:00-18:00"; there is no game-hours rule any more) |
| 4 | another QA run holds `qa_run.lock`; nothing was touched |
| 5 | something was left running after cleanup (named in `summary.json` `leftovers` and in the log) |

## Reading summary.json

- `gates`: `G0` to `G4`, each `{result: pass | fail | not-run, reason}`. `not-run` always says why (build failed, level did not load, overall timeout, not selected).
- `stages`: per stage `started`, `ended`, `seconds`, `exit_code`, `result` (`ok`, `error`, `timeout`, `skipped`, `not-selected`), `reason`, `outputs` (paths) and `commands` (each command's exit code and seconds). A gate that fails is still stage result `ok`.
- `regression`: `{result: pass | blocked | not-run, reason, file}`. `blocked` means a metric got worse than the accepted run (see below); the process exit code is still 0, 1 or 5 as in the table, a block is read from here.
- `installed_zip`: `sha256` of what is now installed, `replaced_sha256` of what it replaced, `replaced_copy` where that was kept.
- `leftovers`: empty when the end state is clean. Checked: BeamNG processes, `gpu.lock`, `game.state.json`, loaded models (`lms ps --json`), the LM Studio server (if it was down before), live child processes of the script.
- `exit_code` and `exit_meaning`, `ref` and `ref_sha`, `mapng.pin`.

## Regression gate (T-310)

`qa/regress.py` flattens a run into metrics and compares them with the last accepted ones, `qa/accepted/belfast_slice.json` (committed; metrics only plus run id, ref_sha and zip sha256, nothing from the game). Metrics: the G1 to G4 pass or fail word, G0 finding counts (total, high, per check kind), G1 console errors beyond the ignore list, G2 probe failure rate per surface kind, G3 routes completed and incomplete, event counts per kind (crash, stuck, scrape, ...), worst bump and worst deviation, G4 findings.

- Anything that moved the wrong way is a regression: a gate going from pass to fail, a count going up (or routes completed going down), a new kind of finding or event. Floats have a small tolerance (`tolerance` in the accepted file: bump 0.3 m/s2, deviation 0.5 m).
- G0 fails on a known baseline, so it is judged on counts: 321 findings with 53 high stays allowed, 54 high is blocked.
- A metric the run did not measure (for example `-Only build,G0,regress`) is listed as "not compared", never a regression. In a full run a gate that did not run, where the accepted run passed it, is a regression.
- Exit codes of `regress.py`: 0 pass, 10 blocked, 2 not-run (no accepted file or nothing comparable), 1 error.

```powershell
uv run --no-project --python 3.12 python qaegress.py compare --run H:\BelfastData\qa_rununs\<stamp>    # check a finished run
uv run --no-project --python 3.12 python qaegress.py show --run <run folder>                             # print its metrics
uv run --no-project --python 3.12 python qaegress.py accept --run <run folder>                          # make it the accepted run
```

`accept` is a deliberate step, taken when a run is a release candidate worth keeping as the new bar (commit the changed JSON). It refuses a run that did not measure G0 to G4 (`--allow-partial`) and a run worse than the current accepted one (`--force`, for example after adding routes on purpose). Seeded from run `2026-12-09_210550` (t406i build). Tests: `tests/qa/test_regress.py` plants one regression at a time and asserts each is blocked.

## Running it

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File qa\run_qa.ps1 -DryRun                       # plan only, creates and launches nothing
powershell -NoProfile -ExecutionPolicy Bypass -File qa\run_qa.ps1 -Only build,G0 -Ref dev      # quick check, no game
powershell -NoProfile -ExecutionPolicy Bypass -File qa\run_qa.ps1                              # the full run, about 1 hour
```

Parameters: `-Ref` (default `ref_default`, local `dev`), `-Only` and `-Skip` (stage names `build,G0,install,G1G2,G3,sweep,G4,regress,digest`; `G1` and `G2` mean `G1G2`; add `regress` to `-Only` to get the regression check), `-DryRun`, `-Zip` (use this zip instead of building), `-IssuesDir` (write issue cards here instead of the config's `issues_dir`, for tests).

`-Only G3` and the like use the zip that is already installed. `-Only G0` without `build` uses `-Zip`, or else the newest `runs\*\build\<level>.zip`.

## Notes

- The digest writes issue cards into `<run>\issues`, first filled with the ref's committed `issues\Q-*.md` so ids continue and known defects match. A run never writes into a checkout. Triage copies the cards worth keeping into `issues\` on `dev`. `issues_dir` in the config or `-IssuesDir` overrides the folder. The G0 lint baseline alone gives about 280 cards (t406i, 9 Dec 2026), so do not commit a run's cards wholesale.
- Known G0 baseline on the t406i build: `qa/static_checks` exits 1 (high findings from known residuals). The run records it and carries on.
- Console errors that are the game's own are listed in `log_error_ignore`.
- Never pass the game's remote-MCP flag; `gamectl.py` never does.
