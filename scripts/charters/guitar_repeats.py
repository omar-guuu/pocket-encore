"""Guitar, "Repeats" chart builder: the standard guitar, with the bars that come back (same notes in the same places)
charted the same every time, as the official charts do (charters/repeats.py)."""
from charters import guitar_standard, repeats

LABEL = "Repeats"
ABOUT = "The standard guitar, with a riff that comes back charted the same every time."


def chart(notes, timing, ctx):
    events, groups, changed = repeats.unify("guitar", notes, guitar_standard.chart(notes, timing, ctx), timing)
    print(f"guitar: {changed} bars charted like an earlier pass of the same riff ({groups} repeating riffs)")
    return events
