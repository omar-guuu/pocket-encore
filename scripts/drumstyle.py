"""Drum chart style by genre and tempo (FINDINGS §44), used by autochart.onsets_from_drums.

    target(genre, bpm) -> {"gpb": gems per beat, "off8": share of gems between the 8ths, "chords": share of 2-gem chords}

Measured on the 98 official Expert drum charts (41 disc + 57 DLC). Tempo sets most of it: slower songs chart more
16ths (gems per beat and the share between the 8ths fall with log2 BPM; chords don't depend on tempo). The genre
shifts that baseline by the median of its songs' residuals; only genres with 5 or more official songs have their
own offsets, the others borrow the closest one (FALLBACK). Within a genre the songs still spread widely (median
distance to the line: gems/beat 0.33, between the 8ths 0.08, chords 0.11): that is the charter's taste and what the
drummer plays, so a target is where a chart leans, never a reason to invent notes.

The beat is the time signature's beat (a dotted quarter in 6/8, 9/8, 12/8); bpm is the quarter-note tempo, as in
the official charts' tempo maps (median of the song)."""
import math

# per measure: value = a + b * log2(quarter-note BPM) + genre offset
BASE = {"gpb": (11.6607, -1.3544), "off8": (2.1287, -0.2769), "chords": (0.208, 0.0)}
OFFSET = {  # median residual of each genre's official songs (number of songs)
    "ALTERNATIVE": {"gpb": -0.121, "off8": -0.011, "chords": 0.002},   # 24
    "METAL": {"gpb": 0.248, "off8": 0.062, "chords": -0.002},          # 13
    "ROCK": {"gpb": 0.005, "off8": -0.007, "chords": -0.092},          # 12
    "POP-ROCK": {"gpb": -0.221, "off8": -0.093, "chords": -0.017},     # 10
    "CLASSIC ROCK": {"gpb": -0.108, "off8": -0.025, "chords": 0.121},  # 9
    "PUNK": {"gpb": 0.159, "off8": 0.028, "chords": -0.008},           # 8
    "PROG": {"gpb": -0.141, "off8": -0.012, "chords": 0.032},          # 6
    "GRUNGE": {"gpb": -0.096, "off8": 0.0, "chords": 0.013},           # 5
    "NU-METAL": {"gpb": 0.394, "off8": 0.088, "chords": -0.038},       # 5
}
# genres with fewer than 5 official songs (or none) take the style of the closest one
FALLBACK = {"GLAM": "CLASSIC ROCK", "SOUTHERN ROCK": "CLASSIC ROCK", "BLUES": "CLASSIC ROCK", "COUNTRY": "CLASSIC ROCK",
            "INDIE ROCK": "ALTERNATIVE", "EMO": "ALTERNATIVE", "FUSION": "PROG", "JAZZ": "PROG",
            "NOVELTY": "POP-ROCK", "URBAN": "POP-ROCK"}
LIMITS = {"gpb": (1.2, 4.0), "off8": (0.0, 0.6), "chords": (0.03, 0.5)}


def style_of(genre):
    """The genre whose offsets a song uses (None: the plain tempo baseline)."""
    g = str(genre or "").strip().upper()
    g = FALLBACK.get(g, g)
    return g if g in OFFSET else None


def target(genre, bpm):
    s = style_of(genre)
    lb = math.log2(min(max(float(bpm or 120), 50.0), 260.0))
    out = {}
    for k, (a, b) in BASE.items():
        v = a + b * lb + (OFFSET[s][k] if s else 0.0)
        lo, hi = LIMITS[k]
        out[k] = min(max(v, lo), hi)
    out["style"] = s or "ALL"
    return out
