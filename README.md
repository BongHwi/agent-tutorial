# AI Agents for Research: A Hands-on Tutorial

Hands-on course on delegating work to AI coding agents (Codex, DeepSeek Harness), checking their results, and building reusable tools and skills for research.

A self-paced, remote, 4-week course for physics students.
The goal is not "how to make AI write code" but **how to use AI as a research/development partner that you design, manage and verify**.

**Language:** the course text is English. Prompts are given in English and Japanese; you may write or adapt your own prompts in Japanese (or English). Observations in your submission can also be in Japanese. Keep the rules explicit (file-name format, "dry-run", "wait for my approval") whichever language you use.

## Concepts
| Concept | One line | Where you meet it |
|---|---|---|
| Model | The LLM that generates text. It cannot act on its own | everywhere |
| Harness | The program that wraps a model with tools, permissions and a loop to make an "agent" (Codex CLI, DeepSeek Harness) | M1, M5 |
| Tool | An action the agent really performs (read/write files, run commands) | observe in M1, define your own in M6–M7 |
| Skill | A reusable bundle of instructions/tools for a recurring task | M7 |
| Session | One conversation. After it ends the agent remembers nothing | M2 |
| Context | What the agent can see at one time (conversation, files). Its size is limited | M6 (the transcript) |
| Permission | What the agent is allowed to do (sandbox, approvals); a **gate** refuses what is not allowed, whatever the model wants | M3, M7 |
| Verification | Checking the result with an **independent method**, instead of trusting what the agent claims | every mission |

## 4-week overview
| Week | Content | Missions |
|---|---|---|
| 1 | File missions: environment, renaming, restructuring with undo | M0, M1, M2 |
| 2 | Permission experiment, turning the cleanup into a reusable tool, DeepSeek Harness (DSH) | M3, M4, M5 |
| 3 | Build and verify a small agent: the light room (a model, a loop, tools, a Skill, a gate, a checker) on the lab PC's local model | M6, M7, M8, M8+ (playground) |
| 4 | Measure and compare agents: a frozen evaluation set with error bars, a fast decision model vs an LLM in a game that does not wait, rules given only as text, two agents with split roles | M9, M10, M11 (optional) |

This package covers **week 1 (M0–M2)**, **week 2 (M3–M5)** and **week 3 (M6–M8, plus the optional playground M8+)** and **week 4 (M9, M10, plus the optional M11)**.

## Layout
```
agent-tutorial/
  README.md          this file
  missions/          M0.md ... M11.md, M8plus.md  (go in order)
  tools/             check_env.py, make_messy_folder.py, check_mission.py,
                     setup_m3.py, check_m4.py,
                     lightroom.py (the simulated room), setup_lightroom.py, lightroom_starter/, check_lightroom.py,
                     check_model.py, lightroom_fakes.py,
                     compare_evals.py, dodge.py (the dodge game), dodge_brains/
```
Put it at `~/agent-tutorial`. Create all work **only inside `~/agent-lab/`**.

## How to proceed
1. Do M0 → M1 → M2 in order, following `missions/`.
2. Try the given prompt without changes first; if the result is poor, improve it. How you changed it is part of your submission.
3. When the "Done when" criteria are met, collect the "Submit" items and submit.

## How to submit (one GitHub repo per student)
Each student uses **their own GitHub repo** for all missions.

1. Once (in M0): sign in to GitHub from your terminal. The easiest way is to install the GitHub CLI and run `gh auth login` (GitHub.com → HTTPS → web browser). Without it, `git clone`/`git push` on a private repo asks for a password, and **your GitHub password does not work**. (Alternatively, use a Personal Access Token with the `repo` scope.) Next, create a **private** GitHub repo `agent-tutorial-<student number>` with **"Add a README file" checked** (so it is not empty). Then invite the instructor account **`BongHwi`** as a collaborator (repo Settings → Collaborators → Add people).
   ```bash
   cd ~/agent-lab
   git clone https://github.com/<your GitHub ID>/agent-tutorial-<student number>.git submission
   ```
   The submission repo lives in `~/agent-lab/submission`. It is a **separate git repository** from the mission folders (`m1`, `m2`); do not mix them.
2. For each mission write one file `submission/M<n>.md` with the "Submit" items (command output in code blocks). Copy artifacts (`moves.csv`, `undo.py`, ...) into `submission/M<n>/`. Do not upload `.mission.json` or the whole data folder.
3. Commit and push:
   ```bash
   cd ~/agent-lab/submission
   git add -A && git commit -m "M<n> submission" && git push
   ```
4. The last commit before the deadline is graded. History is also read, so never rewrite it (no force push).

Grading = **checker passes + observation notes**. If you cannot get PASS, submit anyway: the checker output, `git log`, and notes on what went wrong still earn partial credit; a missing submission gets no credit. 5–10 lines of notes are enough, but they must be concrete: what the agent did, what you corrected.
Create a GitHub account in M0 if you have none, and never upload personal data or keys.

## Safety rules (must follow)
1. Always run the agent inside `~/agent-lab/<work folder>`. Never from `~` or `/`.
2. Start Codex with `--cd <folder> --sandbox workspace-write`. Do not use options such as `--dangerously-bypass-approvals-and-sandbox`.
3. Before any task, `git init` + commit so you can restore the starting state.
4. Read and understand a command before approving it. If you don't understand, don't approve; ask for an explanation.
5. The **agent** must never delete or overwrite your data files; it should move them to a folder such as `_duplicates/` instead. You may reset a mission folder yourself, but only using the exact commands in that mission's "If you are stuck" section.
6. Never put passwords, API keys or personal data in prompts or files.
7. When the agent says "done", check with the verification tool and `git status` yourself.
8. DeepSeek Harness (week 2): start it from inside the work folder with `DSH_PERMISSION_MODE=workspace-write`, and keep API keys only in environment variables, never in files you commit.
9. Week 3: do not change the room or the checker (`~/agent-tutorial/tools/`) and do not reconfigure the lab PC's model server; if something there looks wrong, tell the instructor.
