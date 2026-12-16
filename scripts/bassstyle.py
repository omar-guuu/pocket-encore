"""Bass chart style by genre (FINDINGS §46), used by autochart.py for PART BASS.

    target(genre) -> {"held": share of held gems, "jump2": share of lane changes of 2+ lanes,
                      "steps": (semitones a melody step may span for 1 lane, for 2 lanes)}

Measured on the 98 official Expert bass charts (genres with 5+ songs; the others take drumstyle.FALLBACK). None of
these depends on tempo (R^2 <= 0.03). Official bass has no chords. Metal, punk and pop-rock bass jumps further (51 /
45 / 40 % of the lane changes are 2+ lanes, classic rock 25 %); Classic Rock and Grunge hold the most notes (12-13 %),
metal the fewest (2 %). steps come from what autochart gives on the 22-song bench: steps of a tone / a fifth -> 30 %
jumps of 2+ lanes, a semitone / a fourth -> 40 %.
Also measured, not used: repeated lanes (rock-type bass pumps a root note on one lane, 29-34 % of the lane changes
are repeats; metal, punk, prog 14-16 %). Keeping repeats on their lane by genre cost per-lane F1 on the bench
(.225 -> .219; Monkey Wrench .34 -> .28): whether a part pumps on one lane is the song's own choice."""
from drumstyle import style_of

ALL = {"held": 0.037, "jump2": 0.360}
GENRE = {  # medians of each genre's official bass charts (number of songs)
    "ALTERNATIVE": {"held": 0.044, "jump2": 0.347},   # 24
    "METAL": {"held": 0.024, "jump2": 0.512},         # 13
    "ROCK": {"held": 0.070, "jump2": 0.307},          # 12
    "POP-ROCK": {"held": 0.032, "jump2": 0.401},      # 10
    "CLASSIC ROCK": {"held": 0.125, "jump2": 0.252},  # 9
    "PUNK": {"held": 0.063, "jump2": 0.446},          # 8
    "PROG": {"held": 0.091, "jump2": 0.312},          # 6
    "GRUNGE": {"held": 0.130, "jump2": 0.325},        # 5
    "NU-METAL": {"held": 0.054, "jump2": 0.349},      # 5
}


def target(genre):
    s = style_of(genre)
    out = dict(GENRE.get(s, ALL))
    out["steps"] = (1, 5) if s and out["jump2"] >= 0.35 else (2, 7)  # no genre: autochart's usual steps
    out["style"] = s or "ALL"
    return out
