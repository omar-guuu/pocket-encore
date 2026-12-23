#!/usr/bin/env python3
"""Puts one part of a chart MIDI into another chart (Pocket Encore's "Rebuild one part"; mksong.js --part).

    python partsplice.py <into.mid> <from.mid> <out.mid> --part drums|guitar|bass|vocals

The part's track in <into.mid> is replaced by the one in <from.mid>; every other track of <into.mid> is kept as it
is. Events are moved by time (seconds), not by tick, so the two charts can have different tempo maps or ticks per
beat (an edited chart has the tempo map of the built chart, reaperpack.js). With the same tempo map and ticks per
beat the part comes over tick for tick.
Vocals: an edited chart keeps its 4-lane vocals in PART KEYS (reaperpack.js; chartimport.py reads them from there),
so PART KEYS gets them when <into.mid> has that track; an automatic chart has them in PART VOCALS.

Prints  PARTSPLICE {"part": ..., "track": name in <into.mid>, "expert": [gems before, gems after],
                   "changed": false when the part's events come out exactly as <into.mid> already had them}"""
import argparse
import bisect
import json

import mido

TRACKS = {"drums": "PART DRUMS", "guitar": "PART GUITAR", "bass": "PART BASS", "vocals": "PART VOCALS"}
EXPERT = {"drums": range(96, 101)}  # drums Expert 96-100 (100 = the fifth, open kick lane); others 96-99


def tempo_map(mf):
    """[(tick, seconds, tempo)] from every set_tempo of the file."""
    ev = []
    for tr in mf.tracks:
        t = 0
        for m in tr:
            t += m.time
            if m.type == "set_tempo":
                ev.append((t, m.tempo))
    pts = [(0, 0.0, 500000)]
    for tick, tempo in sorted(ev):
        lt, ls, lte = pts[-1]
        if tick == lt:
            pts[-1] = (lt, ls, tempo)
        else:
            pts.append((tick, ls + (tick - lt) * lte / 1e6 / mf.ticks_per_beat, tempo))
    return pts


def to_sec(pts, tpb, tick):
    t, s, te = pts[bisect.bisect_right([p[0] for p in pts], tick) - 1]
    return s + (tick - t) * te / 1e6 / tpb


def to_tick(pts, tpb, sec):
    t, s, te = pts[max(0, bisect.bisect_right([p[1] for p in pts], sec + 1e-9) - 1)]
    return t + (sec - s) * 1e6 * tpb / te


def find(mf, name):
    for i, tr in enumerate(mf.tracks):
        if tr.name.strip().upper() == name:
            return i
    return None


def notes(tr):
    return sum(1 for m in tr if m.type == "note_on" and m.velocity > 0)


def expert(tr, part):
    keep = EXPERT.get(part, range(96, 100))
    return sum(1 for m in tr if m.type == "note_on" and m.velocity > 0 and m.note in keep)


def events(tr, ticks):
    """The track's events (not its name or end), as (tick, event) in a fixed order: two tracks compare equal when
    they hold the same notes, lyrics and other events at the same ticks."""
    out = []
    for m, nt in zip(tr, ticks):
        if m.is_meta and m.type in ("track_name", "end_of_track"):
            continue
        out.append((nt, str(m.copy(time=0))))
    return sorted(out)


def abs_ticks(tr):
    t, out = 0, []
    for m in tr:
        t += m.time
        out.append(t)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("into")
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--part", required=True, choices=list(TRACKS))
    a = ap.parse_args()
    dst, src = mido.MidiFile(a.into), mido.MidiFile(a.src)

    name = TRACKS[a.part]
    si = find(src, name)
    if a.part == "vocals" and (si is None or notes(src.tracks[si]) == 0):
        si = find(src, "PART KEYS")
    if si is None or expert(src.tracks[si], a.part) == 0:
        raise SystemExit(f"the automatic chart has no {a.part} notes (does the song have a {a.part} track to chart from?)")
    di = find(dst, "PART KEYS") if a.part == "vocals" else None
    if di is None:
        di = find(dst, name)
    if di is None:
        raise SystemExit(f"{a.into}: no {name} track")

    sp, dp = tempo_map(src), tempo_map(dst)
    same = sp == dp and src.ticks_per_beat == dst.ticks_per_beat
    ev, t = [], 0
    for k, m in enumerate(src.tracks[si]):
        t += m.time
        if m.is_meta and m.type in ("track_name", "end_of_track"):
            continue
        nt = t if same else int(round(to_tick(dp, dst.ticks_per_beat, to_sec(sp, src.ticks_per_beat, t))))
        ev.append((nt, k, m))
    ev.sort(key=lambda e: (e[0], e[1]))
    old = dst.tracks[di]
    tr = mido.MidiTrack([mido.MetaMessage("track_name", name=old.name, time=0)])
    prev = 0
    for nt, _, m in ev:
        tr.append(m.copy(time=nt - prev))
        prev = nt
    tr.append(mido.MetaMessage("end_of_track", time=0))
    before = expert(old, a.part)
    changed = events(old, abs_ticks(old)) != events(tr, abs_ticks(tr))
    dst.tracks[di] = tr
    dst.save(a.out)
    print("PARTSPLICE " + json.dumps({"part": a.part, "track": old.name, "expert": [before, expert(tr, a.part)],
                                      "same_tempo_map": same, "changed": changed}))


if __name__ == "__main__":
    main()
