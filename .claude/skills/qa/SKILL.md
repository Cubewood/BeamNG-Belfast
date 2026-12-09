---
name: qa
description: Start the QA run (qa/run_qa.ps1, built in T-309) by hand, in the background. Refuses while BeamNG is running.
disable-model-invocation: true
model: claude-haiku-5-5
effort: low
allowed-tools: PowerShell(Test-Path *) PowerShell(Get-Process *) PowerShell(powershell.exe *)
---

Start the QA run by hand. Follow the steps in order and stop at the first one that says stop.

1. Run in PowerShell: `Test-Path qa/run_qa.ps1`. If it prints `False`, reply exactly `QA is not available yet: qa/run_qa.ps1 is built in T-309.` and stop.
2. Run in PowerShell: `$b=[bool](Get-Process -Name 'BeamNG*' -ErrorAction SilentlyContinue); "BEAMNG_RUNNING=$b"`
   - `BEAMNG_RUNNING=True`: reply `BeamNG is running; no QA run.` and stop.
3. Start it once, in the background, without arguments: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File qa/run_qa.ps1`. It takes about an hour and needs no input. Never start it a second time.
4. Reply in at most 3 lines: that it started, and that it ends by printing its result block (gates, installed zip, leftovers, DIGEST.md path; the digest is also copied to `H:\BelfastData\reports\latest\`). Do not wait for it. Do not edit anything. Never pass `-mcpremote` to anything.
