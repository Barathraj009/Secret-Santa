"""Secret Santa assignment engine: pure Python, no I/O, fully unit-tested."""
import random


class AssignmentError(Exception):
    pass


class _Limit(Exception):
    pass


def _expand(pairs):
    """Unordered restricted pairs -> directed forbidden set (neither may gift the other)."""
    out = set()
    for a, b in pairs:
        out.add((a, b))
        out.add((b, a))
    return out


def validate(assignments, ids, pairs=()):
    """Raise AssignmentError unless assignments is a valid, complete Secret Santa draw."""
    ids = list(ids)
    fb = _expand(pairs)
    if set(assignments) != set(ids):
        raise AssignmentError("Every participant must have exactly one recipient")
    values = list(assignments.values())
    if len(set(values)) != len(values) or set(values) != set(ids):
        raise AssignmentError("Every participant must receive exactly one gift")
    for giver, recipient in assignments.items():
        if giver == recipient:
            raise AssignmentError("Self-assignment is not allowed")
        if (giver, recipient) in fb:
            raise AssignmentError("Assignment violates a restricted pairing")


def _solve(givers, receivers, forbidden, fixed, strict, rng, limit):
    """Randomised backtracking. `fixed` = assignments kept as-is (used for reciprocity checks)."""
    givers = list(givers)
    rng.shuffle(givers)
    options = {g: [r for r in receivers if r != g and (g, r) not in forbidden] for g in givers}
    givers.sort(key=lambda g: len(options[g]))  # most constrained first (stable => random ties)
    result, used, nodes = {}, set(), [0]

    def reciprocal(g, r):
        return fixed.get(r) == g or result.get(r) == g

    def bt(i):
        if i == len(givers):
            return True
        nodes[0] += 1
        if nodes[0] > limit:
            raise _Limit()
        g = givers[i]
        cands = [r for r in options[g] if r not in used and not (strict and reciprocal(g, r))]
        rng.shuffle(cands)
        for r in cands:
            result[g] = r
            used.add(r)
            if bt(i + 1):
                return True
            del result[g]
            used.discard(r)
        return False

    try:
        return dict(result) if bt(0) else None
    except _Limit:
        return None


def assign(participants, pairs=(), rng=None, avoid_reciprocal=True):
    """Full draw. Tries to avoid A->B / B->A pairs first, then relaxes that (never the hard rules)."""
    ids = list(dict.fromkeys(participants))
    if len(ids) < 2:
        raise AssignmentError("At least 2 participants are required")
    rng = rng or random.SystemRandom()
    fb = _expand(pairs)
    for strict in ([True, False] if avoid_reciprocal else [False]):
        res = _solve(ids, ids, fb, {}, strict, rng, 50_000 if strict else 500_000)
        if res:
            validate(res, ids, pairs)
            return res
    raise AssignmentError("No valid assignment exists with the current restrictions")


def reassign(current, remaining, pairs=(), rng=None):
    """Late dropout. Keep as many existing assignments as possible, re-solve only what is broken.

    Releases the fewest extra assignments needed (k = 0, 1, 2, ...). Preserving assignments
    has priority over avoiding reciprocal pairs. The result is validated before returning, so
    callers can persist it safely; on failure AssignmentError is raised and nothing changes.
    """
    ids = list(dict.fromkeys(remaining))
    if len(ids) < 2:
        raise AssignmentError("At least 2 participants are required")
    rng = rng or random.SystemRandom()
    idset, fb = set(ids), _expand(pairs)
    kept = {g: r for g, r in current.items() if g in idset and r in idset}
    for k in range(len(kept) + 1):
        for strict in (True, False):
            for _ in range(1 if k == 0 else 25):
                released = set(rng.sample(sorted(kept), k))
                fixed = {g: r for g, r in kept.items() if g not in released}
                free_g = [i for i in ids if i not in fixed]
                taken = set(fixed.values())
                free_r = [i for i in ids if i not in taken]
                res = _solve(free_g, free_r, fb, fixed, strict, rng, 20_000)
                if res is not None:
                    full = {**fixed, **res}
                    validate(full, ids, pairs)
                    return full
    raise AssignmentError("Could not reassign without breaking a restriction; remove a restriction and retry")
