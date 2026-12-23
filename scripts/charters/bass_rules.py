"""Bass, "Rules" chart builder: the authoring rules (charters/rules.py, work/Rules/General Rules.md): the Planned bass,
repeated lines charted the same (Repeats), bars moved where that keeps the motion, and a note held when its tail, a
16th before the next gem, is longer than a 16th (autochart.py)."""
from charters import bass_planned, repeats, rules

LABEL = "Rules"
MIN_SPACING = True  # no two gems closer than a 16th (autochart.sixteenth_spacing)
ABOUT = "Repeats plus the authoring rules: lanes follow the melody, held notes as the authoring guides say."


def chart(notes, timing, ctx):
    ev, groups, copied = repeats.unify("bass", notes, bass_planned.chart(notes, timing, ctx), timing)
    ev, moved = rules.follow_motion(ev, notes, timing)
    print(f"bass rules: {copied} bars like an earlier pass ({groups} lines), {moved} bars moved for the motion")
    return ev


def held(ctx):
    return "rules"
