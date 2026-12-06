"""Random cyclic permutation with blocked-pair constraints.

The result is a single cycle: each participant gifts the next one in the
returned order, the last gifts the first. A single cycle over n >= 3
guarantees no bidirectional (u1 <-> u2) pairs by construction.
"""
from __future__ import annotations

import random
from typing import Sequence


def blocked_key(a: int, b: int) -> frozenset:
    return frozenset((a, b))


def _edge_ok(u: int, v: int, blocked: set[frozenset]) -> bool:
    return u != v and frozenset((u, v)) not in blocked


def _cycle_valid(order: Sequence[int], blocked: set[frozenset]) -> bool:
    n = len(order)
    return all(_edge_ok(order[i], order[(i + 1) % n], blocked) for i in range(n))


def is_feasible(user_ids: Sequence[int], blocked: set[frozenset]) -> bool:
    """Every participant must have at least one allowed incoming and outgoing edge."""
    ids = list(dict.fromkeys(user_ids))
    for u in ids:
        has_out = any(_edge_ok(u, v, blocked) for v in ids if v != u)
        has_in = any(_edge_ok(v, u, blocked) for v in ids if v != u)
        if not has_out or not has_in:
            return False
    return True


def draw_cycle(user_ids: Sequence[int], blocked: set[frozenset]) -> list[int] | None:
    """Return participants in cycle order, or None if no valid cycle exists."""
    ids = list(dict.fromkeys(user_ids))
    if len(ids) < 3:
        return None
    if not is_feasible(ids, blocked):
        return None
    # Fast path: random cyclic permutations until all edges are allowed.
    for _ in range(300):
        order = ids[:]
        random.shuffle(order)
        if _cycle_valid(order, blocked):
            return order
    return _backtrack(ids, blocked)


def _backtrack(ids: list[int], blocked: set[frozenset], node_limit: int = 300_000) -> list[int] | None:
    """Randomized Hamiltonian-cycle search over the allowed directed graph."""
    n = len(ids)
    start = random.choice(ids)
    pool = [u for u in ids if u != start]
    random.shuffle(pool)
    nodes = 0

    def dfs(path: list[int], remaining: set[int]) -> list[int] | None:
        nonlocal nodes
        nodes += 1
        if nodes > node_limit:
            return None
        last = path[-1]
        candidates = [v for v in remaining if _edge_ok(last, v, blocked)]
        random.shuffle(candidates)
        for v in candidates:
            if len(remaining) == 1 and not _edge_ok(v, start, blocked):
                continue
            path.append(v)
            remaining.discard(v)
            if len(path) == n:
                return list(path)
            result = dfs(path, remaining)
            if result is not None:
                return result
            path.pop()
            remaining.add(v)
        return None

    return dfs([start], set(pool))
