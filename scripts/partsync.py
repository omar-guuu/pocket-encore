"""How far each part of a plain MIDI sits from its own stem, once the MIDI is aligned on the drums (align.js).

    python partsync.py <song.mid> <wav dir> --offset 10.583 --bpm 150.15 [--bass 3] [--guitar 2] [--vocals 4]

Prints  PARTSYNC {"bass": -0.011, ...}  = seconds to add to that part's notes (negative: the notes are late), for
autochart.py --shift. A transcription can have its drums on time and its other parts late or early (Push It: bass
16 ms and vocals 30 ms behind their stems; FINDINGS §48). Per part: the note starts (MIDI tick 0 at
--offset, one tempo --bpm) against the attacks of the part's stem (attacks.py); the shift within +-MAX_S that puts
the most notes within TOL_S of an attack, refined to the median distance of those notes. Kept when it is at least
MIN_S and matches clearly more notes than no shift (+GAIN). Otherwise, when the median distance of the notes to their
nearest attack (within MAX_S) points the same way in each quarter of the song, within AGREE_S of the whole song's,
that median is the shift (a distorted guitar's attacks are blurred, so the best shift can wander and gain little
even when a part is steadily late). Otherwise 0: Push It's guitar (best -13 ms, +2 points; quarters +1 / +1 / -15 / -2
ms) stays as it is.
Track numbers as autochart.py ("0,4" = several tracks: all their notes)."""
import argparse, json, os, sys
import numpy as np
import mido
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # mksong runs python -I
import attacks as atk

MAX_S, TOL_S, GAIN, MIN_S, AGREE_S = 0.045, 0.025, 0.03, 0.005, 0.015
STEM = {"bass": "bass_guitar.wav", "guitar": "lead_guitar.wav", "vocals": "vocals.wav"}


def note_starts(m, tracks, offset, beat_s):
    out = set()
    for k in tracks:
        if k >= len(m.tracks):
            continue
        t = 0
        for msg in m.tracks[k]:
            t += msg.time
            if msg.type == "note_on" and msg.velocity:
                out.add(round(offset + t / m.ticks_per_beat * beat_s, 4))
    return np.array(sorted(out))


def nearest(att, x):
    i = np.clip(np.searchsorted(att, x), 1, len(att) - 1)
    a, b = att[i - 1] - x, att[i] - x
    return np.where(np.abs(a) < np.abs(b), a, b)


def shift_of(notes, att):
    """(shift s, share of notes matched at it, share at 0)"""
    if len(notes) < 20 or len(att) < 20:
        return 0.0, 0.0, 0.0
    hit = lambda sh: float(np.mean(np.abs(nearest(att, notes + sh)) < TOL_S))
    grid = np.arange(-MAX_S, MAX_S + 1e-9, 0.0025)
    best = max(grid, key=lambda sh: (hit(sh), -abs(sh)))
    d = nearest(att, notes + best)
    best = float(best + np.median(d[np.abs(d) < TOL_S])) if np.any(np.abs(d) < TOL_S) else float(best)
    best = max(-MAX_S, min(MAX_S, best))
    return best, hit(best), hit(0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("midi"); ap.add_argument("wavs")
    ap.add_argument("--offset", type=float, required=True); ap.add_argument("--bpm", type=float, required=True)
    for p, d in (("bass", "3"), ("guitar", "2"), ("vocals", "4")):
        ap.add_argument(f"--{p}", default=d)
    a = ap.parse_args()
    m = mido.MidiFile(a.midi)
    out = {}
    for part, wav in STEM.items():
        path = os.path.join(a.wavs, wav)
        tracks = [int(x) for x in str(getattr(a, part)).split(",") if x.strip() != ""]
        if not os.path.exists(path) or not tracks:
            continue
        notes = note_starts(m, tracks, a.offset, 60.0 / a.bpm)
        att = np.array([t for t, _ in atk.attacks(path, *atk.BANDS[part])])
        sh, hit, hit0 = shift_of(notes, att)
        med = lambda q: float(np.median(d[np.abs(d) < MAX_S])) if np.any(np.abs(d := nearest(att, q)) < MAX_S) else 0.0
        whole, qs = med(notes), ([med(q) for q in np.array_split(notes, 4)] if len(notes) >= 80 else [])
        steady = bool(qs) and abs(whole) >= MIN_S and all(np.sign(q) == np.sign(whole) and abs(q - whole) <= AGREE_S for q in qs)
        use = sh if abs(sh) >= MIN_S and hit >= hit0 + GAIN else whole if steady else 0.0
        print(f"  {part}: {len(notes)} notes, best shift {sh * 1000:+.0f} ms (notes on an attack {hit:.0%}, at 0 ms {hit0:.0%}); "
              f"median distance {whole * 1000:+.0f} ms (quarters {', '.join(f'{q * 1000:+.0f}' for q in qs)})"
              + (f" -> shifted {use * 1000:+.0f} ms" if use else " -> not shifted"))
        out[part] = round(use, 4)
    print("PARTSYNC " + json.dumps(out))


if __name__ == "__main__":
    main()
