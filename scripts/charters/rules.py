"""The authoring rules (work/Rules/General Rules.md, adapted from the RBN guides of rockbandcustomsblog.wordpress.com
to Unplugged's 4 lanes), for the "Rules" chart builders. Sustains are in autochart.py (held(ctx) = "rules").

  Motion        the chart goes up where the melody goes up, even at the cost of consistency: a bar that Repeats
                copied is moved up or down a lane when that makes the moves into and out of it follow the pitch.
  Noisy guitars a cloud of sound with little rhythm (feedback, delay) is a stream of 16ths: a bar where nearly every
                16th has a note and the pitch zigzags with no pattern becomes a steady 16th stream on two lanes, one
                per thumb, chosen by how high the stretch sounds.
"""
from reduce import TPB
from charters.repeats import bars

STEP = TPB // 4


def _sgn(x):
    return (x > 0) - (x < 0)


def _pitch(notes):
    lo = {}
    for t, _, p, *_ in notes:
        lo[t] = min(lo.get(t, p), p)
    return lo


def follow_motion(events, notes, timing):
    """Moves each bar's gems by -2..+2 lanes (chord shapes kept, all lanes stay 0-3) where that makes fewer of the
    moves into and out of the bar go against the pitch; ties keep the bar as it is. Returns (events, bars moved)."""
    if not events:
        return events, 0
    lo = _pitch(notes)
    bl = bars(timing, events[-1][0] + 1)
    ev = sorted(events, key=lambda e: e[0])
    idx, k = [], 0
    for b0, b1 in bl:
        s = k
        while k < len(ev) and ev[k][0] < b1:
            k += 1
        idx.append((s, k))
    moved = 0

    def bad(a, b, la, lb):
        if a[0] not in lo or b[0] not in lo:
            return 0
        dp = _sgn(lo[b[0]] - lo[a[0]])
        dl = _sgn(lb - la)
        return 1 if dp and dl and dp != dl else 0

    for bi, (s, e) in enumerate(idx):
        if e - s == 0:
            continue
        prev = ev[s - 1] if s > 0 else None
        nxt = ev[e] if e < len(ev) else None
        first, last = ev[s], ev[e - 1]
        best, best_cost = 0, None
        for sh in (0, -1, 1, -2, 2):
            if any(not 0 <= l + sh <= 3 for _, _, ls in ev[s:e] for l in ls):
                continue
            cost = 0
            if prev:
                cost += bad(prev, first, min(prev[2]), min(first[2]) + sh)
            if nxt:
                cost += bad(last, nxt, min(last[2]) + sh, min(nxt[2]))
            if best_cost is None or cost < best_cost:
                best, best_cost = sh, cost
        if best:
            for j in range(s, e):
                t, d, ls = ev[j]
                ev[j] = (t, d, {l + best for l in ls})
            moved += 1
    return ev, moved


def _cloud(bar_notes, length):
    """A bar of noise: nearly every 16th has a note, and the pitch zigzags with no pattern."""
    slots = length // STEP
    pos = {round(t / STEP) for t, _ in bar_notes}
    if len(pos) < 0.75 * slots:
        return False
    first = {}
    for t, p in sorted(bar_notes):
        first.setdefault(round(t / STEP), p)
    seq = [first[k] for k in sorted(first)]
    steps = [b - a for a, b in zip(seq, seq[1:]) if b != a]
    if len(steps) < 6 or len(set(p % 12 for p in seq)) < 5:
        return False
    turns = sum(_sgn(a) != _sgn(b) for a, b in zip(steps, steps[1:])) / (len(steps) - 1)
    big = sorted(abs(s) for s in steps)[len(steps) // 2]
    return turns >= 0.6 and big >= 3


def noise_streams(events, notes, timing):
    """Bars of noise as 16th streams. Returns (events, bars changed, ticks of the stream gems)."""
    if not events:
        return events, 0, set()
    end = max(e[0] for e in events) + 1
    bl = bars(timing, end)
    starts = [b[0] for b in bl]
    import bisect
    per = [[] for _ in bl]
    for t, _, p, *_ in notes:
        i = bisect.bisect_right(starts, t) - 1
        if 0 <= i < len(bl) and t < bl[i][1]:
            per[i].append((t - bl[i][0], p))
    noisy = [_cloud(per[i], b1 - b0) for i, (b0, b1) in enumerate(bl)]
    if not any(noisy):
        return events, 0, set()
    # a steady 16th stream that keeps the chart's lanes: each 16th takes the lanes of the gem at or just before it
    # (the planned lanes follow the melody), so only the rhythm is evened out
    by_bar = {}
    for e in events:
        by_bar.setdefault(max(0, bisect.bisect_right(starts, e[0]) - 1), []).append(e)
    out, changed, stream = [], 0, set()
    for i, (b0, b1) in enumerate(bl):
        mine = sorted(by_bar.get(i, []), key=lambda e: e[0])
        if not noisy[i] or not mine:
            out += mine
            continue
        k = 0
        for t in range(b0, b1, STEP):
            while k + 1 < len(mine) and mine[k + 1][0] <= t + STEP // 2:
                k += 1
            out.append((t, STEP // 2, set(mine[k][2])))
            stream.add(t)
        changed += 1
    return sorted(out, key=lambda e: e[0]), changed, stream
