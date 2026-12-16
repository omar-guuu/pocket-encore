"""Vocal chart style by genre (FINDINGS §49), used by autochart.py for PART VOCALS.

    target(genre) -> {"held": share of held vocal gems}

Measured on the 98 official Expert vocal charts (genres with 5+ songs; the others take drumstyle.FALLBACK): how many
vocal gems are held. Rock and Punk sing short (14-15 %), Grunge and Nu-Metal hold (27-30 %); all songs 22 %. Also
measured: gems per second (Punk 2.4, Pop-Rock 2.1 ... Grunge and Prog 1.4; all 1.75), which the transcription doesn't
reach yet, so it is not steered. Official vocal gems sit on the sung syllable, not on a grid (79 % on no regular
subdivision), so autochart places the transcribed syllables where they are sung."""
from drumstyle import style_of

ALL = {"held": 0.216}
GENRE = {  # medians of each genre's official vocal charts
    "ALTERNATIVE": {"held": 0.236}, "METAL": {"held": 0.244}, "ROCK": {"held": 0.141}, "POP-ROCK": {"held": 0.189},
    "CLASSIC ROCK": {"held": 0.187}, "PUNK": {"held": 0.146}, "PROG": {"held": 0.239}, "GRUNGE": {"held": 0.304},
    "NU-METAL": {"held": 0.266},
}


def target(genre):
    s = style_of(genre)
    out = dict(GENRE.get(s, ALL))
    out["style"] = s or "ALL"
    return out
