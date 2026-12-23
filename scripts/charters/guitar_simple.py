"""Guitar, "Simple" chart builder (chart builders plan step 5): the Rules guitar made easier to read, for busy songs
such as The Kill. Judged by playing, not by the bench.

  rhythm   each bar keeps the guitar's core rhythm: the 16ths of the bar that have a gem in at least CORE of the bars
           with gems around it (WINDOW bars either side); a gem elsewhere stays only on a beat or when it is held. The
           density comes from the song itself, not from its genre (thinning to the genre's density made charts worse).
  chords   only on beats 1 and 3 of the bar (and on held notes); elsewhere a chord plays its lowest gem
  jumps    a move of 2 lanes or more becomes 1 lane the same way (the melody's ups and downs stay); each phrase starts on
           the Rules lane again, so the lanes don't drift to an edge
  thumbs   a fast alternation on one thumb is shared on the two middle lanes (1 2 1 2), not moved two lanes away
Sustains, the 16th spacing and the Rules' motion stay (autochart.py, charters/rules.py).
"""
from charters import guitar_rules
from charters.repeats import bars
from reduce import TPB

LABEL = "Simple"
ABOUT = "The Rules guitar made easier: the song's core rhythm, chords on the strong beats only, small lane moves."
MIN_SPACING = True
SMALL_JUMPS = True  # fast alternations shared on lanes 1-2, not moved 2 lanes away (autochart.spread_hands)
CORE, WINDOW, PHRASE_GAP, HELD = 0.5, 4, 2 * TPB, TPB // 2  # CORE .35 left out 7-30 gems a song, .5 13-88, .65 76-203
STEP = TPB // 4


def _sgn(x):
    return (x > 0) - (x < 0)


def chart(notes, timing, ctx):
    ev = sorted(guitar_rules.chart(notes, timing, ctx), key=lambda e: e[0])
    if not ev:
        return ev
    bl = bars(timing, ev[-1][0] + 1)
    starts = [b[0] for b in bl]
    import bisect
    bar_of = [max(0, bisect.bisect_right(starts, t) - 1) for t, _, _ in ev]
    slot = [round((t - bl[b][0]) / STEP) for (t, _, _), b in zip(ev, bar_of)]
    used = {}
    for b, s in zip(bar_of, slot):
        used.setdefault(b, set()).add(s)

    # rhythm: the bar's core 16ths, from the bars with gems around it
    keep = []
    for (t, d, ls), b, s in zip(ev, bar_of, slot):
        near = [used[k] for k in range(b - WINDOW, b + WINDOW + 1) if k in used]
        share = sum(s in u for u in near) / len(near)
        if share >= CORE or timing.strength(t) >= 3 or d >= HELD:
            keep.append((t, d, set(ls)))
    dropped = len(ev) - len(keep)

    # chords only on beats 1 and 3 (strength 5 and 4) and on held notes
    single = 0
    for i, (t, d, ls) in enumerate(keep):
        if len(ls) > 1 and timing.strength(t) < 4 and d < HELD:
            keep[i] = (t, d, {min(ls)})
            single += 1

    # jumps: at most one lane between single gems, same direction; a phrase starts on the Rules lane
    out, prev_old, prev_new, small = [], None, None, 0
    last_t = None
    for t, d, ls in keep:
        root = min(ls)
        if prev_old is None or t - last_t > PHRASE_GAP:
            new = root
        else:
            step = root - prev_old
            new = prev_new + _sgn(step) * min(abs(step), 1)
            small += abs(step) >= 2
        shift = new - root
        moved = {l + shift for l in ls}
        if min(moved) < 0 or max(moved) > 3:  # the shape doesn't fit there: keep the Rules lanes
            moved, new = set(ls), root
        out.append((t, d, moved))
        prev_old, prev_new, last_t = root, new, t
    print(f"guitar simple: {dropped} gems off the song's core rhythm left out, {single} chords off the strong beats as "
          f"single gems, {small} jumps of 2+ lanes made 1 lane")
    return out


held = guitar_rules.held
