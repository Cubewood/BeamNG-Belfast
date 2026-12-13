"""Static checks of qa/run_qa.ps1, config/qa_run.json and docs/qa_run.md. No game, no model, nothing is run."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "qa" / "run_qa.ps1"
CONFIG = ROOT / "config" / "qa_run.json"
DOC = ROOT / "docs" / "qa_run.md"
STAGES = ("build", "G0", "install", "G1G2", "G3", "sweep", "G4", "regress", "digest")


def test_config_has_what_the_script_reads():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    for key in ("area", "dem", "level", "ref_default", "main_repo", "qa_run_root", "reports_latest", "qa_mods_dir",
                "issues_dir", "overall_timeout_s", "stop_on_g0_fail",
                "keep_build_days", "timeouts_s", "log_error_ignore"):
        assert key in cfg, key
    for t in ("prepare", "build", "G0", "install", "game_start", "game_load", "game_probes", "game_log",
              "game_stop", "G3", "sweep", "G4", "regress", "digest", "cleanup"):
        assert cfg["timeouts_s"][t] > 0, t
    for pat in cfg["log_error_ignore"]:
        re.compile(pat)
    assert cfg["level"] == "belfast_slice" and cfg["dem"] == "gpxz"
    assert cfg["qa_mods_dir"].lower().startswith("h:\\beamng-qa\\")


def test_script_never_registers_a_task_or_uses_the_remote_flag():
    text = SCRIPT.read_text(encoding="utf-8")
    for bad in ("Register-ScheduledTask", "schtasks", "mcpremote", "git add", "git push"):
        assert bad.lower() not in text.lower(), bad


def test_script_is_ascii_and_documented():
    text = SCRIPT.read_text(encoding="utf-8")
    assert all(ord(c) < 128 for c in text)
    doc = DOC.read_text(encoding="utf-8")
    for stage in STAGES:
        assert stage in doc, stage
        assert f"'{stage}'" in text, stage
    for code in (0, 1, 2, 3, 4, 5):
        assert re.search(rf"^\| {code} \|", doc, re.M), f"exit code {code} missing in docs/qa_run.md"


@pytest.mark.skipif(shutil.which("powershell") is None, reason="needs Windows PowerShell")
def test_script_has_no_clock_rules():
    text = SCRIPT.read_text(encoding="utf-8").lower()
    for gone in ("allowdaytime", "allow-daytime", "09:00", "18:00", "nightly", "reexec", "noupdate"):
        assert gone not in text, gone


@pytest.mark.skipif(shutil.which("powershell") is None, reason="needs Windows PowerShell")
def test_script_parses():
    cmd = ("$e=$null;$t=$null;[void][System.Management.Automation.Language.Parser]::ParseFile("
           f"'{SCRIPT}',[ref]$t,[ref]$e);if($e.Count){{$e|%{{$_.Message}};exit 1}}")
    r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout
