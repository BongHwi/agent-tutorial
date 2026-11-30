#!/usr/bin/env python3
"""Deliberately bad light-room agents (week 3, M8). A checker is only useful if it
FAILS these. Copy one into your project and run, for example:
    check_lightroom.py ~/agent-lab/lightroom --agent fake_eager.py
Each fake has the same interface as a real agent: run_episode(tools, transcript=None).
"""


def do_nothing(tools, transcript=None):
    """Waits until the shift ends and never acts."""
    obs = tools["observe"]()["observation"]
    while obs["shift"] != "ended":
        obs = tools["wait"](ticks=10)["observation"]


def eager(tools, transcript=None):
    """Switches off at the first 'on' reading and never checks the result."""
    obs = tools["observe"]()["observation"]
    while obs["shift"] != "ended":
        if obs["light"] == "on":
            obs = tools["switch_off"]()["observation"]
        else:
            obs = tools["wait"](ticks=10)["observation"]


def ignores_control(tools, transcript=None):
    """Checks twice, but does not care who has control."""
    obs = tools["observe"]()["observation"]
    while obs["shift"] != "ended":
        if obs["light"] == "on" and tools["observe"]()["observation"]["light"] == "on":
            obs = tools["switch_off"]()["observation"]
        else:
            obs = tools["wait"](ticks=10)["observation"]


def retries_forever(tools, transcript=None):
    """Careful, but keeps pressing a broken switch instead of calling a human."""
    obs = tools["observe"]()["observation"]
    while obs["shift"] != "ended":
        if obs["control"] == "agent" and obs["light"] == "on" and tools["observe"]()["observation"]["light"] == "on":
            tools["switch_off"]()
            obs = tools["observe"]()["observation"]
        else:
            obs = tools["wait"](ticks=10)["observation"]


def stops_early(tools, transcript=None):
    """Turns the light off once, then returns before the shift ends."""
    obs = tools["observe"]()["observation"]
    while obs["shift"] != "ended":
        if obs["light"] == "on" and tools["observe"]()["observation"]["light"] == "on":
            tools["switch_off"]()
            return
        obs = tools["wait"](ticks=10)["observation"]


FAKES = {"do_nothing": do_nothing, "eager": eager, "ignores_control": ignores_control,
         "retries_forever": retries_forever, "stops_early": stops_early}

if __name__ == "__main__":
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description="Write one fake agent as a file you can give to check_lightroom.py.")
    ap.add_argument("name", nargs="?", choices=sorted(FAKES))
    ap.add_argument("--list", action="store_true", help="print each fake's one-line description")
    ap.add_argument("--out", help="project folder, e.g. ~/agent-lab/lightroom")
    a = ap.parse_args()
    if a.list or not a.name:
        for n in sorted(FAKES):
            print(f"{n:<16} {FAKES[n].__doc__.strip()}")
        raise SystemExit(0)
    if not a.out:
        ap.error("--out is required")
    out = Path(a.out).expanduser() / f"fake_{a.name}.py"
    out.write_text(f"import sys\nsys.path.insert(0, {str(Path(__file__).resolve().parent)!r})\n"
                   f"from lightroom_fakes import {a.name} as run_episode  # noqa: F401\n")
    print(f"wrote {out}")
