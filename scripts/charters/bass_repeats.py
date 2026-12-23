"""Bass, "Repeats" chart builder: the Planned bass (lanes planned over each phrase), with the bars that come back
(same notes in the same places) charted the same every time, as the official charts do (charters/repeats.py)."""
from charters import bass_planned, repeats

LABEL = "Repeats"
ABOUT = "The Planned bass, with a bass line that comes back charted the same every time."


def chart(notes, timing, ctx):
    events, groups, changed = repeats.unify("bass", notes, bass_planned.chart(notes, timing, ctx), timing)
    print(f"bass: {changed} bars charted like an earlier pass of the same line ({groups} repeating lines)")
    return events
