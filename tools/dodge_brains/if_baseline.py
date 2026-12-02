"""If-statement brain: avoid what will land next, then prefer columns with less coming."""


def decide(state):
    w, h, p = state["width"], state["height"], state["player"]
    danger = {}
    for r, c in state["objects"]:
        steps_away = (h - 1) - r            # 1 = lands on the next step
        danger[c] = danger.get(c, 0) + {1: 100, 2: 3, 3: 1}.get(steps_away, 0)
    best, best_score = "stay", None
    for move, q in (("stay", p), ("left", p - 1), ("right", p + 1)):
        if not 0 <= q < w:
            continue
        score = danger.get(q, 0) + 0.1 * abs(q - w // 2)
        if best_score is None or score < best_score:
            best, best_score = move, score
    return best
