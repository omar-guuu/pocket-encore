"""Drums, standard chart builder (Pocket Encore 0.7): the drum logic of FINDINGS §41, §43-44.

transcribe: kick, snare, hi-hat and crash hits on the grid from the drum stem (drumhits.py).
chart: which hits become gems and on which lanes, the way the official charts do it: kick and snare always, cymbals
with them only on accents, fills and snare rolls, leaning toward the genre's style at the song's tempo (drumstyle.py)."""
import bisect
import collections

import drumhits
import drumstyle
from reduce import beat_ticks

LABEL = "Standard"
ABOUT = "Kick and snare always, cymbals on the accents, fills and snare rolls; follows the genre's official drum charts."
TPB = 480

# Drum lanes as most official charts lay them out (FINDINGS §43; mask bit = lane, left to right; lanes 0-1 left thumb,
# 2-3 right): hi-hat/ride 0, snare 1, kick 2, crash and the cymbal of a snare chord 3, toms 3 (high) / 0 (low).
L_HAT, L_SNARE, L_KICK, L_CYM = 0, 1, 2, 3
KICK, SNARE = {35, 36}, {37, 38, 39, 40}
CRASH, RIDE, HAT = {49, 52, 55, 57}, {51, 53, 59}, {42, 44, 46}
TOM_HI, TOM_LO = {47, 48, 50}, {41, 43, 45}
# anything else (tambourine 54, cowbell 56, shakers...) is left out, except in bars with no hi-hat/ride/crash: there
# its hits on the 8th-note grid stand in for the hi-hat (the time-keeping layer)


def drum_hits(notes, timing, from_stems=False):
    """GM drum notes -> {tick: set of K (kick), K! (strong kick), K? (maybe a kick), S, C (hi-hat/ride), X (crash),
    TH / TL (high / low tom)}. From stemchart.py the kick's velocity says how sure it is (>= 100 strong, >= 40 a
    kick, below: maybe); from any other MIDI every kick is a sure, strong kick. Other percussion (tambourine...)
    stands in for the hi-hat on the 8th-note grid of bars that have no hi-hat/ride/crash."""
    by = {}
    for s_, _, p, *v in notes:
        h, vel = by.setdefault(s_, set()), (v[0] if v else 100)
        if p in KICK:
            h.add("K?")
            if not from_stems or vel >= 40: h.add("K")
            if not from_stems or vel >= 100: h.add("K!")
        elif p in SNARE:
            h.add("S")
            if not from_stems or vel >= 100: h.add("S!")
        elif p in CRASH: h.add("X")
        elif p in RIDE or p in HAT: h.add("C")
        elif p in TOM_HI: h.add("TH")
        elif p in TOM_LO: h.add("TL")
        else: h.add("P")
    with_cym = {timing.bar_of(t) for t, h in by.items() if h & {"C", "X"}}
    for t, h in by.items():
        if "P" in h and timing.bar_of(t) not in with_cym and timing.strength(t) >= 2:
            h.add("C")
    return by


FILL_BEATS = 2  # the last beats of a bar, where a fill may play everything between the 8ths


def onsets_from_drums(notes, timing, from_stems=False, genre=None, bpm=None):
    """Drum hits -> Expert gems (at most 2 lanes), the way the official charts do it (FINDINGS §41, §43): the kick and
    the snare carry the rhythm and always get a gem; a cymbal hit with them is left out (the official charts add it to
    a kick or snare 5-30 % of the time in lean songs, 40-70 % in busy ones), except a crash on a beat and any cymbal
    on the bar's first beat; cymbals alone keep the time between them.
    which hits: a snare always; a kick on the beats always, elsewhere when strong (a weaker one off the beat keeps its
    time on the hi-hat lane: on AI-separated stems it is often the snare's low end; a maybe-kick on beats 1 and 3
    counts; on beat 1 a "snare" under a crash is the kick); between the 8ths only strong kicks and snares,
    except in a fill: the last FILL_BEATS beats of a bar when the drummer plays more there than in the rest of the
    bar (fills: short, at the end of a bar; a steady 16th shaker or hi-hat stays out), or a snare roll (4 or more
    snares a 16th apart, with none between the 8ths in the beat before and after: The Kill's triplet run).
    lanes (the layout of 15 of the 22 official songs measured): hi-hat/ride 0, snare 1, kick 2, crash 3; a chord takes
    one lane per thumb (kick + cymbal 0+2, snare + cymbal 1+3, kick + snare 1+2); a hi-hat alone faster than 8ths
    alternates 0 and 3 (two hands); toms 3 (high) / 0 (low); fast snare runs (16ths) alternate lanes 1 and 2, like
    two hands (official: 91 % change lane).
    genre, bpm: the chart then leans toward the style of the genre's official charts at that tempo (drumstyle.py,
    FINDINGS §44): how many of the hits between the 8ths come back, how often a cymbal joins a kick or snare."""
    by = drum_hits(notes, timing, from_stems)
    fills = fill_bars(by, timing)
    rolls = snare_rolls(by, timing)
    out, last_cym, last_lane = [], None, None
    add_off8, add_chord = [], []  # what the style (drumstyle.py) may add: hits left out between the 8ths, cymbals
    for t in sorted(by):
        h, st = set(by[t]), timing.strength(t)
        if st < 2 and t not in rolls and not (in_fill(timing, t) and timing.bar_of(t) in fills):
            raw = by[t]
            h = {x for x in h if x in ("S", "K", "K!")} if h & {"S!", "K!"} else set()
            if "S!" not in by[t]:
                h.discard("S")
            if not h:  # left out: the style may still want it (a snare first, then a kick, then a hi-hat)
                kind = 3 if "S" in raw else 2 if "K" in raw else 1 if raw & {"C", "X"} else 0
                if kind:
                    add_off8.append((kind, st, t, {L_SNARE} if kind == 3 else {L_KICK} if kind == 2 else {L_HAT}))
        if st >= 4 and "K?" in h and "K" not in h:
            h |= {"K", "K!"}
            if st == 5 and "S" in h and h & {"C", "X"}:
                h.discard("S")
        lanes, cym = set(), False
        if "S" in h:
            lanes.add(L_SNARE)
            if "K" in h:
                lanes.add(L_KICK)
            cym = "X" in h and st >= 3 or st == 5 and bool(h & {"C", "X"})  # crash on a beat, any cymbal on beat 1
        elif "K" in h:
            if st >= 3 or "K!" in h:
                lanes.add(L_KICK)
            cym = "X" in h and st >= 4 or st == 5 and bool(h & {"C", "X"}) or not lanes  # a weak kick off the beat: its cymbal
        elif h & {"C", "X"}:
            cym = True
        if cym and len(lanes) < 2:
            if L_KICK in lanes:
                lanes.add(L_HAT)  # chords take one lane per thumb
            elif L_SNARE in lanes or "X" in h:
                lanes.add(L_CYM)
            else:  # hi-hat / ride alone; faster than 8ths, both hands in turn
                lanes.add(L_CYM if last_cym is not None and t - last_cym <= TPB // 4 and last_lane == L_HAT else L_HAT)
            last_cym, last_lane = t, (next(iter(lanes)) if len(lanes) == 1 else None)
        elif len(lanes) == 1 and lanes & {L_KICK, L_SNARE} and h & {"C", "X"}:
            add_chord.append((st, t, L_HAT if L_KICK in lanes else L_CYM))
        for tom, lane in (("TH", L_CYM), ("TL", L_HAT)):
            if tom in h and len(lanes) < 2 and lane not in lanes:
                lanes.add(lane)
        if lanes:
            out.append((t, 60, lanes))
    if bpm:
        out = styled(out, by, timing, drumstyle.target(genre, bpm), add_off8, add_chord)
    # fast runs of single snare gems: two hands, lanes 1 and 2 in turn
    k = 0
    while k < len(out):
        j = k
        while j + 1 < len(out) and out[j + 1][0] - out[j][0] <= TPB // 4 and out[j][2] == {1} and out[j + 1][2] == {1}:
            j += 1
        for q in range(k + 1, j + 1, 2):
            out[q] = (out[q][0], out[q][1], {2})
        k = j + 1
    return out


STEADY = 0.3  # hits left out between the 8ths on the same spot of >= 30 % of the beats: a steady layer, not detail


def styled(out, by, timing, tg, add_off8, add_chord):
    """Leans the chart toward its genre and tempo's style (drumstyle.target: gems per beat, share between the 8ths,
    share of chords) with what the drums really play: hits left out between the 8ths come back (snares first, then
    kicks, then hi-hats; the 16th before a beat first; never a steady layer), cymbals join kicks and snares (the
    strongest beats first) or leave them (the weakest first, never a crash on beat 1 or 3). Kicks and snares already
    in the chart always stay. Gems per beat is not steered: official charts spread too widely around it."""
    ev = {t: set(l) for t, _, l in out}
    if len(ev) < 20:
        return out
    st = {t: timing.strength(t) for t in ev}
    ts = sorted(ev)
    beats = sum((b - a) / beat_ticks(*timing.sigs[bisect.bisect_right(timing._st, a) - 1][1:])[0] for a, b in zip(ts, ts[1:]))
    n = len(ev); off8 = sum(v < 2 for v in st.values()); chords = sum(len(l) > 1 for l in ev.values())
    # 1. between the 8ths; not a steady layer (a shaker or 16th hi-hat on the same spot of most beats is a groove)
    pos = lambda t: (t - timing.sigs[bisect.bisect_right(timing._st, t) - 1][0]) % beat_ticks(*timing.sigs[bisect.bisect_right(timing._st, t) - 1][1:])[0]
    per_pos = collections.Counter(pos(t) for _, _, t, _ in add_off8)
    steady = {p for p, c in per_pos.items() if c >= STEADY * beats}
    for kind, s, t, lanes in sorted(add_off8, key=lambda x: (-x[0], -x[1], x[2])):
        if pos(t) in steady:
            continue
        if off8 >= tg["off8"] * n or n >= tg["gpb"] * beats * 1.1:
            break
        if t in ev:
            continue
        if lanes == {L_HAT} and any(ev.get(u) == {L_HAT} for u in (t - TPB // 4, t + TPB // 4)):
            lanes = {L_CYM}  # 16th hi-hats: both hands
        ev[t] = set(lanes); st[t] = timing.strength(t); n += 1; off8 += 1
    lone = lambda t: len(ev[t]) == 1 and ev[t] <= {L_HAT, L_CYM} and not (by.get(t, set()) & {"X", "TH", "TL"})
    if off8 > tg["off8"] * n * 1.25:
        for t in sorted((t for t in ev if st[t] < 2 and lone(t)), key=lambda t: (st[t], t)):
            if off8 <= tg["off8"] * n:
                break
            del ev[t]; n -= 1; off8 -= 1
    # 2. chords
    for s, t, lane in sorted(add_chord, key=lambda x: (-x[0], x[1])):
        if chords >= tg["chords"] * n:
            break
        if t in ev and len(ev[t]) == 1:
            ev[t].add(lane); chords += 1
    if chords > tg["chords"] * n * 1.25:
        keep = lambda t: "X" in by.get(t, set()) and st[t] >= 4
        for t in sorted((t for t in ev if len(ev[t]) > 1 and ev[t] & {L_KICK, L_SNARE} and ev[t] & {L_HAT, L_CYM} and not keep(t)),
                        key=lambda t: (st[t], t)):
            if chords <= tg["chords"] * n:
                break
            ev[t] -= {L_HAT, L_CYM}; chords -= 1
    return [(t, 60, ev[t]) for t in sorted(ev)]

FILL_RATIO = 1.5  # a fill: the hits between the 8ths in a bar's last FILL_BEATS beats, per beat, >= this x the rest's


def fill_bars(by, timing):
    """Bars whose end is a fill: more hits between the 8ths there than in the rest of the bar (a steady 16th shaker
    or hi-hat is a groove, not a fill)."""
    end, rest, beats = {}, {}, {}
    for t, h in by.items():
        b = timing.bar_of(t)
        k = bisect.bisect_right(timing._st, t) - 1
        beats[b] = beat_ticks(*timing.sigs[k][1:])[1]
        if timing.strength(t) < 2 and h - {"P"}:
            d = end if in_fill(timing, t) else rest
            d[b] = d.get(b, 0) + 1
    return {b for b, n in end.items()
            if n >= 2 and n / FILL_BEATS >= FILL_RATIO * rest.get(b, 0) / max(1, beats[b] - FILL_BEATS)}


ROLL_MIN, ROLL_STEP = 4, TPB // 4  # a snare roll: >= 4 snares, each <= a 16th (120 ticks) after the last


def snare_rolls(by, timing):
    """Ticks of snare rolls: ROLL_MIN or more snare hits in a row, each at most ROLL_STEP after the last, with no
    snare between the 8ths in the beat before and after (a steady 16th shaker read as a snare is not a roll)."""
    ts = sorted(t for t, h in by.items() if "S" in h)
    off8 = [t for t in ts if timing.strength(t) < 2]
    out, k = set(), 0
    while k < len(ts):
        j = k
        while j + 1 < len(ts) and ts[j + 1] - ts[j] <= ROLL_STEP:
            j += 1
        if j - k + 1 >= ROLL_MIN:
            a, b = ts[k], ts[j]
            beat = beat_ticks(*timing.sigs[bisect.bisect_right(timing._st, a) - 1][1:])[0]
            if not any(a - beat <= t < a or b < t <= b + beat for t in off8):
                out.update(ts[k:j + 1])
        k = j + 1
    return out


def in_fill(timing, t):
    k = bisect.bisect_right(timing._st, t) - 1
    t0, num, den = timing.sigs[k]
    beat, nb = beat_ticks(num, den)
    return (t - t0) % (beat * nb) >= beat * (nb - FILL_BEATS)


def transcribe(wav, grid, ctx):
    """Hits on the grid (drumhits.py); the kick's velocity says how sure it is (110 strong, 80 kick, 30 maybe)."""
    return [(grid[j], 0.06, [(n, v)]) for j, n, v in drumhits.notes(drumhits.detect(wav, grid))]


def chart(notes, timing, ctx):
    genre, bpm = ctx.get("genre"), ctx.get("bpm")
    events = onsets_from_drums(notes, timing, ctx.get("from_stems", False), genre=genre, bpm=bpm)
    tg = drumstyle.target(genre, bpm)
    print(f"drums style: {tg['style'].lower()} ({genre or 'no genre'}, {bpm:.0f} BPM): aims at {tg['chords']:.0%} chords, "
          f"{tg['off8']:.0%} of the gems between the 8ths; this chart: {sum(len(e[2]) > 1 for e in events) / max(1, len(events)):.0%} / "
          f"{sum(timing.strength(e[0]) < 2 for e in events) / max(1, len(events)):.0%} (the stems decide how close it gets)")
    return events


def held(ctx):
    return None  # drums are never held (official 0 %)
