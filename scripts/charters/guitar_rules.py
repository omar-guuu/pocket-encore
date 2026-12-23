"""Guitar, "Rules" chart builder: the authoring rules (charters/rules.py, work/Rules/General Rules.md): lanes planned
to follow the melody (charters/moves.py), repeated riffs charted the same (Repeats), bars moved where that keeps the
motion, noisy stretches as 16th streams, and a note held when its tail, a 16th before the next gem, is longer than a 16th (autochart.py)."""
from charters import guitar_standard, moves, repeats, rules

LABEL = "Rules"
MIN_SPACING = True  # no two gems closer than a 16th (autochart.sixteenth_spacing)
ABOUT = "Repeats plus the authoring rules: lanes follow the melody, noisy stretches as 16th streams, held notes as the authoring guides say."


def chart(notes, timing, ctx):
    ev = moves.relane(guitar_standard.chart(notes, timing, ctx), notes, (2, 7))
    ev, groups, copied = repeats.unify("guitar", notes, ev, timing)
    ev, moved = rules.follow_motion(ev, notes, timing)
    ev, noisy, stream = rules.noise_streams(ev, notes, timing)
    # Not kept from the Expert pruning (ctx["keep"]): full 16ths in all 611 bars the test finds on the 22 official songs
    # cost guitar timing .768 -> .756 and 6 songs; the official guitar is half that dense there (FINDINGS §54). So the
    # stream evens out the rhythm, and at 120+ BPM the pruning (gems >= 125 ms apart) leaves its 8ths.
    print(f"guitar rules: {copied} bars like an earlier pass ({groups} riffs), {moved} bars moved for the motion, "
          f"{noisy} noisy bars as 16th streams")
    return ev


def held(ctx):
    return "rules"
