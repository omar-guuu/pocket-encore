"""Guitar chart style by genre and tempo (FINDINGS §45), used by autochart.py for PART GUITAR.

    target(genre, bpm) -> {"gpb": gems per beat, "off8": share of gems between the 8ths, "chords": share of chords,
                           "held": share of held gems (sustains)}

Measured on the 98 official Expert guitar charts. As with the drums (drumstyle.py), tempo sets the density (gems
per beat and the share between the 8ths fall with log2 BPM, R^2 0.37 / 0.34); chords and sustains don't depend on
it. The genre shifts the line by the median of its songs' residuals (genres with 5+ official songs; the others take
drumstyle.FALLBACK). Spread within a genre (median distance to the line): gems/beat 0.28, between the 8ths 0.12,
chords 0.11, held 0.035."""
import math
from drumstyle import style_of

BASE = {"gpb": (8.5929, -0.9621), "off8": (2.4243, -0.3154), "chords": (0.1882, 0.0), "held": (0.0496, 0.0)}
OFFSET = {
    "ALTERNATIVE": {"gpb": -0.009, "off8": -0.064, "chords": 0.070, "held": -0.002},
    "METAL": {"gpb": 0.404, "off8": 0.115, "chords": -0.068, "held": -0.016},
    "ROCK": {"gpb": -0.005, "off8": -0.020, "chords": -0.079, "held": 0.007},
    "POP-ROCK": {"gpb": -0.148, "off8": -0.089, "chords": 0.069, "held": 0.017},
    "CLASSIC ROCK": {"gpb": -0.242, "off8": 0.009, "chords": 0.077, "held": 0.051},
    "PUNK": {"gpb": 0.207, "off8": -0.029, "chords": -0.011, "held": -0.013},
    "PROG": {"gpb": -0.241, "off8": -0.080, "chords": -0.016, "held": 0.044},
    "GRUNGE": {"gpb": -0.188, "off8": 0.026, "chords": 0.001, "held": 0.070},
    "NU-METAL": {"gpb": 0.469, "off8": 0.139, "chords": -0.054, "held": -0.024},
}
LIMITS = {"gpb": (1.0, 4.0), "off8": (0.0, 0.6), "chords": (0.03, 0.5), "held": (0.0, 0.2)}


def target(genre, bpm):
    s = style_of(genre)
    lb = math.log2(min(max(float(bpm or 120), 50.0), 260.0))
    out = {}
    for k, (a, b) in BASE.items():
        lo, hi = LIMITS[k]
        out[k] = min(max(a + b * lb + (OFFSET[s][k] if s else 0.0), lo), hi)
    out["style"] = s or "ALL"
    return out
