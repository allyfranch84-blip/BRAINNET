"""GENESIS: synthetic intervention test of minimal self/world distinction.
No sensors, motor input, consciousness measurement or operational integration.
"""
import random

def identify(rows):
    # Exact toy dynamics; never equate a correlated candidate with consciousness.
    candidates = set(range(3))
    for command, observed in rows:
        candidates &= {i for i, motion in enumerate(observed) if motion == command}
    return next(iter(candidates)) if len(candidates) == 1 else None

def trial(seed, mode, n=16):
    rng = random.Random(seed)
    own = rng.randrange(3)
    decoy = (own + 1) % 3
    rows = []
    for _ in range(n):
        external = rng.choice((-1, 0, 1))
        command = rng.choice((-1, 0, 1)) if mode != "passive" else external
        observed = [rng.choice((-1, 0, 1)) for _ in range(3)]
        observed[own] = command
        observed[decoy] = command if mode == "perfect_mimic" else external
        if mode == "disconnected":
            observed[own] = 2
            observed[decoy] = 2
            observed[(own + 2) % 3] = 2
        rows.append((command, observed))
    return own, identify(rows)

def run():
    report = {}
    for mode in ("passive", "intervention", "perfect_mimic", "disconnected"):
        pairs = [trial(seed, mode) for seed in range(1000, 2000)]
        report[mode] = {
            "correct": sum(p == t for t, p in pairs),
            "wrong": sum(p is not None and p != t for t, p in pairs),
            "abstain": sum(p is None for t, p in pairs),
        }
    return report

if __name__ == "__main__":
    import json
    print(json.dumps(run(), indent=2))
