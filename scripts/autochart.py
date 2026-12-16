#!/usr/bin/env python3
"""Generates a Rock Band-format MIDI (for mid2rbu) from a plain multi-instrument transcription.

    python autochart.py <source.mid> <out.mid> --offset 9.180 --bpm 150.15
        [--drums 1] [--bass 3] [--guitar 2] [--vocals 4]
        [--od-every 6 --od-first 2 --od-bars 1]
        [--intro-stems <wav dir> --intro-start 4.3] [--name "PUSH IT"]
        [--vocal-events vocal_notes.json] [--solo guitar:6.8:20.3 ...]

--offset: audio time (s) of the source MIDI's tick 0 (found with align.js).
--bpm:    real tempo of the recording (source tempo corrected for drift).
--genre:  the song's genre (song.json): the drum chart's style (drumstyle.py, FINDINGS §44).
--tempo-map: keep the source's own tempo and time signature changes after --offset (stemchart.py writes the
          song's detected tempo and time signatures); --bpm is then only the median tempo, for reports.
Track numbers are indexes into the source file; "0,4" = track 0 until track 4's first note, then track 4.
--vocal-events: vocal notes from the vocal stem (vocalchart.py) instead of a MIDI track (rapped vocals).
--solo PART:START:END: a solo section (note 103) on that part, in audio seconds; repeatable (max 4 per part). Output: 480 ticks per beat, a lead-in made of one
shorter bar followed by whole 4/4 bars, so source tick 0 lands exactly on --offset and the bars just
before it line up with the music; tracks PART DRUMS/BASS/GUITAR/VOCALS and BEAT.
Overdrive: note 116 on every track for --od-bars bar(s) every --od-every bars, from song bar --od-first
(bars counted from source tick 0; official charts have a phrase every 10-15 s).
Intro: with --intro-stems, notes for the part of the audio before source tick 0 (from --intro-start)
are detected from the prepared stems (drums.wav, bass_guitar.wav, lead_guitar.wav; 44.1 kHz mono) and
quantised to 16th notes: drums alternating kick/snare lanes, bass and guitar alternating the middle lanes, each a sustain until
the next onset. Drums: which hits become gems and on which lanes as in the official charts (onsets_from_drums).
Difficulties: Expert = everything (notes closer than 125 ms, drums 90 ms, thinned by beat strength), then
Hard/Medium/Easy picked from Expert like the official charts do (reduce.py).
"""
import argparse
import collections
import bisect
import json
import math
import struct
import wave
import os
import sys
import mido

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # mksong runs python -I
from reduce import Timing, beat_ticks, reduce_part
import drumstyle
import guitarstyle
import bassstyle
import vocalstyle

TPB = 480
DIFF_BASE = {"easy": 60, "medium": 72, "hard": 84, "expert": 96}

# Drum lanes as most official charts lay them out (FINDINGS §43; mask bit = lane, left to right; lanes 0-1 left thumb,
# 2-3 right): hi-hat/ride 0, snare 1, kick 2, crash and the cymbal of a snare chord 3, toms 3 (high) / 0 (low).
L_HAT, L_SNARE, L_KICK, L_CYM = 0, 1, 2, 3
KICK, SNARE = {35, 36}, {37, 38, 39, 40}
CRASH, RIDE, HAT = {49, 52, 55, 57}, {51, 53, 59}, {42, 44, 46}
TOM_HI, TOM_LO = {47, 48, 50}, {41, 43, 45}
# anything else (tambourine 54, cowbell 56, shakers...) is left out, except in bars with no hi-hat/ride/crash: there
# its hits on the 8th-note grid stand in for the hi-hat (the time-keeping layer)
def notes_of(track):
    """[(start tick, length, note, velocity)]"""
    tick, on, out = 0, {}, []
    for msg in track:
        tick += msg.time
        if msg.type == "note_on" and msg.velocity > 0:
            on[(msg.note, msg.channel)] = (tick, msg.velocity)
        elif msg.type in ("note_off", "note_on") and (msg.note, msg.channel) in on:
            s, vel = on.pop((msg.note, msg.channel))
            out.append((s, tick - s, msg.note, vel))
    return sorted(out)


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


# Thumbs: lanes 0-1 (red, yellow) are played with the left thumb, lanes 2-3 (blue, green) with the right. In the
# official charts, when bass/guitar gems come 250 ms or less apart, about 75 % of the lane changes switch thumbs and
# runs of one-thumb changes are short (Expert, longest per song: p50 1, p90 3; at 150 ms or less: max 2). Repeated
# notes that bounce between two neighbouring lanes (0-1 or 2-3) would otherwise make long one-thumb alternations.
FAST_MS = 250


def spread_hands(events, timing, fast_ms=FAST_MS, longest=2):
    """A run of fast one-thumb lane changes (x y x y ... on lanes 0/1 or 2/3, single gems <= fast_ms apart) longer
    than `longest` changes keeps x and moves every y to the same place on the other thumb (0<->2, 1<->3), so the
    alternation is shared by both thumbs. Returns (events, number of gems moved)."""
    hand = lambda l: 0 if l < 2 else 1
    ev = [list(e) for e in events]
    ms = [timing.ms(e[0]) for e in ev]

    def one_thumb_step(i):  # gem i -> gem i+1
        a, b = ev[i][2], ev[i + 1][2]
        if len(a) != 1 or len(b) != 1 or ms[i + 1] - ms[i] > fast_ms:
            return False
        (x,), (y,) = a, b
        return x != y and hand(x) == hand(y)

    moved, k, n = 0, 0, len(ev)
    while k < n - 1:
        m = k
        while m + 1 < n and one_thumb_step(m):
            m += 1
        if m - k > longest:
            (y,) = ev[k + 1][2]
            other = {0: 2, 1: 3, 2: 0, 3: 1}[y]
            for j in range(k + 1, m + 1, 2):
                ev[j][2] = {other}
                moved += 1
        k = max(m, k + 1)
    return [tuple(e) for e in ev], moved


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


def intro_events(times, sec_to_tick, end_tick, lanes):
    """16th-quantised gems from onset times, alternating between two lanes; each lasts until the next one."""
    ticks = sorted({int(round(sec_to_tick(t) / 120.0)) * 120 for t in times})
    ticks = [t for t in ticks if t < end_tick]
    return [(t, (ticks[i + 1] if i + 1 < len(ticks) else end_tick) - t, {lanes[i % 2]}) for i, t in enumerate(ticks)]


def read_mono(path):
    with wave.open(path, "rb") as w:
        if w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit(f"{path}: need 16-bit mono (output of prepwav.js)")
        rate, raw = w.getframerate(), w.readframes(w.getnframes())
    return rate, struct.unpack(f"<{len(raw) // 2}h", raw)


def detect_onsets(path, start_s, end_s):
    """Onset times (s) in [start_s, end_s): a 10 ms frame at least 12 dB above the previous one and above -35 dBFS."""
    rate, x = read_mono(path)
    hop, prev, out = rate // 100, -120.0, []
    for i in range(int(start_s * rate), min(len(x), int(end_s * rate)) - hop, hop):
        e = sum(v * v for v in x[i:i + hop]) / hop / (32768.0 ** 2)
        db = 10 * math.log10(e + 1e-12)
        if db - prev > 12 and db > -35:
            out.append(i / rate)
        prev = db
    return out


# Held notes (FINDINGS §30-31). A gem is held only when its source note is long enough; lower difficulties hold only
# gems Expert holds; at most `max` of each difficulty's gems are held (the longest win); the tail stops `gap` ticks
# (and at least `gap_ms`) before the next gem; tails shorter than an 8th are dropped.
#   bass/guitar: official ~7 % held (p90 26 %); gaps from the RBN guides: 1/16 Expert/Hard, 3/16 Medium, 1/4 Easy.
#   vocals: official ~23 % held (p90 42 %), tails median a dotted 8th, and >= ~300 ms before the next gem on every
#   difficulty (p5 298-323 ms).
#   drums: never held (official 0 %).
SUS_GAP = {"expert": 120, "hard": 120, "medium": 360, "easy": 480}
SUS = {"instrument": dict(src_min=480, min=240, max=0.15, gap_ms=0),
       "vocals": dict(src_min=240, min=200, max=0.30, gap_ms=300)}


def held_notes(ex, rule, gap, share=None):
    """Expert gems that may be held: {tick: source length}. share (a style's held share, guitarstyle.py): notes of half
    a beat or more with room after them qualify, and the longest up to that share are kept; otherwise the rule's."""
    src_min = rule["min"] if share is not None else rule["src_min"]
    held = {}
    for i, (t, d, _) in enumerate(ex):
        nxt = ex[i + 1][0] if i + 1 < len(ex) else t + d + gap
        if d >= src_min and min(d, nxt - t - gap) >= rule["min"]:
            held[t] = d
    if share is not None:
        held = dict(sorted(held.items(), key=lambda x: -x[1])[:int(len(ex) * share)])
    return held


def track_from(name, per_diff, base_shift=0, kicks=None, overdrive=(), solos=(), sustains=None, ms_tick=1.0, held_share=None):
    """sustains: None = all gems short (drums), "instrument" or "vocals" = held-note rules above.
    ms_tick: milliseconds per tick at the song tempo (for gap_ms). held_share: the style's share of held gems."""
    msgs = []
    rule = SUS.get(sustains)
    gap_of = lambda diff: max(SUS_GAP[diff], int(rule["gap_ms"] / ms_tick)) if rule else 0
    held = held_notes(per_diff.get("expert", []), rule, gap_of("expert"), held_share) if rule else {}
    for diff, events in per_diff.items():
        base = DIFF_BASE[diff] + base_shift
        mine = {}
        if rule:
            ts = [t for t, _, _ in events if t in held]
            mine = {t: held[t] for t in sorted(ts, key=lambda t: -held[t])[:int(len(events) * rule["max"])]}
        for i, (t, d, lanes) in enumerate(events):
            nxt = events[i + 1][0] if i + 1 < len(events) else t + d + gap_of(diff)
            tail = min(mine.get(t, 0), nxt - t - gap_of(diff)) if rule else 0
            dur = tail if rule and tail >= rule["min"] else 30
            for lane in lanes:
                msgs.append((t, 1, mido.Message("note_on", note=base + lane, velocity=100)))
                msgs.append((t + dur, 0, mido.Message("note_off", note=base + lane, velocity=0)))
    for t in kicks or []:
        for diff in DIFF_BASE:
            msgs.append((t, 1, mido.Message("note_on", note=DIFF_BASE[diff], velocity=100)))
            msgs.append((t + 30, 0, mido.Message("note_off", note=DIFF_BASE[diff], velocity=0)))
    for s, e in overdrive:
        msgs.append((s, 1, mido.Message("note_on", note=116, velocity=100)))
        msgs.append((e, 0, mido.Message("note_off", note=116, velocity=0)))
    for s, e in solos:
        msgs.append((s, 1, mido.Message("note_on", note=103, velocity=100)))
        msgs.append((e, 0, mido.Message("note_off", note=103, velocity=0)))
    return to_track(name, msgs)


def to_track(name, msgs):
    track = mido.MidiTrack([mido.MetaMessage("track_name", name=name, time=0)])
    now = 0
    for t, _, msg in sorted(msgs, key=lambda x: (x[0], x[1])):
        track.append(msg.copy(time=t - now))
        now = t
    track.append(mido.MetaMessage("end_of_track", time=0))
    return track


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source"); ap.add_argument("out")
    ap.add_argument("--offset", type=float, required=True)
    ap.add_argument("--bpm", type=float, required=True)
    ap.add_argument("--drums", default="1"); ap.add_argument("--bass", default="3")
    ap.add_argument("--guitar", default="2"); ap.add_argument("--vocals", default="4")
    ap.add_argument("--od-every", type=int, default=6); ap.add_argument("--od-first", type=int, default=2)
    ap.add_argument("--od-bars", type=int, default=1)
    ap.add_argument("--intro-stems"); ap.add_argument("--intro-start", type=float, default=0.0)
    ap.add_argument("--name", default="SONG")
    ap.add_argument("--genre", help="the song's genre (song.json): sets the drum chart's style (drumstyle.py)")
    ap.add_argument("--shift", action="append", default=[],
                    help="PART:SECONDS, moves that part's source notes (partsync.py: a MIDI part behind its stem); repeatable")
    ap.add_argument("--chords", type=float, help="guitar chord share wanted (0-0.6); default from the source's chords")
    ap.add_argument("--vocal-events")
    ap.add_argument("--solo", action="append", default=[])
    ap.add_argument("--tempo-map", action="store_true")
    a = ap.parse_args()
    tracks_of = lambda v: [int(x) for x in str(v).split(",") if x.strip() != ""]

    src = mido.MidiFile(a.source)
    from_stems = any(m.type == "track_name" and m.name == "stemchart" for m in src.tracks[0])  # stemchart.py's MIDI
    scale = TPB / src.ticks_per_beat
    beat_s = 60.0 / a.bpm
    if a.tempo_map:
        # the source's tempo and time signature changes (ticks scaled to TPB), used as they are after the lead-in
        st, ss = [], []
        for tr in src.tracks:
            tk = 0
            for msg in tr:
                tk += msg.time
                if msg.type == "set_tempo": st.append((int(round(tk * scale)), msg.tempo))
                elif msg.type == "time_signature": ss.append((int(round(tk * scale)), msg.numerator, msg.denominator))
        src_timing = Timing(st, ss)
        st, ss = src_timing.tempos, src_timing.sigs
        beat_s = st[0][1] / 1e6
        src_ms = [src_timing.ms(t) for t, _ in st]
        def src_tick(sec):  # seconds after --offset -> source tick
            ms = sec * 1000; k = max(0, bisect.bisect_right(src_ms, ms) - 1)
            return st[k][0] + (ms - src_ms[k]) * 1000 / st[k][1] * TPB

    # Lead-in: n whole beats ending exactly at --offset; tempo of the lead-in adjusted to make it exact.
    lead_beats = max(1, round(a.offset / beat_s))
    lead_bpm = 60.0 * lead_beats / a.offset
    full_bars, extra = divmod(lead_beats, 4)
    lead = lead_beats * TPB
    short_bar = extra * TPB  # the shorter bar (if any) comes first; whole 4/4 bars run up to the song start
    conv = lambda t: lead + int(round(t * scale))
    sec_to_tick = lambda t: t / a.offset * lead  # inside the lead-in (constant tempo lead_bpm)

    # Audio time (s) -> output tick: lead-in (constant lead_bpm) before --offset, --bpm (or the source's tempo
    # changes) after it.
    lead_sigs = [(0, extra, 4), (short_bar, 4, 4)] if extra else [(0, 4, 4)]
    if a.tempo_map:
        audio_tick = lambda t: sec_to_tick(t) if t < a.offset else lead + src_tick(t - a.offset)
        tempos = [(0, mido.bpm2tempo(lead_bpm))] + [(lead + t, us) for t, us in st]
        sigs = [x for x in lead_sigs if x[0] < lead] + [(lead + t, n, d) for t, n, d in ss]
    else:
        audio_tick = lambda t: sec_to_tick(t) if t < a.offset else lead + (t - a.offset) / beat_s * TPB
        tempos, sigs = [(0, mido.bpm2tempo(lead_bpm)), (lead, mido.bpm2tempo(a.bpm))], lead_sigs
    timing = Timing(tempos, sigs)

    def merged_notes(idxs):
        """Notes of one or more source tracks; each later track takes over from its first note ("0,4": track 0
        until track 4 starts, then track 4)."""
        out = []
        for k, idx in enumerate(idxs):
            notes = notes_of(src.tracks[idx])
            if k + 1 < len(idxs):
                nxt = notes_of(src.tracks[idxs[k + 1]])
                if nxt:
                    notes = [n for n in notes if n[0] < nxt[0][0]]
            if k > 0 and out:
                notes = [n for n in notes if n[0] >= out[-1][0]]
            out = sorted(out + notes)
        return out

    shifts = {}
    for spec in a.shift:
        k, v = spec.split(":")
        if k not in ("drums", "bass", "guitar", "vocals"):
            raise SystemExit(f"--shift {spec}: part must be drums, bass, guitar or vocals")
        shifts[k] = float(v)

    def part(idxs, kind, stem=None, lanes=(1, 2), name="guitar"):
        sh = int(round(shifts.get(name, 0.0) / beat_s * TPB))  # seconds -> output ticks at the song's tempo
        if sh:
            print(f"{name}: notes moved {shifts[name] * 1000:+.0f} ms to match its stem (partsync.py)")
        notes = [(conv(s) + sh, int(round(d * scale)), p, v) for s, d, p, v in merged_notes(idxs)]
        bs = bassstyle.target(a.genre) if name == "bass" and a.genre else None  # bass style (FINDINGS §46)
        events = (onsets_from_drums(notes, timing, from_stems, genre=a.genre, bpm=a.bpm) if kind == "drums"
                  else onsets_from_pitched(notes, timing, chords=(name == "guitar"), target=a.chords if name == "guitar" else None,
                                       genre=a.genre if name == "guitar" else None, bpm=a.bpm if name == "guitar" else None,
                                       steps=bs["steps"] if bs else None))
        if bs:
            print(f"bass style: {bs['style'].lower()} ({a.genre}): {'bigger' if bs['steps'] == (1, 5) else 'usual'} lane jumps, "
                  f"{bs['held']:.0%} held notes")
        if kind == "drums":
            tg = drumstyle.target(a.genre, a.bpm)
            print(f"drums style: {tg['style'].lower()} ({a.genre or 'no genre'}, {a.bpm:.0f} BPM): aims at {tg['chords']:.0%} chords, "
                  f"{tg['off8']:.0%} of the gems between the 8ths; this chart: {sum(len(e[2]) > 1 for e in events) / max(1, len(events)):.0%} / "
                  f"{sum(timing.strength(e[0]) < 2 for e in events) / max(1, len(events)):.0%} (the stems decide how close it gets)")
        if name == "guitar" and kind != "drums":
            tg = guitarstyle.target(a.genre, a.bpm)
            ch = "chords as song.json says" if a.chords is not None else f"aims at {tg['chords']:.0%} chords"
            print(f"guitar style: {tg['style'].lower()} ({a.genre or 'no genre'}, {a.bpm:.0f} BPM): {ch}, {tg['held']:.0%} held notes")
        if stem and a.intro_stems:
            times = detect_onsets(f"{a.intro_stems}/{stem}", a.intro_start, a.offset - 0.05)
            events = intro_events(times, sec_to_tick, lead, lanes) + events
        if kind != "drums":
            events, moved = spread_hands(events, timing)
            if moved:
                print(f"{name}: {moved} gems moved to the other thumb (fast one-thumb alternations)")
        return reduce_part(events, timing, name, prune_expert=True), None

    drums, kicks = part(tracks_of(a.drums), "drums", "drums.wav", (L_KICK, L_SNARE), "drums")
    bass, _ = part(tracks_of(a.bass), "pitched", "bass_guitar.wav", (1, 2), "bass")
    guitar, _ = part(tracks_of(a.guitar), "pitched", "lead_guitar.wav", (1, 2))
    if a.vocal_events:
        # Vocals from the vocal stem (vocalchart.py): each syllable where it is sung, one gem per tick (official vocal
        # gems are not on a grid: 79 % on no regular subdivision; snapping to 16ths cost onset F1 .596 -> .550,
        # FINDINGS §49)
        with open(a.vocal_events) as f:
            vn = json.load(f)["notes"]
        by_tick = {}
        for v in vn:
            t = int(round(audio_tick(v["t"])))
            d = max(60, int(round(audio_tick(v["t"] + v["d"]))) - t)
            by_tick.setdefault(t, (d, {v["lane"]}))
        ev = [(t, by_tick[t][0], by_tick[t][1]) for t in sorted(by_tick)]
        vocals = reduce_part(limit_runs(ev), timing, "vocals", prune_expert=True)
    else:
        vocals, _ = part(tracks_of(a.vocals), "pitched", name="vocals")

    # Solos: PART:START:END in audio seconds -> note 103 on that track (mid2rbu needs it longer than one beat).
    # The end is placed just before END so a note starting exactly there is not part of the solo.
    solos = {"drums": [], "bass": [], "guitar": [], "vocals": []}
    for spec in a.solo:
        name, s, e = spec.split(":")
        if name not in solos:
            raise SystemExit(f"--solo {spec}: part must be drums, bass, guitar or vocals")
        st, en = int(round(audio_tick(float(s)))), int(round(audio_tick(float(e)))) - 1
        if en - st <= TPB:
            raise SystemExit(f"--solo {spec}: must be longer than one beat")
        # mid2rbu drops a solo whose end lies after the part's last gem (it needs a gem at or after the end tick on
        # every difficulty): end it on the last gem the part has on all difficulties instead.
        part_ev = {"drums": drums, "bass": bass, "guitar": guitar, "vocals": vocals}[name]
        last = min((ev[-1][0] for ev in part_ev.values() if ev), default=en)
        if en > last:
            print(f"  --solo {spec}: ends after the last {name} gem; solo ends on it ({en - last} ticks earlier)")
            en = last
        if en - st <= TPB:
            raise SystemExit(f"--solo {spec}: no {name} gems in it")
        solos[name].append((st, en))

    end_tick = max(e[-1][0] + e[-1][1] for p in (drums, bass, guitar, vocals) for e in [p["expert"]] if e) + 4 * TPB
    # bar starts from the song start (time signature changes start a new bar)
    bar_starts, k = [], 0
    for i, (t, n, d) in enumerate(timing.sigs):
        nxt = timing.sigs[i + 1][0] if i + 1 < len(timing.sigs) else end_tick + 8 * TPB
        while t < nxt:
            if t >= lead: bar_starts.append(t)
            t += n * TPB * 4 // d
    overdrive = [(bar_starts[b], bar_starts[b + a.od_bars]) for b in range(a.od_first, len(bar_starts) - a.od_bars, a.od_every)
                 if bar_starts[b] < end_tick] if a.od_every > 0 else []

    out = mido.MidiFile(type=1, ticks_per_beat=TPB)
    tempo = mido.MidiTrack([mido.MetaMessage("track_name", name=a.name, time=0)])
    events = [(t, mido.MetaMessage("time_signature", numerator=n, denominator=d)) for t, n, d in timing.sigs]
    events += [(t, mido.MetaMessage("set_tempo", tempo=us)) for t, us in timing.tempos]
    now = 0
    for t, msg in sorted(events, key=lambda x: x[0]):
        tempo.append(msg.copy(time=t - now)); now = t
    tempo.append(mido.MetaMessage("end_of_track", time=0))
    out.tracks.append(tempo)

    ms_tick = 60000.0 / a.bpm / TPB  # at the median tempo
    out.tracks.append(track_from("PART DRUMS", drums, base_shift=1, kicks=kicks, overdrive=overdrive, solos=solos["drums"]))
    out.tracks.append(track_from("PART BASS", bass, overdrive=overdrive, solos=solos["bass"], sustains="instrument", ms_tick=ms_tick,
                                 held_share=bassstyle.target(a.genre)["held"] if a.genre else None))
    out.tracks.append(track_from("PART GUITAR", guitar, overdrive=overdrive, solos=solos["guitar"], sustains="instrument", ms_tick=ms_tick,
                                 held_share=guitarstyle.target(a.genre, a.bpm)["held"] if GUITAR_STYLE["held"] else None))
    out.tracks.append(track_from("PART VOCALS", vocals, overdrive=overdrive, solos=solos["vocals"], sustains="vocals", ms_tick=ms_tick,
                                 held_share=vocalstyle.target(a.genre)["held"] if a.genre else None))
    if a.genre:
        vs = vocalstyle.target(a.genre)
        print(f"vocals style: {vs['style'].lower()} ({a.genre}): {vs['held']:.0%} held notes")

    beat_msgs = []
    for i, (t, n, d) in enumerate(timing.sigs):  # BEAT: 12 on each bar's first beat, 13 on the others
        nxt = timing.sigs[i + 1][0] if i + 1 < len(timing.sigs) else end_tick + 1
        step, nb = beat_ticks(n, d)
        k = 0
        while t < nxt and t <= end_tick:
            note = 12 if k % nb == 0 else 13
            beat_msgs.append((t, 1, mido.Message("note_on", note=note, velocity=100)))
            beat_msgs.append((t + 120, 0, mido.Message("note_off", note=note, velocity=0)))
            t += step; k += 1
    out.tracks.append(to_track("BEAT", beat_msgs))
    out.save(a.out)

    if overdrive: print(f"overdrive: {len(overdrive)} phrases of {a.od_bars} bar(s), first at {timing.ms(overdrive[0][0]) / 1000:.1f} s")
    print(f"lead-in {lead_beats} beats ({extra}/4 + {full_bars} bars of 4/4) at {lead_bpm:.3f} BPM = {a.offset:.3f} s; then "
          + (f"the song's tempo ({len(timing.tempos) - 1} tempo changes, {len(timing.sigs) - (2 if extra else 1)} time signature changes)" if a.tempo_map else f"{a.bpm} BPM"))
    for name, p in (("drums", drums), ("bass", bass), ("guitar", guitar), ("vocals", vocals)):
        print(f"  {name:6} " + "  ".join(f"{d}:{len(p[d])}" for d in ("easy", "medium", "hard", "expert")))
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
