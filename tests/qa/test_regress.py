"""T-310: regression gate. A planted regression is blocked; an unchanged or improved run passes. No game, no model.

The base run is a copy of the real QA run (H:\\BelfastData\\qa_run\\runs\\2026-12-09_210550) when it exists on this
PC, otherwise a small synthetic run of the same shape. Either way the accepted metrics are taken from the base."""
import copy
import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "qa"))
import regress as rg  # noqa: E402

REAL = Path(r"H:\BelfastData\qa_run\runs\2026-12-09_210550")
REAL_SEEDED = ROOT / "qa" / "accepted" / "belfast_slice.json"


def wj(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data), encoding="utf-8")


def make_run(dst: Path, findings, errors, by_kind, drive_summary, g4_findings, only=None):
    """A run folder in the shape run_qa.ps1 writes, with every output inside it."""
    wj(dst / "static" / "findings.json", {"findings": findings})
    wj(dst / "game" / "log-errors.json", {"errors": errors, "warnings": []})
    wj(dst / "probe" / "tests.json", {"byKind": by_kind, "failures": []})
    wj(dst / "drive" / "metrics.json", {"summary": drive_summary})
    wj(dst / "sweep" / "findings_image_judge.json", {"findings": g4_findings, "review_queue": [1, 2]})
    wj(dst / "summary.json", {
        "ref": "loop/x", "ref_sha": "abc", "run_dir": str(dst), "dry_run": False, "only": only or [],
        "gates": {g: {"result": "pass", "reason": ""} for g in ("G1", "G2", "G3", "G4")} | {"G0": {"result": "fail", "reason": ""}},
        "installed_zip": {"sha256": "zz"},
        "stages": {
            "build": {"outputs": {"zip_sha256": "zz"}},
            "G0": {"outputs": {"static_dir": str(dst / "static")}},
            "G1G2": {"outputs": {"probe_dir": str(dst / "probe"), "log_errors": str(dst / "game" / "log-errors.json")}},
            "G3": {"outputs": {"drive_dir": str(dst / "drive")}},
            "G4": {"outputs": {"findings": str(dst / "sweep" / "findings_image_judge.json")}},
        }})


def copy_real(dst: Path):
    s = json.loads((REAL / "summary.json").read_text(encoding="utf-8"))
    st = s["stages"]
    srcs = {"static": Path(st["G0"]["outputs"]["static_dir"]), "probe": Path(st["G1G2"]["outputs"]["probe_dir"]),
            "drive": Path(st["G3"]["outputs"]["drive_dir"]), "sweep": Path(st["G4"]["outputs"]["findings"]).parent}
    keep = {"static": ["findings.json"], "probe": ["tests.json"], "drive": ["metrics.json"],
            "sweep": ["findings_image_judge.json"]}
    for k, d in srcs.items():
        for name in keep[k]:
            (dst / k).mkdir(parents=True, exist_ok=True)
            shutil.copy2(d / name, dst / k / name)
    (dst / "game").mkdir(parents=True, exist_ok=True)
    shutil.copy2(st["G1G2"]["outputs"]["log_errors"], dst / "game" / "log-errors.json")
    st["G0"]["outputs"]["static_dir"] = str(dst / "static")
    st["G1G2"]["outputs"].update(probe_dir=str(dst / "probe"), log_errors=str(dst / "game" / "log-errors.json"))
    st["G3"]["outputs"]["drive_dir"] = str(dst / "drive")
    st["G4"]["outputs"]["findings"] = str(dst / "sweep" / "findings_image_judge.json")
    s["run_dir"] = str(dst)
    wj(dst / "summary.json", s)


@pytest.fixture
def base(tmp_path):
    run = tmp_path / "base"
    if REAL.is_dir():
        copy_real(run)
    else:
        fs = [{"kind": "terrain-step", "severity": "high"}] * 41 + [{"kind": "kerb-height", "severity": "medium"}] * 80
        make_run(run, fs, [], {"road": {"n": 409, "fail": 0}, "sidewalk": {"n": 263, "fail": 0}},
                 {"routes": 10, "completed": 10, "events": {"calming": 1}, "max_bump_ms2": 6.1,
                  "max_deviation_m": 4.6}, [])
    acc = tmp_path / "accepted.json"
    assert rg.main(["accept", "--run", str(run), "--out", str(acc)]) == 0
    return run, acc, tmp_path


def planted(base_run: Path, tmp: Path, name: str, edit):
    """Copy of the base run with one change applied by edit(run_dir)."""
    dst = tmp / name
    shutil.copytree(base_run, dst)
    s = json.loads((dst / "summary.json").read_text(encoding="utf-8"))
    base_s = str(base_run)
    text = json.dumps(s).replace(base_s.replace("\\", "\\\\"), str(dst).replace("\\", "\\\\"))
    (dst / "summary.json").write_text(text, encoding="utf-8")
    edit(dst)
    return dst


def edit_json(path: Path, fn):
    d = json.loads(path.read_text(encoding="utf-8"))
    fn(d)
    path.write_text(json.dumps(d), encoding="utf-8")


def verdict(run: Path, acc: Path, tmp: Path):
    out = tmp / (run.name + ".regression.json")
    code = rg.main(["compare", "--run", str(run), "--accepted", str(acc), "--out", str(out)])
    return code, json.loads(out.read_text(encoding="utf-8"))


def test_unchanged_copy_passes(base):
    run, acc, tmp = base
    code, v = verdict(planted(run, tmp, "same", lambda d: None), acc, tmp)
    assert code == 0 and v["result"] == "pass" and not v["regressions"] and v["compared"] >= 20


def test_real_run_against_seeded_baseline_passes():
    if not REAL.is_dir():
        pytest.skip("the real run is not on this PC")
    assert REAL_SEEDED.is_file()
    code = rg.main(["compare", "--run", str(REAL), "--accepted", str(REAL_SEEDED)])
    assert code == 0
    m = json.loads(REAL_SEEDED.read_text(encoding="utf-8"))
    assert m["metrics"]["g0.total"] == 321 and m["metrics"]["g0.high"] == 53
    assert set(m) >= {"run_id", "ref_sha", "zip_sha256", "metrics"} and "gate.G0" not in m["metrics"]


def drive(fn):
    return lambda d: edit_json(d / "drive" / "metrics.json", lambda j: fn(j["summary"]))


def add_high_finding(d):
    def f(j):
        j["findings"].append({"kind": "terrain-step", "severity": "high", "where": "x", "detail": "planted"})
    edit_json(d / "static" / "findings.json", f)


def new_console_error(d):
    edit_json(d / "game" / "log-errors.json", lambda j: j["errors"].append("E|GELua.planted| boom"))


def probe_failure(d):
    def f(j):
        j["byKind"]["road"]["fail"] = 5
    edit_json(d / "probe" / "tests.json", f)


def g4_finding(d):
    edit_json(d / "sweep" / "findings_image_judge.json", lambda j: j["findings"].append({"type": "planted"}))


def gate_fail(d):
    def f(j):
        j["gates"]["G2"]["result"] = "fail"
    edit_json(d / "summary.json", f)


def drop_to_nine(s):
    s["completed"] = 9


def add_crash(s):
    s["events"]["crash"] = 1


def worse_bump(s):
    s["max_bump_ms2"] = s["max_bump_ms2"] + 2.0


PLANTS = {
    "g3_nine_of_ten": (drive(drop_to_nine), "g3.routes_completed"),
    "g3_crash_event": (drive(add_crash), "g3.event.crash"),
    "g3_worse_bump": (drive(worse_bump), "g3.max_bump_ms2"),
    "g0_high_plus_one": (add_high_finding, "g0.high"),
    "g1_new_console_error": (new_console_error, "g1.console_errors"),
    "g2_probe_failures": (probe_failure, "g2.fail_rate.road"),
    "g4_new_finding": (g4_finding, "g4.findings"),
    "gate_word_fail": (gate_fail, "gate.G2"),
}


@pytest.mark.parametrize("name", sorted(PLANTS))
def test_planted_regression_is_blocked(base, name):
    run, acc, tmp = base
    edit, metric = PLANTS[name]
    code, v = verdict(planted(run, tmp, name, edit), acc, tmp)
    assert code == rg.EXIT_BLOCKED and v["result"] == "blocked"
    assert metric in {r["metric"] for r in v["regressions"]}, v


def test_g0_baseline_count_is_allowed_but_not_one_more(base):
    run, acc, tmp = base
    # G0 fails on the baseline: the word is "fail" in both runs and is not a metric
    code, v = verdict(planted(run, tmp, "g0same", lambda d: None), acc, tmp)
    assert code == 0
    code, v = verdict(planted(run, tmp, "g0plus", add_high_finding), acc, tmp)
    r = {x["metric"]: x for x in v["regressions"]}
    assert code == rg.EXIT_BLOCKED and r["g0.high"]["new"] == r["g0.high"]["old"] + 1


def test_bump_noise_inside_tolerance_passes(base):
    run, acc, tmp = base
    code, _ = verdict(planted(run, tmp, "noise", drive(lambda s: s.update(max_bump_ms2=s["max_bump_ms2"] + 0.2))), acc, tmp)
    assert code == 0


def test_improved_copy_passes(base):
    run, acc, tmp = base

    def better(d):
        def f(j):
            j["findings"] = j["findings"][:-1] if j["findings"] else j["findings"]
        edit_json(d / "static" / "findings.json", f)
        drive(lambda s: s.update(max_bump_ms2=1.0))(d)
    code, v = verdict(planted(run, tmp, "better", better), acc, tmp)
    assert code == 0 and v["result"] == "pass" and v["improved"]


def test_partial_run_is_not_compared_not_a_regression(base):
    run, acc, tmp = base

    def partial(d):                                  # like -Only build,G0: gates G1 to G4 never ran
        for sub in ("game", "probe", "drive", "sweep"):
            shutil.rmtree(d / sub)

        def f(j):
            j["only"] = ["build", "G0"]
            for g in ("G1", "G2", "G3", "G4"):
                j["gates"][g] = {"result": "not-run", "reason": "not selected"}
        edit_json(d / "summary.json", f)
    code, v = verdict(planted(run, tmp, "partial", partial), acc, tmp)
    assert code == 0 and v["result"] == "pass"
    listed = {r["metric"] for r in v["not_compared"]}
    assert {"g3.routes_completed", "g1.console_errors", "g4.findings", "gate.G3"} <= listed


def test_gate_that_did_not_run_in_a_full_run_is_blocked(base):
    run, acc, tmp = base

    def nothing_ran(d):
        shutil.rmtree(d / "drive")

        def f(j):
            j["gates"]["G3"] = {"result": "not-run", "reason": "level did not load"}
        edit_json(d / "summary.json", f)
    code, v = verdict(planted(run, tmp, "hole", nothing_ran), acc, tmp)
    assert code == rg.EXIT_BLOCKED and "gate.G3" in {r["metric"] for r in v["regressions"]}


def test_no_accepted_file_is_not_run(base):
    run, acc, tmp = base
    code, v = verdict(run, tmp / "missing.json", tmp)
    assert code == rg.EXIT_NOT_RUN and v["result"] == "not-run"


def test_accept_refuses_a_worse_run_unless_forced(base):
    run, acc, tmp = base
    worse = planted(run, tmp, "worse", add_high_finding)
    assert rg.main(["accept", "--run", str(worse), "--out", str(acc)]) == rg.EXIT_BLOCKED
    before = json.loads(acc.read_text(encoding="utf-8"))["metrics"]["g0.high"]
    assert rg.main(["accept", "--run", str(worse), "--out", str(acc), "--force"]) == 0
    assert json.loads(acc.read_text(encoding="utf-8"))["metrics"]["g0.high"] == before + 1


def test_accept_refuses_a_partial_run(base):
    run, acc, tmp = base
    part = planted(run, tmp, "part", lambda d: shutil.rmtree(d / "drive"))
    assert rg.main(["accept", "--run", str(part), "--out", str(tmp / "new.json")]) == rg.EXIT_ERROR
    assert not (tmp / "new.json").exists()
