"""Bass, "Planned" chart builder: the standard bass (same notes, no holes, held notes and lane steps by genre) with
its lanes planned over each phrase, so no move goes against the melody at the edge of the highway (charters/moves.py,
FINDINGS §52)."""
import bassstyle
from charters import bass_standard, moves

LABEL = "Planned"
ABOUT = "The standard bass, with the lanes planned over each phrase: a run up or down never has to turn back at the edge."


def chart(notes, timing, ctx):
    bs = bassstyle.target(ctx["genre"]) if ctx.get("genre") else None
    return moves.relane(bass_standard.chart(notes, timing, ctx), notes, bs["steps"] if bs else (2, 7))
