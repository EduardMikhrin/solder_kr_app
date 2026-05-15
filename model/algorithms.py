"""
model/algorithms.py
Алгоритми розв'язання задачі маршрутизації паяльної головки.

Реалізовано:
    solve_greedy  — жадібний алгоритм (найближчий сусід + дозаправка)
    solve_dp      — точний алгоритм динамічного програмування за підмножинами
"""

from __future__ import annotations
import itertools
import time
from typing import List, Tuple

from .problem import ProblemInstance, Solution


# ══════════════════════════════════════════════════════════════════
# Жадібний алгоритм  O(n²)
# ══════════════════════════════════════════════════════════════════

def solve_greedy(task: ProblemInstance) -> Solution:
    """
    Жадібний алгоритм (евристика найближчого сусіда з ресурсним обмеженням).

    На кожному кроці обирається найближча допустима точка (q_i ≤ залишок припою).
    Якщо таких точок немає — повернення на базу та дозаправка.

    Складність: O(n²).
    """
    t0 = time.perf_counter()
    n = len(task.points)
    unvisited = set(range(1, n + 1))
    routes: List[List[int]] = []
    total = 0.0

    while unvisited:
        solder = task.Q
        current = 0
        route: List[int] = []
        feasible = {j for j in unvisited if task.points[j - 1].q <= solder}

        while feasible:
            best = min(feasible, key=lambda j: task.dist[current][j])
            total += task.dist[current][best]
            solder -= task.points[best - 1].q
            route.append(best)
            unvisited.discard(best)
            current = best
            feasible = {j for j in unvisited if task.points[j - 1].q <= solder}

        # повернення на базу
        total += task.dist[current][0]
        routes.append(route)

        # час дозаправки (якщо ще є невідвідані точки)
        if unvisited:
            total += task.tau

    return Solution(
        routes=routes,
        total_time=total,
        algo_time=time.perf_counter() - t0,
        algo_name="Жадібний",
    )


# ══════════════════════════════════════════════════════════════════
# Алгоритм ДП  O(n²·2ⁿ + 3ⁿ)
# ══════════════════════════════════════════════════════════════════

def _best_subroute(
    indices: List[int], task: ProblemInstance
) -> Tuple[float, List[int]]:
    """
    Знаходить оптимальний підмаршрут (TSP) для заданого набору точок
    методом ДП за масками (алгоритм Хелда–Карпа).

    Параметри:
        indices — глобальні індекси точок (1-based)
        task    — умова задачі (для матриці часів)

    Повертає: (мінімальний час підмаршруту, упорядкований список точок)
    """
    m = len(indices)
    if m == 0:
        return 0.0, []

    INF = float("inf")
    # dp[mask][last] = мінімальний час досягти точки indices[last],
    #                  відвідавши точки з бітової маски mask
    dp = [[INF] * m for _ in range(1 << m)]
    par = [[-1] * m for _ in range(1 << m)]

    # Ініціалізація: вихід з бази (індекс 0) до кожної точки
    for i in range(m):
        dp[1 << i][i] = task.dist[0][indices[i]]

    # Заповнення таблиці ДП
    for mask in range(1, 1 << m):
        for last in range(m):
            if not (mask & (1 << last)) or dp[mask][last] == INF:
                continue
            for nxt in range(m):
                if mask & (1 << nxt):
                    continue
                new_mask = mask | (1 << nxt)
                val = dp[mask][last] + task.dist[indices[last]][indices[nxt]]
                if val < dp[new_mask][nxt]:
                    dp[new_mask][nxt] = val
                    par[new_mask][nxt] = last

    # Вибір найкращого завершення: повернення на базу
    full_mask = (1 << m) - 1
    best_t, best_last = INF, -1
    for last in range(m):
        val = dp[full_mask][last] + task.dist[indices[last]][0]
        if val < best_t:
            best_t, best_last = val, last

    # Відновлення порядку обходу
    order: List[int] = []
    mask, cur = full_mask, best_last
    while cur != -1:
        order.append(indices[cur])
        prev = par[mask][cur]
        mask ^= (1 << cur)
        cur = prev

    return best_t, list(reversed(order))


def solve_dp(task: ProblemInstance) -> Solution:
    """
    Точний алгоритм динамічного програмування.

    Етап 1. Для кожної допустимої підмножини точок (сумарна витрата ≤ Q)
            знаходиться оптимальний підмаршрут через _best_subroute.

    Етап 2. Зовнішнє ДП покриття: F[B] = мінімальний сумарний час,
            щоб відвідати всі точки з множини B за декілька підмаршрутів.

    Складність: O(n²·2ⁿ) на етапі 1 та O(3ⁿ) на етапі 2.
    Практично застосовний при n ≤ 14–16.
    """
    t0 = time.perf_counter()
    n = len(task.points)

    # ── Етап 1: допустимі підмаршрути ──────────────────────────
    feasible: dict = {}   # frozenset(indices) -> (time, ordered_list)
    for size in range(1, n + 1):
        for combo in itertools.combinations(range(1, n + 1), size):
            total_q = sum(task.points[j - 1].q for j in combo)
            if total_q <= task.Q:
                t_sub, order = _best_subroute(list(combo), task)
                feasible[frozenset(combo)] = (t_sub, order)

    # ── Етап 2: оптимальне покриття ────────────────────────────
    all_pts = frozenset(range(1, n + 1))
    INF = float("inf")
    F: dict = {frozenset(): 0.0}
    prev: dict = {frozenset(): None}

    # Усі непорожні підмножини у порядку зростання розміру
    all_states = [
        frozenset(c)
        for r in range(1, n + 1)
        for c in itertools.combinations(range(1, n + 1), r)
    ]
    all_states.insert(0, frozenset())

    for B in all_states:
        if B not in F:
            F[B] = INF
            prev[B] = None
        if F[B] == INF:
            continue
        for A, (g_A, _) in feasible.items():
            if A & B:          # підмножина A перетинається з уже відвіданими
                continue
            new_B = B | A
            # час дозаправки не нараховується перед першим підмаршрутом
            delta = g_A if not B else g_A + task.tau
            new_val = F[B] + delta
            if new_B not in F or new_val < F[new_B]:
                F[new_B] = new_val
                prev[new_B] = (B, A)

    # ── Відновлення маршруту ────────────────────────────────────
    routes: List[List[int]] = []
    state = all_pts
    while prev.get(state) is not None:
        prev_B, A = prev[state]
        routes.append(feasible[A][1])
        state = prev_B
    routes.reverse()

    return Solution(
        routes=routes,
        total_time=F.get(all_pts, INF),
        algo_time=time.perf_counter() - t0,
        algo_name="ДП",
    )
