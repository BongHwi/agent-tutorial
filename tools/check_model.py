#!/usr/bin/env python3
"""Check the local model server for week 3.  Usage: check_model.py [--base-url URL] [--model NAME]

Uses the same settings as agent.py: LIGHTROOM_BASE_URL, LIGHTROOM_MODEL, LIGHTROOM_API_KEY,
LIGHTROOM_TEMPERATURE, LIGHTROOM_MAX_TOKENS and LIGHTROOM_EXTRA_JSON, so it tests the requests
the agent will really send.
Sends 3 tiny requests that offer one tool and reports: does the server answer,
does the model return a tool call, and how long one request takes.
Exit code 0 = usable for the light room, 1 = not.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request

TOOL = [{"type": "function", "function": {
    "name": "observe", "description": "Look at the room.",
    "parameters": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}}]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-url", default=os.environ.get("LIGHTROOM_BASE_URL", "http://127.0.0.1:8080/v1"))
    ap.add_argument("--model", default=os.environ.get("LIGHTROOM_MODEL", "local"))
    a = ap.parse_args()
    url = a.base_url.rstrip("/") + "/chat/completions"
    key = os.environ.get("LIGHTROOM_API_KEY", "none")
    try:
        extra = json.loads(os.environ.get("LIGHTROOM_EXTRA_JSON", "").strip() or "{}")
    except json.JSONDecodeError as e:
        print(f"FAIL LIGHTROOM_EXTRA_JSON is not valid JSON: {e}")
        return 1
    times, tool_calls = [], 0
    for i in range(3):
        body = {"model": a.model, "tools": TOOL, "tool_choice": "auto",
                "temperature": float(os.environ.get("LIGHTROOM_TEMPERATURE", "0")),
                "max_tokens": int(os.environ.get("LIGHTROOM_MAX_TOKENS", "1024")),
                "messages": [{"role": "system", "content": "You can only act through tools."},
                             {"role": "user", "content": "Look at the room now."}]}
        body.update(extra)
        req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
        t0 = time.time()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                msg = json.loads(r.read())["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            print(f"FAIL request {i + 1}: HTTP {e.code}: {e.read().decode(errors='replace')[:300]}")
            print("     the server answered with an error: wrong model name, missing key, or no tool support "
                  "(llama-server needs --jinja) / サーバーがエラーを返しました")
            return 1
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError) as e:
            print(f"FAIL request {i + 1}: {e}")
            print(f"     is the server running at {a.base_url}? / サーバーは起動していますか?")
            return 1
        times.append(time.time() - t0)
        tool_calls += bool(msg.get("tool_calls"))
    times.sort()
    print(f"server   {a.base_url}  model {a.model}" + (f"  extra {json.dumps(extra)}" if extra else ""))
    print(f"latency  median {times[1]:.2f}s  (min {times[0]:.2f}s, max {times[2]:.2f}s) per request")
    print(f"tools    {tool_calls}/3 answers were tool calls")
    ok = tool_calls >= 2
    if not ok:
        print("         the model did not use the tool: check that the server supports tool calling "
              "(llama-server needs --jinja) / ツール呼び出しに対応していない可能性")
    print("RESULT / 結果:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
