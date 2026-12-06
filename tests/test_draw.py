import random

from bot.draw import blocked_key, draw_cycle, is_feasible


def _assert_single_cycle(order, blocked):
    n = len(order)
    assert len(set(order)) == n
    nxt = {order[i]: order[(i + 1) % n] for i in range(n)}
    for u, v in nxt.items():
        assert u != v, "self edge"
        assert frozenset((u, v)) not in blocked, f"blocked edge {u}->{v}"
    start = order[0]
    seen = []
    cur = start
    for _ in range(n):
        assert cur not in seen
        seen.append(cur)
        cur = nxt[cur]
    assert cur == start


def test_basic_cycle():
    users = list(range(1, 11))
    order = draw_cycle(users, set())
    assert order is not None
    _assert_single_cycle(order, set())


def test_single_cycle_no_bidirectional_pairs():
    random.seed(42)
    for _ in range(50):
        n = random.randint(3, 15)
        users = random.sample(range(1000), n)
        order = draw_cycle(users, set())
        assert order is not None
        _assert_single_cycle(order, set())
        nxt = {order[i]: order[(i + 1) % n] for i in range(n)}
        for u, v in nxt.items():
            assert nxt[v] != u, "bidirectional pair found"


def test_blocked_pair_respected():
    random.seed(7)
    users = list(range(1, 13))
    blocked = {blocked_key(1, 2)}
    order = draw_cycle(users, blocked)
    assert order is not None
    _assert_single_cycle(order, blocked)


def test_too_few_users():
    assert draw_cycle([1], set()) is None
    assert draw_cycle([1, 2], set()) is None


def test_infeasible_small():
    # 3 users with one blocked pair: no Hamiltonian cycle exists.
    assert draw_cycle([1, 2, 3], {blocked_key(1, 2)}) is None
    # User blocked with everyone else: no allowed edges at all.
    users = [1, 2, 3, 4]
    blocked = {blocked_key(1, 2), blocked_key(1, 3), blocked_key(1, 4)}
    assert not is_feasible(users, blocked)
    assert draw_cycle(users, blocked) is None


def test_random_blocks_feasible():
    random.seed(123)
    for _ in range(30):
        n = random.randint(5, 12)
        users = list(range(1, n + 1))
        order = users[:]
        random.shuffle(order)
        good = {frozenset((order[i], order[(i + 1) % n])) for i in range(n)}
        all_pairs = {frozenset((a, b)) for i, a in enumerate(users) for b in users[i + 1:]}
        blockable = [p for p in all_pairs if p not in good]
        blocked = set(random.sample(blockable, k=min(6, len(blockable))))
        result = draw_cycle(users, blocked)
        assert result is not None
        _assert_single_cycle(result, blocked)
