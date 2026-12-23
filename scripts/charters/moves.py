"""Lanes planned over each phrase (the "Planned" bass builder; FINDINGS §52. Tried on guitar too: no gain, because
our guitar pitches say too little about the official moves).

The standard builders (melody.onsets_from_pitched) choose each lane from the one before: up = right, down = left,
1-3 lanes by the size of the step, a repeated note stays once and then changes thumb. At the edge of the highway a
step up from the right lane (or down from the left one) has no room, and the gem goes the other way: 11-13 % of
the moves of our pitch. plan() keeps the same rules but picks the lanes of a whole song at once (the cheapest path,
Viterbi), so a run up starts low enough to stay up:
  pitch up/down:  the other way costs 10, no move 4, each lane more or less than the step's size 1
  repeated note:  the first repeat stays (a move costs 2); later ones change thumb (staying costs 1, the same
                  thumb 2); after or on a chord they stay
  phrase start:   0.3 a lane away from the standard's start (the first note's place in the phrase's range)
  anywhere:       0.01 for a lane not the standard's, so a phrase with nothing to fix keeps the standard's lanes.
"""
TPB = 480
PHRASE_GAP = 2 * TPB
WRONG, STILL, SIZE = 10.0, 4.0, 1.0
REP_MOVE, REP_STAY, REP_SAME_THUMB = 2.0, 1.0, 2.0
START, KEEP = 0.3, 0.01


def _sgn(x):
    return (x > 0) - (x < 0)


def plan(ticks, pitches, chord, standard, steps):
    """Lanes (0-3) for gems at ticks with root pitches; chord[k]: gem k is a chord; standard: the standard builder's
    lanes (lowest lane of each gem); steps: (semitones for 1 lane, for 2 lanes)."""
    n = len(ticks)
    if not n:
        return []
    s1, s2 = steps
    hand = lambda l: 0 if l < 2 else 1
    costs = []  # costs[k](prev, lane) for k >= 1; None at a phrase start
    start_of = [None] * n
    reps = 0
    for k in range(n):
        if k == 0 or ticks[k] - ticks[k - 1] > PHRASE_GAP:
            end = k
            while end + 1 < n and ticks[end + 1] - ticks[end] <= PHRASE_GAP:
                end += 1
            lo, hi = min(pitches[k:end + 1]), max(pitches[k:end + 1])
            start_of[k] = 1 if hi == lo else round((pitches[k] - lo) / (hi - lo) * 3)
            reps = 0
            costs.append(None)
            continue
        step = pitches[k] - pitches[k - 1]
        if step:
            reps = 0
            d, a = _sgn(step), abs(step)
            size = 1 if a <= s1 else 2 if a <= s2 else 3
            def c(p, l, d=d, size=size):
                m = l - p
                if m == 0:
                    return STILL
                return WRONG if _sgn(m) != d else SIZE * abs(abs(m) - size)
        else:
            reps += 1
            if reps == 1 or chord[k] or chord[k - 1]:
                c = lambda p, l: 0.0 if l == p else REP_MOVE
            else:
                c = lambda p, l: REP_STAY if l == p else 0.0 if hand(l) != hand(p) else REP_SAME_THUMB
        costs.append(c)
    keep = lambda k, l: 0.0 if l == standard[k] else KEEP
    score = [START * abs(l - start_of[0]) + keep(0, l) for l in range(4)]
    back = []
    for k in range(1, n):
        new, bp = [], []
        for l in range(4):
            if costs[k] is None:  # a phrase start: any lane after the last phrase
                p = min(range(4), key=lambda q: score[q])
                v = score[p] + START * abs(l - start_of[k])
            else:
                p = min(range(4), key=lambda q: score[q] + costs[k](q, l))
                v = score[p] + costs[k](p, l)
            new.append(v + keep(k, l))
            bp.append(p)
        score = new
        back.append(bp)
    l = min(range(4), key=lambda q: score[q])
    path = [l]
    for bp in reversed(back):
        l = bp[l]
        path.append(l)
    return path[::-1]


def relane(events, notes, steps):
    """A standard builder's Expert gems [(tick, length, {lanes})] with the lanes planned again: single gems on the
    planned lane, two-gem chords shaped from it as the standard does (melody.chord_lanes), 3-gem chords as before."""
    from charters.melody import chord_lanes
    lo, hi = {}, {}
    for t, _, p, *_ in notes:
        lo[t], hi[t] = min(lo.get(t, p), p), max(hi.get(t, p), p)
    ev = [e for e in events if e[0] in lo]
    path = dict(zip([t for t, _, _ in ev], plan([t for t, _, _ in ev], [lo[t] for t, _, _ in ev],
                                                [len(ls) > 1 for _, _, ls in ev], [min(ls) for _, _, ls in ev], steps)))
    out = []
    for t, d, ls in events:
        if t in path:
            root = path[t]
            if len(ls) == 1:
                ls = {root}
            elif len(ls) >= 3:
                ls = {1, 2, 3} if root >= 1 else {0, 2, 3}
            else:
                iv = (hi[t] - lo[t]) % 12
                ls = chord_lanes(root, 1 if iv in (3, 4) else 2, octave=iv == 0)
        out.append((t, d, ls))
    return out
