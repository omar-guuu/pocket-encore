"""Drums, "Repeats" chart builder: the standard drums, with the bars that come back (same sounds in the same places)
charted the same every time, as the official charts do (charters/repeats.py)."""
from charters import drums_standard, repeats

LABEL = "Repeats"
ABOUT = "The standard drums, with a groove that comes back charted the same every time."


def chart(notes, timing, ctx):
    events, groups, changed = repeats.unify("drums", notes, drums_standard.chart(notes, timing, ctx), timing)
    print(f"drums: {changed} bars charted like an earlier pass of the same groove ({groups} repeating grooves)")
    return events
