#!/usr/bin/env python3
"""Dodge: objects fall, the agent moves left / stay / right.

The board is WIDTH columns x HEIGHT rows. Row 0 is the top, and the player stands on
the bottom row (HEIGHT-1). Every step: the agent's move is applied, then every
object falls one row; an object that reaches the bottom row in the player's
column is a HIT. New objects appear in the top row (decided by the seed; a row
never blocks every column).

A "brain" is a Python file with   decide(state) -> "left" | "stay" | "right".
It may also set a module variable `last_info` (raw model answer, probabilities...)
after each decision; this is written to the transcript so you can see why the brain chose that move.
state = {"step", "width", "height", "player" (column), "objects" ([row, col] list),
         "picture" (the board as text, P = player, X = object),
         "note" (only while a rule change is active: free text)}.

Rule changes, given only in text (state["note"], from step 30 on):
  --rule reversed   the controls are reversed ("left" moves the player right). A brain can
                    also find this out by watching where its own moves take it.
  --rule wind       every object lands one column to the LEFT of where it is drawn. The
                    state never shows this (state does not include hits), so only a brain that reads the
                    note can know it.
A brain that reads the note can adapt; an if-brain needs new code. --note "TEXT" replaces the wording
of the note (the rule stays the same), to check that a brain understands the rule and did
not just match one sentence.

Two modes:
  turn      the game waits for every decision (thinking time is free)
  realtime  the game does not wait: each step lasts --tick seconds; while the brain
            is still thinking the player stands still, and the decision is applied
            late, to a board that has moved on

Usage:
  dodge.py --brain dodge_brains/if_baseline.py --mode turn --seeds 1,2,3
  dodge.py --brain my_brain.py --mode realtime --tick 0.5 --seeds 1,2,3   (try 0.5, 0.2, 0.1)
  dodge.py --brain my_brain.py --rule wind --time-limit 150   (stop if a brain hangs)
  dodge.py --play --seed 1        # play it yourself (a = left, s = stay, d = right, q = quit)
"""
import argparse
import hashlib
import importlib.util
import json
import os
import random
import statistics
import sys
import time
from pathlib import Path

WIDTH, HEIGHT = 7, 8
STEPS = 60
MOVES = ("left", "stay", "right")


RULES = {
    "none": None,
    "reversed": (30, "From now on the controls are reversed: 'left' moves you one column RIGHT "
                     "and 'right' moves you one column LEFT."),
    "wind": (30, "From now on a strong wind blows from the right: every object lands one column to the LEFT "
                 "of where it is drawn. Objects drawn in the leftmost column are blown off the board."),
}


class Game:
    def __init__(self, seed, width=WIDTH, height=HEIGHT, steps=STEPS, rule="none", note=None):
        h = hashlib.sha256(f"dodge:1:{seed}".encode()).hexdigest()
        self.rng = random.Random(int(h[:16], 16))
        self.width, self.height, self.steps = width, height, steps
        self.player = width // 2
        self.objects = []          # [row, col]
        self.step = 0
        self.hits = 0
        self.log = []
        if rule not in RULES:
            raise ValueError(f"unknown rule {rule!r}; choose from {sorted(RULES)}")
        self.rule = RULES[rule]
        self.name = rule
        if self.rule and note:
            self.rule = (self.rule[0], note)

    @property
    def active(self):                      # the rule change is in force
        return bool(self.rule) and self.step >= self.rule[0]

    @property
    def reversed(self):
        return self.active and self.name == "reversed"

    def landing(self, col):
        """Column where an object drawn in column col lands (None: off the board)."""
        if self.active and self.name == "wind":
            return col - 1 if col > 0 else None
        return col

    def state(self):
        s = {"step": self.step, "width": self.width, "height": self.height, "player": self.player,
             "objects": [list(o) for o in sorted(self.objects)], "picture": self.picture()}
        if self.active:
            s["note"] = self.rule[1]
        return s

    def picture(self):
        rows = [["." for _ in range(self.width)] for _ in range(self.height)]
        for r, c in self.objects:
            rows[r][c] = "X"
        bottom = rows[self.height - 1]
        bottom[self.player] = "*" if bottom[self.player] == "X" else "P"
        return "\n".join(" ".join(r) for r in rows)

    @property
    def over(self):
        return self.step >= self.steps

    def advance(self, move):
        """One step of game time."""
        if move not in MOVES:
            move = "stay"
        if self.reversed and move != "stay":
            move = "right" if move == "left" else "left"
        if move == "left":
            self.player = max(0, self.player - 1)
        elif move == "right":
            self.player = min(self.width - 1, self.player + 1)
        self.objects = [[r + 1, c] for r, c in self.objects if r + 1 < self.height]
        hit = any(r == self.height - 1 and self.landing(c) == self.player for r, c in self.objects)
        self.hits += hit
        self.objects = [o for o in self.objects if o[0] < self.height - 1]   # landed objects vanish
        if self.step % 2 == 0:                                               # a new row every 2 steps
            n = self.rng.choice((1, 1, 2, 2, 3))
            cols = self.rng.sample(range(self.width), min(n, self.width - 1))
            self.objects += [[0, c] for c in cols]
        self.step += 1
        self.log.append({"step": self.step, "move": move, "player": self.player, "hit": hit})
        return hit


def best_possible(seed, rule="none"):
    """Fewest hits any player could get on this seed (it knows the future and the rule; for reference only).
    Reversing the controls does not change which columns are reachable; the wind changes where objects land."""
    g = Game(seed, rule=rule)
    landing = []                     # for each step: columns that land on the bottom row
    while not g.over:
        cols = {g.landing(c) for r, c in g.objects if r + 1 == g.height - 1} - {None}
        landing.append(cols)
        g.advance("stay")
    inf = float("inf")
    cost = {g.width // 2: 0}
    for cols in landing:
        nxt = {}
        for p, h in cost.items():
            for q in (p - 1, p, p + 1):
                if 0 <= q < g.width:
                    v = h + (q in cols)
                    if v < nxt.get(q, inf):
                        nxt[q] = v
        cost = nxt
    return min(cost.values())


def load_brain(path):
    sys.path.insert(0, str(Path(path).resolve().parent))   # a brain may import its neighbours
    spec = importlib.util.spec_from_file_location("brain", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "decide"):
        raise SystemExit(f"error: {path} has no decide(state)")
    return mod


def wait_until(deadline):
    """Sleep until time.perf_counter() reaches deadline, in short naps (one long sleep can
    overshoot by 0.1 s or more on macOS, which would slow the game down)."""
    while True:
        left = deadline - time.perf_counter()
        if left <= 0:
            return
        time.sleep(min(left, 0.002))


def play_episode(brain, seed, mode="turn", tick=0.5, transcript=None, rule="none", note=None):
    g = Game(seed, rule=rule, note=note)
    lat, missed, bad = [], 0, 0
    threatened = escaped = 0     # steps where standing still would be a hit, and how many of those were dodged
    out = open(transcript, "w") if transcript else None
    while not g.over:
        s = g.state()
        t0 = time.perf_counter()
        try:
            move = brain.decide(s)
        except Exception as e:  # a crashing brain stands still
            move = f"error: {e}"
        dt = time.perf_counter() - t0
        lat.append(dt)
        if move not in MOVES:
            bad += 1
        if mode == "realtime":
            late = int(dt // tick)            # whole steps that passed while thinking
            for _ in range(min(late, g.steps - g.step)):
                g.advance("stay")
                missed += 1
            if g.over:
                break
        danger = g.player in {g.landing(c) for r, c in g.objects if r + 1 == g.height - 1}
        hit = g.advance(move if move in MOVES else "stay")
        threatened += danger
        escaped += danger and not hit
        if out:
            out.write(json.dumps({"step": g.step, "seconds": round(dt, 3), "move": move,
                                  "hit": g.log[-1]["hit"], "state": s["picture"],
                                  "info": getattr(brain, "last_info", None)}, default=str) + "\n")
        if mode == "realtime":                # the world does not wait, but it does not run ahead either:
            wait_until(t0 + (late + 1) * tick)    # each step lasts tick seconds of real time
    if out:
        out.close()
    return {"seed": seed, "hits": g.hits, "steps": g.steps, "decisions": len(lat),
            "missed_steps": missed, "bad_answers": bad, "threatened": threatened, "escaped": escaped,
            "median_s": round(statistics.median(lat), 3) if lat else 0, "max_s": round(max(lat), 3) if lat else 0}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Dodge the falling objects.")
    ap.add_argument("--brain")
    ap.add_argument("--mode", choices=("turn", "realtime"), default="turn")
    ap.add_argument("--tick", type=float, default=0.5, help="seconds per step in realtime mode")
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--rule", choices=sorted(RULES), default="none", help="a rule change given only as text")
    ap.add_argument("--note", default="", help="with --rule: replace the wording of the note (same rule)")
    ap.add_argument("--time-limit", type=float, default=0, help="stop the whole run after this many seconds "
                    "(a brain that waits forever cannot hang the game; works on macOS and Linux)")
    ap.add_argument("--runs", default="", help="folder for transcripts (optional)")
    ap.add_argument("--play", action="store_true", help="play it yourself, turn by turn")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    if a.time_limit > 0:
        import threading

        def stop():
            print(f"stopped: time limit of {a.time_limit:g} s reached (the brain did not return in time)", flush=True)
            os._exit(3)
        t = threading.Timer(a.time_limit, stop)
        t.daemon = True
        t.start()
    if a.play:
        g = Game(a.seed, rule=a.rule, note=a.note or None)
        keys = {"a": "left", "s": "stay", "d": "right", "": "stay"}
        while not g.over:
            print(f"\nstep {g.step}/{g.steps}  hits {g.hits}\n{g.picture()}")
            if g.active:
                print("NOTE: " + g.rule[1])
            k = input("a/s/d > ").strip().lower()
            if k == "q":
                break
            if g.advance(keys.get(k, "stay")):
                print("HIT!")
        print(f"\nhits: {g.hits}")
        return 0
    if not a.brain:
        raise SystemExit("error: give --brain FILE (or --play)")
    brain = load_brain(Path(a.brain).expanduser().resolve())
    runs = Path(a.runs) if a.runs else None
    if runs:
        runs.mkdir(parents=True, exist_ok=True)
    seeds = [int(x) for x in a.seeds.split(",") if x.strip()]
    print(f"brain: {a.brain}   mode: {a.mode}" + (f"   tick: {a.tick}s" if a.mode == "realtime" else "")
          + (f"   rule: {a.rule}" if a.rule != "none" else ""))
    total, t0 = 0, time.time()
    for seed in seeds:
        r = play_episode(brain, seed, a.mode, a.tick, runs / f"{a.mode}-{a.rule}-{seed}.jsonl" if runs else None, a.rule, a.note or None)
        total += r["hits"]
        print(f"seed={seed:<6} hits {r['hits']:>2}/{r['steps']} (best {best_possible(seed, a.rule)})  decisions {r['decisions']:>2}  "
              f"missed steps {r['missed_steps']:>2}  bad answers {r['bad_answers']}  "
              f"escaped {r['escaped']}/{r['threatened']}  "
              f"median {r['median_s']:.3f}s  max {r['max_s']:.3f}s")
    print(f"total hits: {total}  ({time.time() - t0:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(line_buffering=True)
    sys.exit(main())
