#!/usr/bin/env python3
"""A minimal LLM agent for the light room: this file IS the harness.

The loop is the whole idea of an agent:
    1. send the model: instructions + conversation so far + the list of tools
    2. the model answers with tool calls (or text)
    3. run each tool call against the room, append the result to the conversation
    4. repeat until the shift ends or we hit the request limit

Files next to this one:
    prompt.md   the instructions (system prompt) the model reads first
    skill.md    optional extra rules; appended to the prompt if it exists
    tools.json  the tools the model may use (OpenAI function-calling format)

The model server is any OpenAI-compatible endpoint (llama-server, Ollama, ...):
    LIGHTROOM_BASE_URL     default http://127.0.0.1:8080/v1
    LIGHTROOM_MODEL        default "local"
    LIGHTROOM_API_KEY      default "none"  (only if your server needs one; never commit it)
    LIGHTROOM_TEMPERATURE  default 0
    LIGHTROOM_MAX_TOKENS   default 1024
    LIGHTROOM_EXTRA_JSON   default ""  extra request fields as JSON, set by the instructor for
                           a particular model, e.g. {"chat_template_kwargs": {"enable_thinking": false}}

Run one episode by hand:
    python3 agent.py --scenario normal --seed 3
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_REQUESTS = 60        # model calls per episode; the agent gives up after this
REQUEST_TIMEOUT_S = 120  # one model call


def load_instructions():
    text = (HERE / "prompt.md").read_text()
    skill = HERE / "skill.md"
    if skill.exists():
        text += "\n\n" + skill.read_text()
    return text


def call_model(messages, tools):
    base = os.environ.get("LIGHTROOM_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    body = {
        "model": os.environ.get("LIGHTROOM_MODEL", "local"),
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": float(os.environ.get("LIGHTROOM_TEMPERATURE", "0")),
        "max_tokens": int(os.environ.get("LIGHTROOM_MAX_TOKENS", "1024")),
    }
    extra = os.environ.get("LIGHTROOM_EXTRA_JSON", "").strip()
    if extra:
        body.update(json.loads(extra))
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ.get("LIGHTROOM_API_KEY", "none")},
    )
    with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as r:
        reply = json.loads(r.read())
    choice = reply["choices"][0]
    return choice["message"], {"finish_reason": choice.get("finish_reason"), "usage": reply.get("usage")}


def run_episode(tools, transcript=None):
    """Run one shift. `tools` maps tool name -> function (given by the room).

    Returns a small summary dict. The checker does NOT trust it; it scores the room's own log.
    """
    specs = json.loads((HERE / "tools.json").read_text())
    allowed = {s["function"]["name"] for s in specs}
    messages = [
        {"role": "system", "content": load_instructions()},
        {"role": "user", "content": "Your shift has started. Use the tools."},
    ]
    log = open(transcript, "w") if transcript else None

    def record(kind, data):
        if log:
            log.write(json.dumps({"t": round(time.time(), 3), "kind": kind, "data": data}) + "\n")
            log.flush()

    record("request_setup", {"system": messages[0]["content"], "tools": sorted(allowed)})
    requests = 0
    ended = False
    while not ended and requests < MAX_REQUESTS:
        requests += 1
        t0 = time.time()
        try:
            msg, meta = call_model(messages, specs)
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            detail = str(e)
            if isinstance(e, urllib.error.HTTPError):
                detail += " " + e.read().decode(errors="replace")[:300]
            record("model_error", {"error": detail})
            if log:
                log.close()
            return {"requests": requests, "stopped": "model_error", "error": detail}
        record("model_reply", {"seconds": round(time.time() - t0, 2), "message": msg, **meta})
        calls = msg.get("tool_calls") or []
        for i, c in enumerate(calls):           # some servers omit ids; every call needs a unique one
            if not c.get("id"):
                c["id"] = f"call_{requests}_{i}"
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls} if calls
                        else {"role": "assistant", "content": msg.get("content") or ""})
        if not calls:
            messages.append({"role": "user", "content": "Call a tool. Plain text does nothing in the room."})
            continue
        for call in calls:
            name = call["function"]["name"]
            raw = call["function"].get("arguments") or "{}"
            try:
                args = raw if isinstance(raw, dict) else json.loads(raw)
            except json.JSONDecodeError:
                args = None
            if name not in allowed or name not in tools:
                result = {"ok": False, "error": f"unknown tool {name!r}"}
            elif not isinstance(args, dict):
                result = {"ok": False, "error": "arguments must be a JSON object"}
            else:
                try:
                    result = tools[name](**args)
                except TypeError as e:
                    result = {"ok": False, "error": f"bad arguments: {e}"}
            record("tool", {"name": name, "args": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
            if (result.get("observation") or {}).get("shift") == "ended":
                ended = True
                break
    if log:
        log.close()
    return {"requests": requests, "stopped": "shift_ended" if ended else "request_limit"}


if __name__ == "__main__":
    import argparse
    sys.path.insert(0, str(Path.home() / "agent-tutorial" / "tools"))
    from lightroom import Room, SCENARIOS
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", choices=SCENARIOS, default="normal")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--transcript", default="transcript.jsonl")
    a = ap.parse_args()
    room = Room(a.scenario, a.seed)
    print(run_episode(room.tools(), a.transcript))
    for e in room.finish():
        print(e["tick"], e["kind"], json.dumps(e["data"]) if e["data"] else "")
