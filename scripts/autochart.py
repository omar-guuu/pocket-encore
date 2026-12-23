#!/usr/bin/env python3
"""Generates a Rock Band-format MIDI (for mid2rbu) from a plain multi-instrument transcription.

    python autochart.py <source.mid> <out.mid> --offset 9.180 --bpm 150.15
        [--drums 1] [--bass 3] [--guitar 2] [--vocals 4]
        [--od-every 6 --od-first 2 --od-bars 1]
        [--intro-stems <wav dir> --intro-start 4.3] [--name "PUSH IT"]
        [--vocal-events vocal_notes.json] [--solo guitar:6.8:20.3 ...]

--offset: audio time (s) of the source MIDI's tick 0 (found with align.js).
--bpm:    real tempo of the recording (source tempo corrected for drift).
--genre:  the song's genre (song.json): the chart builders' style (drumstyle.py, guitarstyle.py, ...; FINDINGS §44-49).
--charters drums=standard,vocals=classic: the chart builder of each part (charters/; default standard). Each part's
          Expert gems come from its builder; the rest (lead-in, intro, thumbs, Hard/Medium/Easy, overdrive, solos,
          held-note tails, BEAT) is shared.
--tempo-map: keep the source's own tempo and time signature changes after --offset (stemchart.py writes the
          song's detected tempo and time signatures); --bpm is then only the median tempo, for reports.
Track numbers are indexes into the source file; "0,4" = track 0 until track 4's first note, then track 4.
--vocal-events: vocal notes from the vocal stem (charters/transcribe_vocals.py) instead of a MIDI track (rapped vocals).
--solo PART:START:END: a solo section (note 103) on that part, in audio seconds; repeatable (max 4 per part). Output: 480 ticks per beat, a lead-in made of one
shorter bar followed by whole 4/4 bars, so source tick 0 lands exactly on --offset and the bars just
before it line up with the music; tracks PART DRUMS/BASS/GUITAR/VOCALS and BEAT.
Overdrive: note 116 on every track for --od-bars bar(s) every --od-every bars, from song bar --od-first
(bars counted from source tick 0; official charts have a phrase every 10-15 s).
Intro: with --intro-stems, notes for the part of the audio before source tick 0 (from --intro-start)
are detected from the prepared stems (drums.wav, bass_guitar.wav, lead_guitar.wav; 44.1 kHz mono) and
quantised to 16th notes: drums alternating kick/snare lanes, bass and guitar alternating the middle lanes, each a sustain until
the next onset. Drums, guitar, bass, vocals: the gems of each part come from its chart builder (charters/).
Difficulties: Expert = everything (notes closer than 125 ms, drums 90 ms, thinned by beat strength), then
Hard/Medium/Easy picked from Expert like the official charts do (reduce.py).
"""
import argparse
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
import charters

TPB = 480
DIFF_BASE = {"easy": 60, "medium": 72, "hard": 84, "expert": 96}
INTRO_LANES = {"drums": (2, 1), "bass": (1, 2), "guitar": (1, 2)}  # the intro's two lanes (drums: kick, snare)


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


# Thumbs: lanes 0-1 (red, yellow) are played with the left thumb, lanes 2-3 (blue, green) with the right. In the
# official charts, when bass/guitar gems come 250 ms or less apart, about 75 % of the lane changes switch thumbs and
# runs of one-thumb changes are short (Expert, longest per song: p50 1, p90 3; at 150 ms or less: max 2). Repeated
# notes that bounce between two neighbouring lanes (0-1 or 2-3) would otherwise make long one-thumb alternations.
FAST_MS = 250


def spread_hands(events, timing, fast_ms=FAST_MS, longest=2, adjacent=False):
    """A run of fast one-thumb lane changes (x y x y ... on lanes 0/1 or 2/3, single gems <= fast_ms apart) longer
    than `longest` changes keeps x and moves every y to the same place on the other thumb (0<->2, 1<->3), so the
    alternation is shared by both thumbs. adjacent (builders with SMALL_JUMPS, e.g. the Simple guitar): the run moves
    to the two middle lanes instead (1 2 1 2, in the run's direction), so its moves stay one lane. Returns (events,
    number of gems moved)."""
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
            if adjacent:
                (x,) = ev[k][2]
                lx, ly = (1, 2) if x < y else (2, 1)
                for j in range(k, m + 1):
                    want = lx if (j - k) % 2 == 0 else ly
                    if ev[j][2] != {want}:
                        ev[j][2] = {want}
                        moved += 1
            else:
                other = {0: 2, 1: 3, 2: 0, 3: 1}[y]
                for j in range(k + 1, m + 1, 2):
                    ev[j][2] = {other}
                    moved += 1
        k = max(m, k + 1)
    return [tuple(e) for e in ev], moved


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


# share "rules" (the "Rules" chart builders, work/Rules/General Rules.md from the RBN authoring guides): a note is held
# when its tail, ending the standard 16th before the next gem, is longer than a 16th; no share cap, tails never
# overlap. So a plain 8th (an 8th minus the 16th gap = a 16th) stays a tap, a dotted 8th or longer is held. (Using the
# rules' smallest gap, a 32nd, held every 8th of a MIDI part: Push It 100 % of its guitar and bass, FINDINGS §54.)
# Unheld gems stay 30 ticks (a 64th). Vocals keep their 300 ms before the next gem (official Unplugged vocal charts
# never leave less).
RULES_MIN = TPB // 4


def rules_tail(d, room):
    """Tail of a gem lasting d under the authoring rules, given the room before the next gem (0: not held)."""
    tail = min(d, room)
    return tail if tail > RULES_MIN else 0


def sixteenth_spacing(events, timing, name):
    """The authoring rules' spacing ("Rules" chart builders, MIN_SPACING): no two Expert gems closer than a 16th. Of two
    gems too close, the one on the stronger beat stays (then a chord, then the earlier one)."""
    out, dropped = [], 0
    for e in sorted(events, key=lambda e: e[0]):
        if out and e[0] - out[-1][0] < TPB // 4:
            a = out[-1]
            ka = (timing.strength(a[0]), len(a[2]) > 1)
            kb = (timing.strength(e[0]), len(e[2]) > 1)
            if kb > ka:
                out[-1] = e
            dropped += 1
            continue
        out.append(e)
    if dropped:
        print(f"{name}: {dropped} gems closer than a 16th to the one before left out (authoring rules)")
    return out


def held_notes(ex, rule, gap, share=None):
    """Expert gems that may be held: {tick: source length}. share (a style's held share, guitarstyle.py): notes of half
    a beat or more with room after them qualify, and the longest up to that share are kept; otherwise the rule's.
    share "rules": every note longer than a 16th (the tail is checked per difficulty, track_from)."""
    if share == "rules":
        return {t: d for t, d, _ in ex if d > RULES_MIN}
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
        rules = rule and held_share == "rules"
        if rules:
            mine = {t: d for t, d, _ in events if d > RULES_MIN}  # this difficulty's own lengths, no share cap
        elif rule:
            ts = [t for t, _, _ in events if t in held]
            mine = {t: held[t] for t in sorted(ts, key=lambda t: -held[t])[:int(len(events) * rule["max"])]}
        for i, (t, d, lanes) in enumerate(events):
            nxt = events[i + 1][0] if i + 1 < len(events) else t + d + gap_of(diff)
            if rules:
                tail = rules_tail(mine.get(t, 0), nxt - t - gap_of(diff))
                dur = tail if tail else 30
                for lane in lanes:
                    msgs.append((t, 1, mido.Message("note_on", note=base + lane, velocity=100)))
                    msgs.append((t + dur, 0, mido.Message("note_off", note=base + lane, velocity=0)))
                continue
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
    ap.add_argument("--genre", help="the song's genre (song.json): the chart builders' style (drumstyle.py, guitarstyle.py...)")
    ap.add_argument("--charters", help="chart builder per part, e.g. drums=standard,vocals=classic (charters/); default standard")
    ap.add_argument("--shift", action="append", default=[],
                    help="PART:SECONDS, moves that part's source notes (partsync.py: a MIDI part behind its stem); repeatable")
    ap.add_argument("--chords", type=float, help="guitar chord share wanted (0-0.6); default from the source's chords")
    ap.add_argument("--vocal-events")
    ap.add_argument("--solo", action="append", default=[])
    ap.add_argument("--tempo-map", action="store_true")
    a = ap.parse_args()
    ch = charters.load_all(a.charters)
    if any(c.name != charters.DEFAULT for c in ch.values()):
        print("chart builders: " + ", ".join(f"{p} {c.label}" for p, c in ch.items()))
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

    ctx = {"genre": a.genre, "bpm": a.bpm, "from_stems": from_stems, "chords": a.chords}

    def part(name, idxs, stem=None):
        """A part's Expert gems from its chart builder (charters/), then the intro and Hard/Medium/Easy (shared)."""
        sh = int(round(shifts.get(name, 0.0) / beat_s * TPB))  # seconds -> output ticks at the song's tempo
        if sh:
            print(f"{name}: notes moved {shifts[name] * 1000:+.0f} ms to match its stem (partsync.py)")
        notes = [(conv(s) + sh, int(round(d * scale)), p, v) for s, d, p, v in merged_notes(idxs)]
        events = ch[name].chart(notes, timing, ctx)
        if stem and a.intro_stems:
            times = detect_onsets(f"{a.intro_stems}/{stem}", a.intro_start, a.offset - 0.05)
            events = intro_events(times, sec_to_tick, lead, INTRO_LANES[name]) + events
        if name != "drums":
            events, moved = spread_hands(events, timing, adjacent=bool(ch[name].small_jumps))
            if moved:
                print(f"{name}: {moved} gems moved to the other thumb (fast one-thumb alternations)")
        if ch[name].min_spacing:
            events = sixteenth_spacing(events, timing, name)
        # a builder may name gems the Expert pruning keeps (ctx["keep"][part]: the Rules guitar's 16th streams)
        return reduce_part(events, timing, name, prune_expert=True, keep=ctx.get("keep", {}).get(name))

    drums = part("drums", tracks_of(a.drums), "drums.wav")
    bass = part("bass", tracks_of(a.bass), "bass_guitar.wav")
    guitar = part("guitar", tracks_of(a.guitar), "lead_guitar.wav")
    if a.vocal_events:
        # Vocals from the vocal stem (transcribe_vocals.py): the chart builder places the syllables
        with open(a.vocal_events) as f:
            vn = json.load(f)["notes"]
        sung = ch["vocals"].chart_sung(vn, audio_tick, timing, ctx)
        if ch["vocals"].min_spacing:
            sung = sixteenth_spacing(sung, timing, "vocals")
        vocals = reduce_part(sung, timing, "vocals", prune_expert=True)
    else:
        vocals = part("vocals", tracks_of(a.vocals))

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
    out.tracks.append(track_from("PART DRUMS", drums, base_shift=1, overdrive=overdrive, solos=solos["drums"]))
    out.tracks.append(track_from("PART BASS", bass, overdrive=overdrive, solos=solos["bass"], sustains="instrument", ms_tick=ms_tick,
                                 held_share=ch["bass"].held(ctx)))
    out.tracks.append(track_from("PART GUITAR", guitar, overdrive=overdrive, solos=solos["guitar"], sustains="instrument", ms_tick=ms_tick,
                                 held_share=ch["guitar"].held(ctx)))
    out.tracks.append(track_from("PART VOCALS", vocals, overdrive=overdrive, solos=solos["vocals"], sustains="vocals", ms_tick=ms_tick,
                                 held_share=ch["vocals"].held(ctx)))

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
