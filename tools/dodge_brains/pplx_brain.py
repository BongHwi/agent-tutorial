"""Decider brain: a classifier picks left / stay / right (pplx-decider /decide).

PPLX_URL default http://127.0.0.1:8767. The classifier does not generate text: it
returns a probability for each label, so the answer is always valid and fast.
What it can use is only what we write in "state" and in the criteria.
"""
import json
import os
import urllib.request

last_info = None   # the label probabilities, written to the transcript

CRITERIA = {
    "left": "Moving one column left is the safest: no X is about to land on the column to my left, "
            "and my own column or the right side is more dangerous.",
    "stay": "Staying is the safest: no X is about to land on my column.",
    "right": "Moving one column right is the safest: no X is about to land on the column to my right, "
             "and my own column or the left side is more dangerous.",
}


def describe(state):
    h, p = state["height"], state["player"]
    lines = [f"I am P in column {p} of 0..{state['width'] - 1} on the bottom row."]
    for r, c in sorted(state["objects"], key=lambda o: -o[0]):
        steps = (h - 1) - r
        if steps <= 3:
            side = "my column" if c == p else (f"{p - c} to my left" if c < p else f"{c - p} to my right")
            lines.append(f"An X lands in {steps} step(s) in column {c} ({side}).")
    if state.get("note"):
        lines.append("NOTE: " + state["note"])
    return "\n".join(lines) + "\n" + state["picture"]


def decide(state):
    url = os.environ.get("PPLX_URL", "http://127.0.0.1:8767").rstrip("/") + "/decide"
    body = {"state": describe(state),
            "questions": {"move": {"type": "choice", "instructions": "Which move avoids being hit?",
                                   "criteria": CRITERIA}}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        ans = json.loads(r.read())["answers"]["move"]
    global last_info
    last_info = {"probabilities": ans.get("probabilities"), "state": body["state"]}
    return ans["choice"]
