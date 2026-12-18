"""Melody to lanes, shared by the standard guitar, bass and vocal chart builders (moved from autochart.py).

onsets_from_pitched: one gem per onset, lanes following the melody (FINDINGS §29-30, §45-46); limit_runs: no long
runs on one lane (vocals from the stem)."""
import guitarstyle

TPB = 480


def chord_lanes(root, width, octave=False):
    """Two-gem chord with its low gem on the melody lane, shapes as in the official guitar charts (FINDINGS §30):
    1-3 / 2-4 (skip one lane) for fifths, adjacent pairs near the top when the root is high, 1-4 for octaves on the
    lowest lane, adjacent 2-3 for thirds/fourths; never the two left lanes together (official: almost never)."""
    if octave and root == 0:
        return {0, 3}
    if width == 2:
        return {root, root + 2} if root <= 1 else {2, 3}
    lo = max(1, min(root, 2))
    return {lo, lo + 1}


BOUNCE = {0: 2, 1: 2, 2: 1, 3: 1}  # repeated notes alternate between their lane and this one (always the other thumb)


# Chords follow the music (FINDINGS §30 addendum): official Expert guitar has 4-49 % chords (median 19 %), more in
# chordy songs. The share kept grows with the share of the source's onsets that are chords: 0.8 x that, 25-45 %.
CHORD_MIN, CHORD_MAX, CHORD_PER_POLY = 0.25, 0.45, 0.8
# 3-gem chords (Expert only): official 0.4 % of Expert guitar gems, in 40 of 112 songs (p50 4 per song), half of
# them held; always both right lanes plus one left lane (lanes 1+2+3: 216, 0+2+3: 121 of 342).
TRIAD_EVERY = 200


def onsets_from_pitched(notes, timing=None, chords=False, max_chords=None, target=None, genre=None, bpm=None, steps=None):
    """One gem per onset; lanes follow the melody like the official charts (FINDINGS §29):
    a phrase (notes less than phrase_gap apart) starts on the lane of its first note's place in the phrase's range;
    then up = right, down = left (1 lane up to a tone, 2 up to a fifth, 3 beyond); a repeated note stays once and
    then bounces between its lane and the next one, so no lane is held for long (official: 16-25 % repeats).
    chords=True (guitar): onsets with 2+ pitches in the source (power chords, octaves) become two-gem chords where
    they matter (beats, held notes, chord changes, up to max_chords of the gems); the rest play their root.
    Official guitar: chords 4-47 % of the gems (median 19 %), bass almost never.
    genre, bpm (guitar): the chord share comes from the genre's official charts (guitarstyle.py) unless target is set.
    steps: (semitones for 1 lane, for 2 lanes); default guitar (STEP_1, STEP_2), bass and vocals (2, 7); the bass style
    (bassstyle.py) sets its own."""
    phrase_gap = 2 * TPB
    tg = guitarstyle.target(genre, bpm) if chords and bpm else None  # guitar style (FINDINGS §45)
    if tg and target is None and GUITAR_STYLE["chords"] == "target":
        target = tg["chords"]  # song.json "autochart": { "chords": x } still wins
    by_tick, pitches = {}, {}
    for s_, d, p, *_ in notes:
        lo, hi, dd = by_tick.get(s_, (p, p, d))
        by_tick[s_] = (min(lo, p), max(hi, p), max(dd, d))
        pitches.setdefault(s_, set()).add(p)
    ticks = sorted(by_tick)
    # which polyphonic onsets keep their chord: score, then the best ones up to max_chords of all onsets
    keep, triads = set(), set()
    if chords and timing is not None:
        poly = sum(1 for t in ticks if by_tick[t][1] > by_tick[t][0]) / max(1, len(ticks))
        if target is not None:  # song.json "autochart": { "chords": 0.35 }: this share of the gems, whatever was detected
            max_chords = max(0.0, min(0.6, target))
        elif max_chords is None:
            max_chords = min(CHORD_MAX, max(CHORD_MIN, CHORD_PER_POLY * poly))
        cand = []
        prev_root, prev_t = None, None
        for t in ticks:
            lo, hi, d = by_tick[t]
            if hi > lo:
                sc = timing.strength(t) + (3 if d >= 360 else 0) + (2 if lo != prev_root else 0)
                cand.append((-sc, t))
            prev_root = lo
        cand.sort()
        keep = {t for sc, t in cand[:int(len(ticks) * max_chords)] if -sc >= 3}
        if target is not None and len(keep) < int(len(ticks) * max_chords):
            # too few chords detected (stem transcriptions only hear clear power chords): the strongest single notes
            # (downbeats and beats 3, held notes) become chords too
            single = sorted((-(timing.strength(t) + (3 if by_tick[t][2] >= TPB else 0)), t) for t in ticks
                            if t not in keep and (timing.strength(t) >= 4 or by_tick[t][2] >= TPB))
            keep |= {t for _, t in single[:int(len(ticks) * max_chords) - len(keep)]}
        # 3-gem chords: the biggest accents among the kept chords: on a downbeat, held or after a pause (chords of
        # 3+ pitches first; stem transcriptions only give 2-note power chords)
        big = []
        for k, t in enumerate(ticks):
            lo, hi, d = by_tick[t]
            if t not in keep or timing.strength(t) < 5:
                continue
            gap = t - ticks[k - 1] if k else 10 * TPB
            if d >= TPB or gap >= TPB:
                big.append((-(len(pitches[t]) >= 3), -(min(d, 4 * TPB) + min(gap, 4 * TPB)), t))
        big.sort()
        triads = {t for _, _, t in big[:len(ticks) // TRIAD_EVERY]}
        print(f"  chords: {poly:.0%} of the source onsets are chords -> {'target' if target is not None else 'up to'} {max_chords:.0%}; "
              f"{len(keep)} chords, {len(triads)} of 3 gems")
    out, lane, prev, prev_t, home, reps = [], 0, None, None, 0, 0
    for k, t in enumerate(ticks):
        p, top, d = by_tick[t]
        if prev is None or t - prev_t > phrase_gap:
            end = k
            while end + 1 < len(ticks) and ticks[end + 1] - ticks[end] <= phrase_gap:
                end += 1
            ps = [by_tick[x][0] for x in ticks[k:end + 1]]
            lo, hi = min(ps), max(ps)
            lane = 1 if hi == lo else round((p - lo) / (hi - lo) * 3)
            home, reps = lane, 0
        elif p == prev:
            reps += 1
            if reps == 1:
                home = lane
            elif not (out and len(out[-1][2]) > 1) and t not in keep:
                # bounce to a lane on the other thumb (0/1 -> 2, 2/3 -> 1), not the neighbour on the same thumb
                lane = BOUNCE[home] if lane == home else home
        else:
            reps = 0
            s1, s2 = steps or ((STEP_1, STEP_2) if chords else (2, 7))  # guitar's steps; bass/vocals: theirs
            step = 1 if abs(p - prev) <= s1 else 2 if abs(p - prev) <= s2 else 3
            new = max(0, min(3, lane + step * (1 if p > prev else -1)))
            if new == lane:
                new = lane - 1 if lane == 3 else lane + 1
            lane = new
        if t in triads:
            lanes = {1, 2, 3} if lane >= 1 else {0, 2, 3}
            lane = min(lanes)
        elif t in keep:
            width = 1 if (top - p) % 12 in (3, 4) else 2
            lanes = chord_lanes(lane, width, octave=(top - p) % 12 == 0)
            lane = min(lanes)
        else:
            lanes = {lane}
        out.append((t, d, lanes))
        prev, prev_t = p, t
    return out


GUITAR_STYLE = {"chords": "target", "held": True}  # what the guitar style sets (FINDINGS §45)
# semitones: a melody step up to STEP_1 moves 1 lane, up to STEP_2 2 lanes, more 3 (official guitar: 46 % of the lane
# changes between single gems are 2+ lanes; 2/7 gave 35 %, 1/5 41 %)
STEP_1, STEP_2 = 1, 5


def limit_runs(events, longest=2):
    """Official charts rarely put more than 2 gems in a row on one lane: longer runs bounce to the next lane."""
    out, run = [], 0
    for k, (t, d, lanes) in enumerate(events):
        if k and lanes == events[k - 1][2] and len(lanes) == 1:
            run += 1
        else:
            run = 0
        if run >= longest and run % 2 == longest % 2:
            (l,) = lanes
            lanes = {l + 1 if l < 2 else l - 1}
        out.append((t, d, lanes))
    return out
