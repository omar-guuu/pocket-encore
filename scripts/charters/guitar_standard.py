"""Guitar, standard chart builder (Pocket Encore 0.7): FINDINGS §29-30, §45.

transcribe: notes where the guitar stem attacks or its pitch moves, the fifth added when a power chord is clearly
there (stemchart.pitched_notes).
chart: lanes follow the melody, two-gem chords on accents, the chord and held-note shares of the genre's official
guitar charts (guitarstyle.py); song.json "autochart": { "chords": x } sets the chord share by hand."""
import guitarstyle
from charters.melody import GUITAR_STYLE, onsets_from_pitched

LABEL = "Standard"
ABOUT = "Lanes follow the melody, power chords on the accents; chords and held notes as in the genre's official guitar charts."


def transcribe(wav, grid, ctx):
    import stemchart  # numpy: only when charting from stems
    return stemchart.pitched_notes(wav, grid, 70, 700, (200, 4000), 0.3, chords=True)


def chart(notes, timing, ctx):
    genre, bpm, chords = ctx.get("genre"), ctx.get("bpm"), ctx.get("chords")
    events = onsets_from_pitched(notes, timing, chords=True, target=chords, genre=genre, bpm=bpm)
    tg = guitarstyle.target(genre, bpm)
    ch = "chords as song.json says" if chords is not None else f"aims at {tg['chords']:.0%} chords"
    print(f"guitar style: {tg['style'].lower()} ({genre or 'no genre'}, {bpm:.0f} BPM): {ch}, {tg['held']:.0%} held notes")
    return events


def held(ctx):
    return guitarstyle.target(ctx.get("genre"), ctx.get("bpm"))["held"] if GUITAR_STYLE["held"] else None
