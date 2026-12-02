"""LLM brain: one chat request per step, the answer must be one word.

DODGE_VIEW=picture (default) sends the board as text; DODGE_VIEW=facts sends the same
precomputed facts the decider brain gets ("an X lands in 1 step in my column"), so you
can compare model and representation separately.

Uses the same settings as the light room: LIGHTROOM_BASE_URL, LIGHTROOM_MODEL,
LIGHTROOM_API_KEY, LIGHTROOM_TEMPERATURE, LIGHTROOM_EXTRA_JSON (e.g. thinking off). No tools here: a
single word is the fastest answer a chat model can give.
"""
import json
import os
import urllib.request

from pplx_brain import describe

last_info = None   # the model's raw answer, written to the transcript

SYSTEM = ("You play a dodge game. Objects (X) fall one row per step. You are P on the bottom row. "
          "Each step you move one column left, stay, or move one column right; then every X falls one row. "
          "An X that lands on your column hits you. Answer with exactly one word: left, stay or right.")


def decide(state):
    base = os.environ.get("LIGHTROOM_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    body = {"model": os.environ.get("LIGHTROOM_MODEL", "local"), "temperature": float(os.environ.get("LIGHTROOM_TEMPERATURE", "0")), "max_tokens": 8,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": (describe(state) if os.environ.get("DODGE_VIEW") == "facts" else
                          f"Step {state['step']}. You are in column {state['player']} "
                          f"(0 = left edge, {state['width'] - 1} = right edge).\n{state['picture']}")
                          + (f"\nNOTE: {state['note']}" if state.get("note") and os.environ.get("DODGE_VIEW") != "facts" else "")
                          + "\nYour move?"}]}
    extra = os.environ.get("LIGHTROOM_EXTRA_JSON", "").strip()
    if extra:
        body.update(json.loads(extra))
    req = urllib.request.Request(base + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + os.environ.get("LIGHTROOM_API_KEY", "none")})
    with urllib.request.urlopen(req, timeout=60) as r:
        text = (json.loads(r.read())["choices"][0]["message"].get("content") or "").strip().lower()
    global last_info
    last_info = {"raw": text}
    for word in ("left", "right", "stay"):
        if word in text:
            return word
    return text or "(empty)"
