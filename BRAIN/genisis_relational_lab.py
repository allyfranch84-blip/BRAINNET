"""Synthetic representation experiment; parts are supplied, not detected.
No capture, motor authority, persistent memory or operational integration.
"""
import random
from collections import Counter, defaultdict

LAYOUTS = {
    'A': {'red': (0, 0), 'green': (1, 0), 'blue': (0, 1)},
    'B': {'red': (0, 1), 'green': (1, 0), 'blue': (0, 0)},
    'C': {'red': (1, 0), 'green': (0, 0), 'blue': (0, 1)},
}
OPPOSITE = {'left': 'right', 'right': 'left', 'above': 'below', 'below': 'above'}


def features(parts, relational):
    keys = sorted(parts)
    tokens = set(keys)
    if relational:
        for i, a in enumerate(keys):
            for b in keys[i+1:]:
                x, y = parts[a]
                u, v = parts[b]
                dx, dy = u-x, v-y
                if abs(dx) > 1.3*abs(dy):
                    tokens.add((a, b, 'right' if dx > 0 else 'left'))
                elif abs(dy) > 1.3*abs(dx):
                    tokens.add((a, b, 'below' if dy > 0 else 'above'))
    return frozenset(tokens)


def example(rng, label, occlude=False):
    s = rng.uniform(.3, 5)
    x, y = rng.uniform(-10, 10), rng.uniform(-10, 10)
    parts = {k: (x+s*(u+rng.uniform(-.13, .13)), y+s*(v+rng.uniform(-.13, .13)))
             for k, (u, v) in LAYOUTS[label].items()}
    if occlude:
        del parts[rng.choice(list(parts))]
    return parts


def fit(rows, relational):
    counts, n = defaultdict(Counter), Counter()
    for label, parts in rows:
        counts[label].update(features(parts, relational))
        n[label] += 1
    return {k: frozenset(f for f, c in v.items() if c/n[k] >= .8)
            for k, v in counts.items()}


def predict(parts, model, relational, guarded=False):
    obs = features(parts, relational)
    if not guarded:
        viable = [k for k, v in model.items() if obs <= v]
    else:
        obs = {t for t in obs if isinstance(t, tuple)}
        candidates = []
        for label, proto in model.items():
            rel = {t for t in proto if isinstance(t, tuple)}
            if not any((a, b, OPPOSITE[d]) in obs for a, b, d in rel):
                candidates.append((label, len(rel & obs)))
        viable = [candidates[0][0]] if len(candidates) == 1 and candidates[0][1] >= 2 else []
    return viable[0] if len(viable) == 1 else None


def run():
    rng = random.Random(42)
    train = [(k, example(rng, k)) for k in LAYOUTS for _ in range(20)]
    rng = random.Random(99)
    complete = [(k, example(rng, k)) for k in LAYOUTS for _ in range(300)]
    occluded = [(k, example(rng, k, True)) for k in LAYOUTS for _ in range(300)]
    report = {}
    for name, relational, guarded in [('bag', False, False), ('relational', True, False),
                                      ('guarded', True, True)]:
        model = fit(train, relational)
        report[name] = {}
        for split, rows in [('complete', complete), ('occluded', occluded)]:
            preds = [predict(p, model, relational, guarded) for k, p in rows]
            report[name][split] = {'correct': sum(a == k for a, (k, _) in zip(preds, rows)),
                                   'abstained': sum(a is None for a in preds),
                                   'wrong': sum(a is not None and a != k for a, (k, _) in zip(preds, rows))}
    return report


if __name__ == '__main__':
    import json
    print(json.dumps(run(), indent=2))
