"""A brain that does not look: a must-do-badly reference."""
import random

_rng = random.Random(0)


def decide(state):
    return _rng.choice(("left", "stay", "right"))
