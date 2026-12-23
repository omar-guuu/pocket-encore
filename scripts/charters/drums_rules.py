"""Drums, "Rules" chart builder: the Repeats drums with the authoring rules' spacing: no two gems closer than a 16th
(autochart.sixteenth_spacing; the one on the stronger beat stays). Official Expert drums do have faster fills (15 % of
their gaps under 120 ms, FINDINGS §41): this is the user's rule, for drums that are easier to read."""
from charters import drums_repeats

LABEL = "Rules"
ABOUT = "The Repeats drums, with no two gems closer than a 16th."
MIN_SPACING = True

chart = drums_repeats.chart
