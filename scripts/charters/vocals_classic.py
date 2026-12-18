"""Vocals, classic chart builder: the vocal charting of Pocket Encore 0.6 and earlier, kept to compare with.

transcribe: syllables from the vocal stem with vocalchart.js (a new syllable where the level rises; legato
syllables whose level never dips are missed).
chart_sung: syllables snapped to the 16th-note grid.
chart: a MIDI vocal track, lanes following the melody (as standard).
held: the usual rule (notes of an 8th or more, at most 30 % of the gems), whatever the genre."""
import os
import subprocess

from charters.melody import limit_runs

LABEL = "Classic"
ABOUT = "The vocal charts of Pocket Encore 0.6: fewer syllables (level rises only), snapped to 16th notes."


def transcribe(wav, out, ctx):
    node = os.environ.get("PE_NODE") or "node"  # mksong.js sets it to the node running the build
    js = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "vocalchart.js")
    r = subprocess.run([node, js, wav, out], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    if r.returncode:
        raise SystemExit(f"vocalchart.js failed: {r.stderr.strip()}")


def chart_sung(syllables, audio_tick, timing, ctx):
    by_tick = {}
    for v in syllables:
        t = int(round(audio_tick(v["t"]) / 120.0)) * 120
        d = max(60, int(round(audio_tick(v["t"] + v["d"]))) - t)
        by_tick.setdefault(t, (d, {v["lane"]}))
    return limit_runs([(t, by_tick[t][0], by_tick[t][1]) for t in sorted(by_tick)])


def held(ctx):
    return None
