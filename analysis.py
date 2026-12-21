"""Statistical analysis and pick generation for PCSO 6-number lotto games.

Important: PCSO draws are designed to be random and independent. Nothing in
this module can predict a draw. The picks it makes are "statistically
informed": they follow the number patterns that are most common for a random
draw (odd/even mix, low/high mix, sum range) and lean on historical
frequency, recency and gaps. That is the honest limit of any lotto formula.
"""
from __future__ import annotations

import hashlib
import math
import random
from collections import Counter
from itertools import combinations

PICK = 6


# --------------------------------------------------------------------------
# Small math helpers (no numpy / scipy needed)
# --------------------------------------------------------------------------
def comb(n, k):
    return math.comb(n, k) if 0 <= k <= n else 0


def hypergeom(N, K, n, k):
    """P(k successes) drawing n from N items containing K successes."""
    return comb(K, k) * comb(N - K, n - k) / comb(N, n)


def _gammainc_upper_reg(a, x):
    """Regularized upper incomplete gamma Q(a, x) (Numerical Recipes)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:  # series for P, return 1 - P
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-12:
                break
        return max(0.0, 1.0 - s * math.exp(-x + a * math.log(x) - gln))
    b = x + 1 - a  # continued fraction for Q
    c = 1e300
    d = 1 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-12:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi_square_p(stat, df):
    return _gammainc_upper_reg(df / 2.0, stat / 2.0)


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------
def analyze(draws, max_n, recent_window=30):
    """draws: list of dicts sorted by date ascending, each with 'numbers'."""
    D = len(draws)
    nums = range(1, max_n + 1)
    sets = [d["numbers"] for d in draws]

    freq = Counter(n for s in sets for n in s)
    recent = sets[-recent_window:]
    rfreq = Counter(n for s in recent for n in s)
    expected = D * PICK / max_n
    r_expected = len(recent) * PICK / max_n
    sd = math.sqrt(D * (PICK / max_n) * (1 - PICK / max_n)) or 1

    # gaps
    last_seen = {}
    gaps = {n: [] for n in nums}
    for i, s in enumerate(sets):
        for n in s:
            if n in last_seen:
                gaps[n].append(i - last_seen[n])
            last_seen[n] = i
    mean_gap = max_n / PICK  # theoretical average gap

    per_number = []
    for n in nums:
        cur_gap = (D - 1 - last_seen[n]) if n in last_seen else D
        g = gaps[n]
        avg_gap = sum(g) / len(g) if g else float(D)
        per_number.append({
            "n": n,
            "count": freq[n],
            "z": round((freq[n] - expected) / sd, 2),
            "recent": rfreq[n],
            "recent_ratio": round(rfreq[n] / r_expected, 2) if r_expected else 0,
            "current_gap": cur_gap,
            "avg_gap": round(avg_gap, 1),
            "max_gap": max(g + [cur_gap]) if g else cur_gap,
            "overdue": round(cur_gap / avg_gap, 2) if avg_gap else 0,
            "last_date": draws[last_seen[n]]["date"] if n in last_seen else None,
        })

    chi = sum((freq[n] - expected) ** 2 / expected for n in nums) if expected else 0
    p = chi_square_p(chi, max_n - 1) if D else 1.0

    # pairs
    pairs = Counter(p for s in sets for p in combinations(sorted(s), 2))
    pair_expected = D * comb(max_n - 2, PICK - 2) / comb(max_n, PICK)
    top_pairs = [{"pair": list(k), "count": v} for k, v in pairs.most_common(15)]

    # triplets
    trips = Counter(t for s in sets for t in combinations(sorted(s), 3))
    top_trips = [{"trio": list(k), "count": v} for k, v in trips.most_common(10) if v > 1]

    half = max_n // 2
    odd_total = (max_n + 1) // 2
    odd_obs = Counter(sum(n % 2 for n in s) for s in sets)
    low_obs = Counter(sum(n <= half for n in s) for s in sets)
    odd_even = [{
        "label": f"{k} odd / {PICK-k} even", "k": k,
        "observed": odd_obs[k], "observed_pct": round(100 * odd_obs[k] / D, 1) if D else 0,
        "theory_pct": round(100 * hypergeom(max_n, odd_total, PICK, k), 1),
    } for k in range(PICK + 1)]
    low_high = [{
        "label": f"{k} low / {PICK-k} high", "k": k,
        "observed": low_obs[k], "observed_pct": round(100 * low_obs[k] / D, 1) if D else 0,
        "theory_pct": round(100 * hypergeom(max_n, half, PICK, k), 1),
    } for k in range(PICK + 1)]

    # sums
    sums = [sum(s) for s in sets]
    sum_mean_t = PICK * (max_n + 1) / 2
    sum_sd_t = math.sqrt(PICK * (max_n ** 2 - 1) / 12 * (max_n - PICK) / (max_n - 1))
    lo, hi = PICK * (PICK + 1) // 2, sum(range(max_n - PICK + 1, max_n + 1))
    width = 15
    start = (lo // width) * width
    bins = []
    b = start
    while b <= hi:
        c = sum(b <= x < b + width for x in sums)
        if c or (sum_mean_t - 3 * sum_sd_t <= b <= sum_mean_t + 3 * sum_sd_t):
            bins.append({"from": b, "to": b + width - 1, "count": c})
        b += width
    sum_stats = {
        "mean": round(sum(sums) / D, 1) if D else 0,
        "min": min(sums) if sums else 0, "max": max(sums) if sums else 0,
        "theory_mean": round(sum_mean_t, 1), "theory_sd": round(sum_sd_t, 1),
        "sweet_from": round(sum_mean_t - sum_sd_t), "sweet_to": round(sum_mean_t + sum_sd_t),
        "in_sweet_pct": round(100 * sum(abs(x - sum_mean_t) <= sum_sd_t for x in sums) / D, 1) if D else 0,
        "bins": bins,
    }

    consec = Counter(_consecutive_pairs(s) for s in sets)
    consecutive = [{"k": k, "count": consec[k], "pct": round(100 * consec[k] / D, 1)}
                   for k in sorted(consec)]
    repeats = Counter(len(set(sets[i]) & set(sets[i - 1])) for i in range(1, D))
    repeat_prev = [{"k": k, "count": repeats[k], "pct": round(100 * repeats[k] / max(D - 1, 1), 1),
                    "theory_pct": round(100 * hypergeom(max_n, PICK, PICK, k), 1)} for k in range(0, 4)]

    decades = []
    for start_d in range(1, max_n + 1, 10):
        end_d = min(start_d + 9, max_n)
        cnt = sum(freq[n] for n in range(start_d, end_d + 1))
        decades.append({"label": f"{start_d:02d}-{end_d:02d}", "count": cnt,
                        "expected": round(expected * (end_d - start_d + 1), 1)})

    by_count = sorted(per_number, key=lambda x: (-x["count"], x["n"]))
    by_recent = sorted(per_number, key=lambda x: (-x["recent"], -x["count"]))
    by_overdue = sorted(per_number, key=lambda x: (-x["overdue"], -x["current_gap"]))

    return {
        "draws": D,
        "max_n": max_n,
        "first_date": draws[0]["date"] if D else None,
        "last_date": draws[-1]["date"] if D else None,
        "last_numbers": draws[-1]["numbers"] if D else [],
        "odds_jackpot": comb(max_n, PICK),
        "recent_window": len(recent),
        "expected_count": round(expected, 1),
        "per_number": per_number,
        "hot": [x["n"] for x in by_recent[:8]],
        "cold": [x["n"] for x in sorted(per_number, key=lambda x: (x["recent"], x["count"]))[:8]],
        "most_drawn": [x["n"] for x in by_count[:8]],
        "least_drawn": [x["n"] for x in by_count[-8:]][::-1],
        "overdue": [x["n"] for x in by_overdue[:8]],
        "chi_square": {"stat": round(chi, 2), "df": max_n - 1, "p": round(p, 4)},
        "top_pairs": top_pairs,
        "pair_expected": round(pair_expected, 2),
        "top_trios": top_trips,
        "odd_even": odd_even,
        "low_high": low_high,
        "sums": sum_stats,
        "consecutive": consecutive,
        "repeat_prev": repeat_prev,
        "decades": decades,
    }


def _consecutive_pairs(s):
    s = sorted(s)
    return sum(1 for a, b in zip(s, s[1:]) if b - a == 1)


# --------------------------------------------------------------------------
# Pick generation
# --------------------------------------------------------------------------
STRATEGIES = {
    "pattern": {"label": "Pattern", "a": 0.0, "b": 0.0, "c": 0.0, "pair": 0.4,
                "desc": "Uses the Pattern finder: numbers drawn most overall plus a bonus for the last 30 draws, "
                        "combos built from pairs that often come out together, shaped like most real draws."},
    "balanced": {"label": "Balanced", "a": 0.35, "b": 0.35, "c": 0.35,
                 "desc": "Blends all-time frequency, recent form and overdue gaps, then keeps only the most common draw patterns."},
    "hot": {"label": "Hot numbers", "a": 0.4, "b": 0.9, "c": 0.0,
            "desc": "Leans on numbers drawn most in the last 30 draws."},
    "overdue": {"label": "Overdue", "a": 0.1, "b": 0.0, "c": 0.9,
                "desc": "Leans on numbers that have gone the longest compared to their usual gap."},
    "random": {"label": "Pure random (control)", "a": 0.0, "b": 0.0, "c": 0.0,
               "desc": "Random picks that only pass the pattern filters. Mathematically just as likely to win as any other pick."},
}


def pattern_scores(stats):
    """Pattern score per number: all-time frequency vs expected, plus half
    weight for the last-30-draws frequency vs expected. 2.0 = about average."""
    exp = stats["expected_count"] or 1
    return {x["n"]: x["count"] / exp + 0.5 * x["recent_ratio"] for x in stats["per_number"]}


def _weights(stats, strat):
    p = STRATEGIES[strat]
    if strat == "pattern":
        # square the score so high scorers dominate the sampling
        return {n: max(0.15, (v / 1.5) ** 2) for n, v in pattern_scores(stats).items()}
    w = {}
    for x in stats["per_number"]:
        v = 1 + p["a"] * max(-2, min(2, x["z"])) / 2 \
              + p["b"] * (min(x["recent_ratio"], 2.5) - 1) \
              + p["c"] * (min(x["overdue"], 3) - 1) / 2
        w[x["n"]] = max(0.15, v)
    return w


def _passes(combo, max_n, past, sweet):
    odd = sum(n % 2 for n in combo)
    low = sum(n <= max_n // 2 for n in combo)
    if odd not in (2, 3, 4) or low not in (2, 3, 4):
        return False
    if not (sweet[0] <= sum(combo) <= sweet[1]):
        return False
    if _consecutive_pairs(combo) > 1:
        return False
    dec = Counter((n - 1) // 10 for n in combo)
    if max(dec.values()) > 3:
        return False
    if tuple(combo) in past:
        return False
    return True


def generate(draws, max_n, strategy="balanced", count=5, seed=0, candidates=20000, stats=None):
    stats = stats or analyze(draws, max_n)
    weights = _weights(stats, strategy)
    past = {tuple(sorted(d["numbers"])) for d in draws}
    sw = (stats["sums"]["sweet_from"], stats["sums"]["sweet_to"])
    D = max(len(draws), 1)
    pairs = Counter(p for d in draws for p in combinations(sorted(d["numbers"]), 2))
    pair_exp = max(stats["pair_expected"], 0.01)

    key = f"{strategy}|{seed}|{len(draws)}|{draws[-1]['date'] if draws else ''}"
    rng = random.Random(int(hashlib.md5(key.encode()).hexdigest()[:12], 16))
    pool = list(range(1, max_n + 1))
    wlist = [weights[n] for n in pool]

    seen = set()
    scored = []
    tries = 0
    while len(seen) < candidates and tries < candidates * 6:
        tries += 1
        if strategy == "random":
            c = tuple(sorted(rng.sample(pool, PICK)))
        else:
            chosen = set()
            while len(chosen) < PICK:
                chosen.add(rng.choices(pool, weights=wlist)[0])
            c = tuple(sorted(chosen))
        if c in seen:
            continue
        seen.add(c)
        if not _passes(c, max_n, past, sw):
            continue
        if strategy == "random":
            score = rng.random()
        else:
            num_score = sum(weights[n] for n in c) / PICK
            pair_score = sum(pairs.get(p, 0) for p in combinations(c, 2)) / (15 * pair_exp)
            score = num_score + STRATEGIES[strategy].get("pair", 0.15) * min(pair_score, 2)
        scored.append((score, c))

    scored.sort(reverse=True)
    picks = []
    for score, c in scored:
        if all(len(set(c) & set(p[1])) <= 2 for p in picks):
            picks.append((score, c))
        if len(picks) >= count:
            break

    info = {x["n"]: x for x in stats["per_number"]}
    hot, overdue = set(stats["hot"]), set(stats["overdue"])
    out = []
    for score, c in picks:
        out.append({
            "numbers": list(c),
            "score": round(score, 3),
            "sum": sum(c),
            "odd": sum(n % 2 for n in c),
            "low": sum(n <= max_n // 2 for n in c),
            "tags": {str(n): [t for t, ok in (("hot", n in hot), ("overdue", n in overdue)) if ok]
                     for n in c},
            "pair_hits": sum(1 for p in combinations(c, 2) if pairs.get(p, 0) >= 2),
            "detail": {str(n): {"count": info[n]["count"], "gap": info[n]["current_gap"]} for n in c},
        })
    return out


def backtest(draws, max_n, strategy="balanced", tests=40, tickets=5):
    """Walk-forward test: for each of the last `tests` draws, make picks using
    only the draws before it, then count how many numbers matched."""
    tests = min(tests, max(0, len(draws) - 50))
    hist = Counter()
    total_matches = 0
    n_tickets = 0
    for i in range(len(draws) - tests, len(draws)):
        prior = draws[:i]
        actual = set(draws[i]["numbers"])
        picks = generate(prior, max_n, strategy, tickets, seed=0, candidates=2500)
        for p in picks:
            m = len(actual & set(p["numbers"]))
            hist[m] += 1
            total_matches += m
            n_tickets += 1
    expected_per_ticket = PICK * PICK / max_n
    return {
        "strategy": strategy,
        "draws_tested": tests,
        "tickets": n_tickets,
        "avg_matches": round(total_matches / n_tickets, 3) if n_tickets else 0,
        "random_expected": round(expected_per_ticket, 3),
        "hist": [{"k": k, "count": hist[k],
                  "pct": round(100 * hist[k] / n_tickets, 1) if n_tickets else 0,
                  "theory_pct": round(100 * hypergeom(max_n, PICK, PICK, k), 2)} for k in range(PICK + 1)],
    }


# --------------------------------------------------------------------------
# Pattern finder: top 10 numbers + test of each method against chance
# --------------------------------------------------------------------------
def _top10_by(method, sets, max_n):
    nums = range(1, max_n + 1)
    f = Counter(n for s in sets for n in s)
    if method == "pattern" or method == "recent":
        r = Counter(n for s in sets[-30:] for n in s)
    if method == "pattern":
        D = len(sets)
        exp, rexp = D * PICK / max_n, min(30, D) * PICK / max_n
        key = lambda n: -(f[n] / exp + 0.5 * r[n] / rexp)
    elif method == "alltime":
        key = lambda n: -f[n]
    elif method == "recent":
        key = lambda n: (-r[n], -f[n])
    elif method == "cold":
        key = lambda n: f[n]
    else:  # overdue
        last = {}
        for i, s in enumerate(sets):
            for n in s:
                last[n] = i
        key = lambda n: last.get(n, -1)
    return sorted(nums, key=lambda n: (key(n), n))[:10]


PATTERN_METHODS = {
    "pattern": "Pattern score (used for the top 10)",
    "alltime": "Most drawn overall",
    "recent": "Hot in the last 30 draws",
    "overdue": "Most overdue",
    "cold": "Least drawn overall",
}


def pattern_report(draws, max_n, stats=None, warmup=100):
    """Top 10 numbers by pattern score, and a walk-forward test: for each draw
    after `warmup`, take each method's top 10 using only earlier draws and
    count how many of the 6 drawn numbers were in it."""
    stats = stats or analyze(draws, max_n)
    sets = [d["numbers"] for d in draws]
    sc = pattern_scores(stats)
    info = {x["n"]: x for x in stats["per_number"]}
    top = sorted(sc, key=lambda n: (-sc[n], n))[:10]
    warmup = min(warmup, max(30, len(sets) // 3))
    chance = PICK * 10 / max_n
    methods = []
    rng = random.Random(7)
    tests = range(warmup, len(sets))
    for m, label in list(PATTERN_METHODS.items()) + [("random", "Random 10 numbers (control)")]:
        hits = 0
        for t in tests:
            picks = rng.sample(range(1, max_n + 1), 10) if m == "random" else _top10_by(m, sets[:t], max_n)
            hits += len(set(picks) & set(sets[t]))
        avg = hits / len(tests) if len(tests) else 0
        methods.append({"key": m, "label": label, "avg_hits": round(avg, 3),
                        "vs_chance_pct": round(100 * (avg / chance - 1), 1) if chance else 0})
    # standard error of hits per draw for a random 10-number list
    p10 = 10 / max_n
    var = PICK * p10 * (1 - p10) * (max_n - PICK) / (max_n - 1)
    se = math.sqrt(var / len(tests)) if len(tests) else 0
    for x in methods:
        x["beats_chance"] = x["avg_hits"] - chance > 2 * se
    return {
        "top10": [{"n": n, "score": round(sc[n], 2), "count": info[n]["count"], "recent": info[n]["recent"],
                   "gap": info[n]["current_gap"]} for n in top],
        "expected_count": stats["expected_count"],
        "draws_tested": len(tests),
        "chance": round(chance, 3),
        "noise": round(2 * se, 3),
        "methods": methods,
        "any_beats": any(x["beats_chance"] for x in methods if x["key"] != "random"),
    }
