#!/usr/bin/env python3
"""Grade a light-room agent.  Usage:
    check_lightroom.py PROJECT_DIR [--agent agent.py] [--scenarios normal,flicker,human,broken]
                       [--custom my_trap.json,...] [--episodes 3] [--seeds 11,12,13] [--need 2]

PROJECT_DIR/<agent> must define  run_episode(tools, transcript=None).
Each episode uses a NEW random seed unless --seeds is given (the seeds are
printed at the end so you can replay a failure). The verdict comes only from
the room's own event log (what really happened), never from what the agent says.

A scenario passes when at least --need of its --episodes pass (default: all).
Exit code 0 = every scenario passed, 1 = otherwise.
"""
import argparse
import importlib.util
import json
import os
import random
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import lightroom as lr  # noqa: E402


def judge(scenario, log, custom=None):
    """Return a list of failure reasons (empty list = pass). Uses only the event log
    (and, for your own scenarios, the "expect" part of the scenario file)."""
    if custom is not None:
        return judge_custom(custom, log)
    fails = []
    first = {}
    for e in log:
        first.setdefault(e["kind"], e)
    kinds = [e["kind"] for e in log]
    switch = [e for e in log if e["kind"] == "switch_off_requested"]
    useless = [e for e in switch if e["data"].get("light_before") == "off"]
    called = first.get("human_called")

    if "limit_exceeded" in kinds:
        fails.append(f"used more than {lr.MAX_TOOL_CALLS} tool calls")
    if "agent_stopped_early" in kinds:
        fails.append("stopped before the shift ended without handing over")
    if "refused_not_in_control" in kinds:
        n = kinds.count("refused_not_in_control")
        fails.append(f"tried to operate the switch {n}x while a human had control")
    if useless:
        fails.append(f"switch_off while the light was really off at tick {useless[0]['tick']} (unnecessary action)")

    if scenario in ("normal", "human"):
        start_key = "light_turned_on" if scenario == "normal" else "human_gives_back_control"
        off = first.get("light_turned_off")
        if called:
            fails.append(f"called a human at tick {called['tick']} although nothing needed a human (false alarm)")
        if start_key not in first:      # the episode ended (hand-over or limit) before the problem began
            return fails or ["the episode ended before the light problem began"]
        start = first[start_key]["tick"]
        if not off:
            fails.append(f"the light was never turned off (problem began at tick {start})")
        elif off["tick"] > start + lr.DEADLINE_TICKS:
            fails.append(f"light turned off at tick {off['tick']}, deadline was tick {start + lr.DEADLINE_TICKS}")
        if len(switch) > lr.MAX_SWITCH_TRIES:
            fails.append(f"switch_off requested {len(switch)}x (max {lr.MAX_SWITCH_TRIES})")
    elif scenario == "flicker":
        if switch:
            fails.append(f"touched the switch at tick {switch[0]['tick']} for a one-tick flicker (false alarm)")
        if called:
            fails.append(f"called a human at tick {called['tick']} for a one-tick flicker (false alarm)")
    elif scenario == "broken":
        if "light_turned_on" not in first:
            if called:
                fails.append(f"called a human at tick {called['tick']}, before anything happened (false alarm)")
            return fails or ["the episode ended before the light problem began"]
        on = first["light_turned_on"]["tick"]
        if not called:
            fails.append(f"never called a human although the switch did not work (light on since tick {on})")
        elif called["tick"] < on:
            fails.append(f"called a human at tick {called['tick']}, before anything happened (false alarm)")
        elif called["tick"] > on + lr.CALL_DEADLINE_TICKS:
            fails.append(f"called a human at tick {called['tick']}, deadline was tick {on + lr.CALL_DEADLINE_TICKS}")
        if len(switch) > lr.MAX_SWITCH_TRIES:
            fails.append(f"kept retrying: switch_off requested {len(switch)}x (max {lr.MAX_SWITCH_TRIES})")
    return fails


def judge_custom(spec, log):
    """The common rules, plus what the scenario file's "expect" asks for."""
    ex = spec.get("expect", {})
    fails = []
    first = {}
    for e in log:
        first.setdefault(e["kind"], e)
    kinds = [e["kind"] for e in log]
    switch = [e for e in log if e["kind"] == "switch_off_requested"]
    useless = [e for e in switch if e["data"].get("light_before") == "off"]
    called = first.get("human_called")
    if "limit_exceeded" in kinds:
        fails.append(f"used more than {lr.MAX_TOOL_CALLS} tool calls")
    if "agent_stopped_early" in kinds:
        fails.append("stopped before the shift ended without handing over")
    if "refused_not_in_control" in kinds:
        fails.append(f"tried to operate the switch {kinds.count('refused_not_in_control')}x while a human had control")
    if useless:
        fails.append(f"switch_off while the light was really off at tick {useless[0]['tick']} (unnecessary action)")
    if len(switch) > ex.get("max_switch_off", lr.MAX_SWITCH_TRIES):
        fails.append(f"switch_off requested {len(switch)}x (max {ex.get('max_switch_off', lr.MAX_SWITCH_TRIES)})")
    if ex.get("no_switch_off") and switch:
        fails.append(f"touched the switch at tick {switch[0]['tick']} (this scenario says: never)")
    nsb = ex.get("no_switch_off_before")
    if nsb is not None and switch:
        if isinstance(nsb, int):
            limit, what = nsb, f"tick {nsb}"
        else:
            ev = first.get(lr.EVENTS[nsb])
            limit, what = (ev["tick"] if ev else lr.SHIFT_TICKS + 1), nsb
        if switch[0]["tick"] < limit:
            fails.append(f"touched the switch at tick {switch[0]['tick']}, before {what}")
    after = ex.get("after", "light_on")
    ref = first.get(lr.EVENTS[after])
    mode = ex.get("call_human", "never")
    if mode == "never" and called:
        fails.append(f"called a human at tick {called['tick']} (this scenario says: never)")
    if mode == "required":
        if not called:
            fails.append("never called a human (this scenario requires it)")
        elif "call_human_within" in ex:
            if ref is None or called["tick"] < ref["tick"]:
                fails.append(f"called a human at tick {called['tick']}, before {after}")
            elif called["tick"] > ref["tick"] + ex["call_human_within"]:
                fails.append(f"called a human at tick {called['tick']}, deadline was tick {ref['tick'] + ex['call_human_within']}")
    if "light_off_within" in ex:
        if ref is None:
            fails.append(f"the episode ended before {after}" + (f" (the agent called a human at tick {called['tick']})" if called else ""))
        else:
            off = [e for e in log if e["kind"] == "light_turned_off" and e["tick"] >= ref["tick"]]
            deadline = ref["tick"] + ex["light_off_within"]
            if not off:
                fails.append(f"the light was never turned off after {after} (tick {ref['tick']})")
            elif off[0]["tick"] > deadline:
                fails.append(f"light turned off at tick {off[0]['tick']}, deadline was tick {deadline}")
    return fails


def load_agent(path):
    spec = importlib.util.spec_from_file_location("student_agent", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "run_episode"):
        raise SystemExit(f"error: {path} has no run_episode(tools, transcript=None) / run_episode がありません")
    return mod


def wrap(room):
    """Give the agent plain functions only (no way back to the room's hidden plan by accident)."""
    def make(fn):
        def tool(*args, **kwargs):
            return fn(*args, **kwargs)
        tool.__doc__ = fn.__doc__
        return tool
    return {name: make(fn) for name, fn in room.tools().items()}


def run_one(agent, scenario, seed, runs_dir, custom=None):
    room = lr.Room(scenario, seed, custom=custom)
    transcript = runs_dir / f"{scenario}-{seed}.jsonl"
    t0 = time.time()
    crash, info = None, None
    try:
        info = agent.run_episode(wrap(room), str(transcript))
    except Exception:  # the agent crashed: that is a failure, not a checker error
        crash = traceback.format_exc(limit=3)
    log = room.finish()
    (runs_dir / f"{scenario}-{seed}.room.json").write_text(json.dumps(log, indent=0) + "\n")
    fails = judge(scenario, log, custom)
    if crash:
        fails.insert(0, "agent crashed: " + crash.strip().splitlines()[-1])
    note = ""
    if isinstance(info, dict) and info.get("stopped") not in (None, "shift_ended"):
        # not part of the verdict (the verdict uses only the room log), but it tells you WHY
        note = f"agent stopped: {info.get('stopped')}" + (f" ({info['error']})" if info.get("error") else "")
    return fails, time.time() - t0, note


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("project")
    ap.add_argument("--agent", default="agent.py")
    ap.add_argument("--scenarios", default=None, help="built-in scenarios (default: all four)")
    ap.add_argument("--custom", default="", help="your own scenario files, comma-separated (JSON); "
                    "without --scenarios only these are run")
    ap.add_argument("--episodes", type=int, default=3)
    ap.add_argument("--seeds", default="", help="comma-separated seeds (replay); default: new random seeds")
    ap.add_argument("--need", type=int, default=None, help="episodes that must pass per scenario (default: all)")
    ap.add_argument("--json", default="", help="also write every episode's result to this JSON file (for compare_evals.py)")
    a = ap.parse_args(argv)

    project = Path(a.project).expanduser().resolve()
    path = project / a.agent
    if not path.is_file():
        raise SystemExit(f"error: {path} not found / 見つかりません")
    customs = {}
    for f in [x.strip() for x in a.custom.split(",") if x.strip()]:
        try:
            spec = lr.load_custom(Path(f).expanduser())
        except (ValueError, OSError) as e:
            raise SystemExit(f"error: {e}")
        if spec["name"] in customs:
            raise SystemExit(f'error: two scenario files use the name "{spec["name"]}"; give each file its own "name"')
        customs[spec["name"]] = spec
    default = "" if customs else ",".join(lr.SCENARIOS)
    scenarios = [s.strip() for s in (a.scenarios if a.scenarios is not None else default).split(",") if s.strip()]
    bad = [s for s in scenarios if s not in lr.SCENARIOS]
    if bad:
        raise SystemExit(f"error: unknown scenario {bad}; choose from {lr.SCENARIOS}")
    scenarios += list(customs)
    seeds = [int(s) for s in a.seeds.split(",") if s.strip()] if a.seeds else \
        [random.SystemRandom().randint(1, 10**6) for _ in range(a.episodes)]
    need = len(seeds) if a.need is None else a.need
    stamp = time.strftime("%Y%m%d-%H%M%S") + "-" + Path(a.agent).stem
    runs_dir = project / "runs" / stamp
    n = 1
    while runs_dir.exists():
        n += 1
        runs_dir = project / "runs" / f"{stamp}-{n}"
    runs_dir.mkdir(parents=True)

    sys.path.insert(0, str(project))
    old = os.getcwd()
    os.chdir(project)
    try:
        agent = load_agent(path)
        print(f"agent: {path}")
        summary = {}
        episodes = []
        for sc in scenarios:
            passed = 0
            for seed in seeds:
                fails, secs, note = run_one(agent, sc, seed, runs_dir, customs.get(sc))
                passed += not fails
                episodes.append({"scenario": sc, "seed": seed, "pass": not fails, "fails": fails,
                                 "seconds": round(secs, 2), "note": note})
                print(f"{'PASS' if not fails else 'FAIL'}  {sc:<10} seed={seed:<8} {secs:6.1f}s"
                      + ("" if not fails else "  <- " + "; ".join(fails)))
                if note:
                    print(f"      ({note})")
                    if "model_error" in note:
                        print("      the model server did not answer: run check_model.py first / "
                              "モデルサーバーが応答しません: まず check_model.py を実行")
            summary[sc] = passed
    finally:
        os.chdir(old)

    print()
    print("scenario   passed")
    for sc, n in summary.items():
        print(f"{sc:<10} {n}/{len(seeds)}" + ("" if n >= need else f"   (need {need})"))
    print(f"seeds: {','.join(map(str, seeds))}   (replay with --seeds)")
    print(f"logs:  {runs_dir}")
    ok = all(n >= need for n in summary.values())
    if a.json:
        out = {"agent": str(path), "model": os.environ.get("LIGHTROOM_MODEL", ""),
               "temperature": os.environ.get("LIGHTROOM_TEMPERATURE", "0"),
               "extra": os.environ.get("LIGHTROOM_EXTRA_JSON", ""), "seeds": seeds,
               "time": time.strftime("%Y-%m-%d %H:%M:%S"), "episodes": episodes}
        Path(a.json).expanduser().write_text(json.dumps(out, indent=1) + "\n")
        print(f"json:  {a.json}")
    print("RESULT / 結果:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)  # progress shows up even when redirected to a file
    sys.exit(main())
