"""Bass, standard chart builder (Pocket Encore 0.7): FINDINGS §29, §46-47.

transcribe: one voice (YIN pitch); a new note on an attack or a pitch change; a note whose pitch can't be read keeps
its place, and a beat without a note while the bass still sounds takes the next softer attack: no holes
(stemchart.pitched_notes with fill).
chart: lanes follow the melody, no chords; with a genre, held notes and lane jumps as in its official bass charts
(bassstyle.py)."""
import bassstyle
from charters.melody import onsets_from_pitched

LABEL = "Standard"
ABOUT = "No holes while the bass sounds; lanes follow the melody; held notes and jumps as in the genre's official bass charts."


def transcribe(wav, grid, ctx):
    import stemchart  # numpy: only when charting from stems
    return stemchart.pitched_notes(wav, grid, 35, 300, (40, 1000), 0.2, mono=True, fill=True, beat_steps=ctx["sub"])


def chart(notes, timing, ctx):
    genre = ctx.get("genre")
    bs = bassstyle.target(genre) if genre else None
    events = onsets_from_pitched(notes, timing, chords=False, steps=bs["steps"] if bs else None)
    if bs:
        print(f"bass style: {bs['style'].lower()} ({genre}): {'bigger' if bs['steps'] == (1, 5) else 'usual'} lane jumps, "
              f"{bs['held']:.0%} held notes")
    return events


def held(ctx):
    return bassstyle.target(ctx["genre"])["held"] if ctx.get("genre") else None
