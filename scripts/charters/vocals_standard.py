"""Vocals, standard chart builder (Pocket Encore 0.7): FINDINGS §29, §49.

transcribe: syllables from the vocal stem (vocalchart.py): a level rise after a gap or a change in the sound (the
next syllable of a legato line); lanes from each syllable's pitch against the ones around it.
chart_sung: each syllable where it is sung (official vocal gems are not on a grid), one gem per tick.
chart: a MIDI vocal track, lanes following the melody.
held: with a genre, the held share of its official vocal charts (vocalstyle.py)."""
import vocalstyle
from charters.melody import limit_runs, onsets_from_pitched

LABEL = "Standard"
ABOUT = "Catches legato syllables and places each one where it is sung; held notes as in the genre's official vocal charts."


def transcribe(wav, out, ctx):
    import vocalchart  # numpy: only when charting from the stem
    vocalchart.transcribe(wav, out)


def chart(notes, timing, ctx):
    return onsets_from_pitched(notes, timing, chords=False)


def chart_sung(syllables, audio_tick, timing, ctx):
    # snapping to 16ths cost onset F1 .596 -> .550 (79 % of official vocal gems are on no regular subdivision)
    by_tick = {}
    for v in syllables:
        t = int(round(audio_tick(v["t"])))
        d = max(60, int(round(audio_tick(v["t"] + v["d"]))) - t)
        by_tick.setdefault(t, (d, {v["lane"]}))
    return limit_runs([(t, by_tick[t][0], by_tick[t][1]) for t in sorted(by_tick)])


def held(ctx):
    if not ctx.get("genre"):
        return None
    vs = vocalstyle.target(ctx["genre"])
    print(f"vocals style: {vs['style'].lower()} ({ctx['genre']}): {vs['held']:.0%} held notes")
    return vs["held"]
