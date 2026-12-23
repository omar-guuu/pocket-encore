"""Repeated sections charted the same (shared by the "Repeats" chart builders; chart builders plan step 2).

The official charts give a part that comes back (a riff, a chorus groove) the same gems every time: 66-76 % of their
drum, guitar and bass bars have a twin elsewhere in the song. A chart made from the stems charts every pass on its
own, so the same riff gets other lanes or a slightly other rhythm each time (1-7 % of our guitar and bass bars, 31 %
of drum bars, had a twin; work/step2/repeat.py).

unify() groups the bars whose *notes* (what was heard) are nearly the same, and gives every bar of a group the gems of
its most typical pass (the one whose gems are closest to the others'). Bars are only grouped with bars of the same
length. Held gems are cut so they never reach the next gem.
  drums         the same sounds (kick, snare, hi-hat, crash, ride, toms) in the same 16ths: shared / all >= DRUMS
  guitar, bass  the same rhythm (16ths where a note starts: shared / all >= RHYTHM) and, where both have a note, the
                same lowest pitch class in >= LINE of those places. Order matters: a line going up and the same notes
                going down are different (a pitch mix alone grouped those and cost bass moves .524 -> .513;
                FINDINGS §53).
"""
from reduce import TPB

DRUM_CLASS = {35: "k", 36: "k", 37: "s", 38: "s", 40: "s", 39: "s", 42: "h", 44: "h", 46: "h",
              49: "c", 52: "c", 55: "c", 57: "c", 51: "r", 53: "r", 59: "r"}
STEP = TPB // 4      # notes are compared on 16ths
FINE = TPB // 12     # gems on 1/48 of a beat (16th triplets too)
DRUMS, RHYTHM, LINE = 0.6, 0.6, 0.8  # measured on the 22 official songs (FINDINGS §53)


def bars(timing, end):
    """[(start tick, end tick)] of every bar up to end."""
    out = []
    sigs = timing.sigs + [(10 ** 12, 4, 4)]
    for (t0, num, den), (t1, _, _) in zip(sigs, sigs[1:]):
        L = TPB * 4 // den * num
        t = t0
        while t < t1 and t <= end:
            out.append((t, t + L))
            t += L
        if t > end:
            break
    return out


def _sim(a, b):
    return len(a & b) / len(a | b) if a or b else 1.0


def unify(part, notes, events, timing, min_notes=3):
    """events [(tick, length, {lanes})] with each group of repeating bars given one chart. Returns (events, groups,
    bars changed)."""
    if not events:
        return events, 0, 0
    end = max(e[0] + e[1] for e in events)
    bl = bars(timing, end)
    starts = [b[0] for b in bl]

    def bar_index(t):
        lo, hi = 0, len(starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if starts[mid] <= t:
                lo = mid
            else:
                hi = mid - 1
        return lo

    heard = [set() for _ in bl]    # drums: (16th, sound)
    rhythm = [set() for _ in bl]   # 16ths where a note starts
    line = [dict() for _ in bl]    # 16th -> (lowest note, its pitch class)
    for t, _, n, _ in notes:
        i = bar_index(t)
        if 0 <= i < len(bl) and t < bl[i][1]:
            pos = round((t - bl[i][0]) / STEP)
            rhythm[i].add(pos)
            if part == "drums":
                heard[i].add((pos, DRUM_CLASS.get(n, "t")))
            elif pos not in line[i] or n < line[i][pos][0]:
                line[i][pos] = (n, n % 12)
                heard[i].add(pos)

    def alike(i, j):
        if part == "drums":
            return _sim(heard[i], heard[j]) >= DRUMS
        if _sim(rhythm[i], rhythm[j]) < RHYTHM:
            return False
        both = set(line[i]) & set(line[j])
        return bool(both) and sum(line[i][p][1] == line[j][p][1] for p in both) / len(both) >= LINE

    gems = [[] for _ in bl]
    for t, d, lanes in events:
        i = bar_index(t)
        gems[i].append((t - bl[i][0], d, frozenset(lanes)))
    shape = [frozenset((round(p / FINE), l) for p, _, l in g) for g in gems]

    # greedy groups: a bar joins the first group whose first bar it resembles (same length, notes nearly the same)
    groups = []
    for i, (b0, b1) in enumerate(bl):
        if len(heard[i]) < min_notes or not gems[i]:
            continue
        for g in groups:
            j = g[0]
            if bl[j][1] - bl[j][0] == b1 - b0 and alike(i, j):
                g.append(i)
                break
        else:
            groups.append([i])

    changed, used = 0, 0
    for g in groups:
        if len(g) < 2:
            continue
        used += 1
        # the most typical pass: its gems closest to the other passes' gems (ties: the earliest)
        best = max(g, key=lambda i: (sum(_sim(shape[i], shape[j]) for j in g if j != i), -i))
        for i in g:
            if i != best and shape[i] != shape[best]:
                gems[i] = list(gems[best])
                changed += 1

    out = sorted((bl[i][0] + p, d, set(l)) for i, g in enumerate(gems) for p, d, l in g)
    # a held gem never reaches the next gem (copied bars can bring a gem closer)
    for k in range(len(out) - 1):
        t, d, l = out[k]
        gap = out[k + 1][0] - t
        if d >= gap:
            out[k] = (t, max(1, gap - TPB // 8 if gap > TPB // 4 else gap // 2), l)
    return out, used, changed
