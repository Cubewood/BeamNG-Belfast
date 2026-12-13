"""T-310 regression gate: compare a QA run with the last accepted metrics and block what got worse.

  regress.py compare --run <run folder> [--accepted qa/accepted/belfast_slice.json] [--out regression.json]
  regress.py accept  --run <run folder> [--out qa/accepted/belfast_slice.json] [--allow-partial] [--force]
  regress.py show    --run <run folder>        (print the flat metrics)

A run folder is what qa/run_qa.ps1 writes: summary.json names where the G0 to G4 outputs are. Metrics are flat
(`g3.routes_completed`, `g0.kind.terrain-step`, ...). Every metric has a good direction; a move the wrong way
(beyond a small tolerance for measured floats) is a regression. G0 is judged on its counts, not its pass/fail
word, because it fails on a known baseline. A metric a run did not measure is "not compared", never a regression.

Exit codes: 0 pass (equal or better), 10 blocked, 2 not-run (no accepted file, or nothing comparable), 1 error.
No game, no model. The accepted file holds metrics only plus run id, ref_sha and zip sha256.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ACCEPTED = ROOT / "qa" / "accepted" / "belfast_slice.json"

EXIT_PASS, EXIT_ERROR, EXIT_NOT_RUN, EXIT_BLOCKED = 0, 1, 2, 10

HIGHER_BETTER = {"g3.routes_completed"}
# counts of things that can appear under new names: a name missing on one side means zero
DYNAMIC_PREFIXES = ("g0.kind.", "g2.fail_rate.", "g3.event.")
# run-to-run noise allowed on measured floats; the accepted file may override (key "tolerance")
DEFAULT_TOLERANCE = {"g3.max_bump_ms2": 0.3, "g3.max_deviation_m": 0.5}
GATE_RANK = {"pass": 0, "fail": 1}
GROUPS = ("g0", "g1", "g2", "g3", "g4")


def load_json(path: Path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def try_json(path):
    try:
        if path and Path(path).is_file():
            return load_json(path)
    except (OSError, ValueError):
        pass
    return None


def stage_out(summary: dict, stage: str, key: str):
    return ((summary.get("stages") or {}).get(stage) or {}).get("outputs", {}).get(key)


def extract(run: Path) -> dict:
    """Flat metrics of a run folder. Only what the run actually measured is present."""
    summary = load_json(Path(run) / "summary.json")
    gates = summary.get("gates") or {}
    m: dict = {}

    def result(g):
        return (gates.get(g) or {}).get("result")

    # gate words for G1 to G4 (G0 is judged on counts)
    for g in ("G1", "G2", "G3", "G4"):
        if result(g) in GATE_RANK:
            m[f"gate.{g}"] = result(g)

    # G0
    sd = stage_out(summary, "G0", "static_dir")
    f = try_json(Path(sd) / "findings.json") if sd else None
    if f and isinstance(f.get("findings"), list):
        fs = f["findings"]
        m["g0.total"] = len(fs)
        m["g0.high"] = sum(1 for x in fs if x.get("severity") == "high")
        for x in fs:
            k = f"g0.kind.{x.get('kind', '?')}"
            m[k] = m.get(k, 0) + 1

    # G1: console errors beyond the ignore list
    le = try_json(stage_out(summary, "G1G2", "log_errors"))
    if le is not None and isinstance(le.get("errors"), list):
        m["g1.console_errors"] = len(le["errors"])

    # G2: probe failure rate per surface kind
    pd = stage_out(summary, "G1G2", "probe_dir")
    t = try_json(Path(pd) / "tests.json") if pd else None
    if t and isinstance(t.get("byKind"), dict):
        for kind, v in t["byKind"].items():
            n = v.get("n") or 0
            m[f"g2.fail_rate.{kind}"] = round((v.get("fail") or 0) / n, 4) if n else 0.0

    # G3
    dd = stage_out(summary, "G3", "drive_dir")
    d = try_json(Path(dd) / "metrics.json") if dd else None
    s = (d or {}).get("summary")
    if isinstance(s, dict) and "routes" in s:
        m["g3.routes_completed"] = s.get("completed", 0)
        m["g3.routes_incomplete"] = s["routes"] - s.get("completed", 0)
        for name, n in (s.get("events") or {}).items():
            m[f"g3.event.{name}"] = n
        if s.get("max_bump_ms2") is not None:
            m["g3.max_bump_ms2"] = round(float(s["max_bump_ms2"]), 3)
        if s.get("max_deviation_m") is not None:
            m["g3.max_deviation_m"] = round(float(s["max_deviation_m"]), 3)

    # G4: image judge findings (the review queue is not counted)
    fj = try_json(stage_out(summary, "G4", "findings"))
    if fj is not None and isinstance(fj.get("findings"), list):
        m["g4.findings"] = len(fj["findings"])
    return m


def top(key: str) -> str:
    return key.split(".")[0]


def is_dynamic(key: str) -> bool:
    return key.startswith(DYNAMIC_PREFIXES)


def compare(new: dict, old: dict, tolerance: dict | None = None, full_run: bool = False,
            new_gates: dict | None = None) -> dict:
    tol = dict(DEFAULT_TOLERANCE)
    tol.update(tolerance or {})
    regressions, improved, not_compared = [], [], []
    compared = 0
    new_tops = {top(k) for k in new}
    old_tops = {top(k) for k in old}
    for key in sorted(set(new) | set(old)):
        a, b = old.get(key), new.get(key)
        if a is None and is_dynamic(key) and top(key) in old_tops:
            a = 0
        if b is None and is_dynamic(key) and top(key) in new_tops:
            b = 0
        if a is None or b is None:
            # a gate that did not run in a full run, where the accepted run passed it, is a hole, not a skip
            if (b is None and key.startswith("gate.") and full_run and a == "pass"
                    and (new_gates or {}).get(key[5:]) == "not-run"):
                regressions.append({"metric": key, "old": a, "new": "not-run",
                                    "why": "gate did not run in a full run"})
                continue
            not_compared.append({"metric": key, "why": "not measured by this run" if b is None
                                 else "not in the accepted metrics"})
            continue
        compared += 1
        if key.startswith("gate."):
            ra, rb = GATE_RANK[a], GATE_RANK[b]
            if rb > ra:
                regressions.append({"metric": key, "old": a, "new": b})
            elif rb < ra:
                improved.append({"metric": key, "old": a, "new": b})
            continue
        t = float(tol.get(key, 0))
        sign = -1 if key in HIGHER_BETTER else 1
        delta = (b - a) * sign                      # positive: worse
        if delta > t + 1e-9:
            regressions.append({"metric": key, "old": a, "new": b})
        elif delta < -1e-9 and (-delta > t + 1e-9 or t == 0):
            improved.append({"metric": key, "old": a, "new": b})
    if regressions:
        result, reason = "blocked", f"{len(regressions)} metric(s) got worse than the accepted run"
    elif compared == 0:
        result, reason = "not-run", "nothing comparable between this run and the accepted metrics"
    else:
        result = "pass"
        reason = f"{compared} metric(s) compared, none worse ({len(improved)} better, {len(not_compared)} not compared)"
    return {"result": result, "reason": reason, "compared": compared, "regressions": regressions,
            "improved": improved, "not_compared": not_compared}


def provenance(run: Path) -> dict:
    s = load_json(Path(run) / "summary.json")
    zsha = stage_out(s, "build", "zip_sha256") or (s.get("installed_zip") or {}).get("sha256") or ""
    return {"run_id": Path(s.get("run_dir") or run).name or Path(run).name, "ref": s.get("ref", ""),
            "ref_sha": s.get("ref_sha", ""), "zip_sha256": zsha, "level": s.get("level", "")}


def cmd_compare(a) -> int:
    run = Path(a.run)
    if not (run / "summary.json").is_file():
        print(f"regress: no summary.json in {run}", file=sys.stderr)
        return EXIT_ERROR
    summary = load_json(run / "summary.json")
    new = extract(run)
    acc_path = Path(a.accepted)
    if not acc_path.is_file():
        verdict = {"result": "not-run", "reason": f"no accepted metrics file ({acc_path.name}); accept a run first",
                   "compared": 0, "regressions": [], "improved": [], "not_compared": []}
    else:
        acc = load_json(acc_path)
        gates = {g: (v or {}).get("result") for g, v in (summary.get("gates") or {}).items()}
        full = not summary.get("only") and not summary.get("dry_run")
        verdict = compare(new, acc.get("metrics", {}), acc.get("tolerance"), full, gates)
        verdict["accepted_run_id"] = acc.get("run_id", "")
        verdict["accepted_ref_sha"] = acc.get("ref_sha", "")
    verdict["run_id"] = run.name
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(json.dumps(verdict, indent=1) + "\n", encoding="utf-8", newline="\n")
    print_verdict(verdict)
    return {"pass": EXIT_PASS, "blocked": EXIT_BLOCKED, "not-run": EXIT_NOT_RUN}[verdict["result"]]


def print_verdict(v: dict) -> None:
    print(f"regression: {v['result']} - {v['reason']}")
    for r in v["regressions"]:
        print(f"  WORSE  {r['metric']}: {r['old']} -> {r['new']}" + (f" ({r['why']})" if r.get("why") else ""))
    for r in v["improved"]:
        print(f"  better {r['metric']}: {r['old']} -> {r['new']}")
    if v["not_compared"]:
        print("  not compared: " + ", ".join(r["metric"] for r in v["not_compared"]))


def cmd_accept(a) -> int:
    run = Path(a.run)
    if not (run / "summary.json").is_file():
        print(f"regress: no summary.json in {run}", file=sys.stderr)
        return EXIT_ERROR
    summary = load_json(run / "summary.json")
    if summary.get("dry_run"):
        print("regress: refusing to accept a dry run", file=sys.stderr)
        return EXIT_ERROR
    m = extract(run)
    missing = [g for g in GROUPS if g not in {top(k) for k in m}]
    if missing and not a.allow_partial:
        print(f"regress: run measured nothing for {', '.join(missing)}; use --allow-partial to accept anyway",
              file=sys.stderr)
        return EXIT_ERROR
    out = Path(a.out)
    tolerance = None
    if out.is_file():
        old = load_json(out)
        tolerance = old.get("tolerance")
        v = compare(m, old.get("metrics", {}), tolerance)
        if v["result"] == "blocked" and not a.force:
            print_verdict(v)
            print("regress: this run is worse than the accepted one; --force to accept it anyway", file=sys.stderr)
            return EXIT_BLOCKED
    doc = {"_note": "Accepted QA metrics (T-310). Written by qa/regress.py accept; metrics only, nothing from the game.",
           "schema": 1, **provenance(run), "accepted_at": dt.date.today().isoformat(),
           "tolerance": tolerance if tolerance is not None else DEFAULT_TOLERANCE, "metrics": m}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, sort_keys=False) + "\n", encoding="utf-8", newline="\n")
    print(f"accepted {len(m)} metrics from {run.name} into {out}")
    return EXIT_PASS


def cmd_show(a) -> int:
    print(json.dumps(extract(Path(a.run)), indent=1))
    return EXIT_PASS


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("compare")
    c.add_argument("--run", required=True)
    c.add_argument("--accepted", default=str(DEFAULT_ACCEPTED))
    c.add_argument("--out", default="")
    k = sub.add_parser("accept")
    k.add_argument("--run", required=True)
    k.add_argument("--out", default=str(DEFAULT_ACCEPTED))
    k.add_argument("--allow-partial", action="store_true")
    k.add_argument("--force", action="store_true")
    s = sub.add_parser("show")
    s.add_argument("--run", required=True)
    a = ap.parse_args(argv)
    try:
        return {"compare": cmd_compare, "accept": cmd_accept, "show": cmd_show}[a.cmd](a)
    except (OSError, ValueError, KeyError) as e:
        print(f"regress: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


if __name__ == "__main__":
    sys.exit(main())
