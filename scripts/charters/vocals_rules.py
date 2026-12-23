"""Vocals, "Rules" chart builder: the standard vocals with the authoring rules' sustains: a syllable is held when its
tail, a 16th before the next gem, is longer than a 16th (autochart.py; tails still end 300 ms before the next gem, as on every official Unplugged vocal chart)."""
LABEL = "Rules"
MIN_SPACING = True  # no two gems closer than a 16th (autochart.sixteenth_spacing)
ABOUT = "The standard vocals, with held notes as the authoring guides say."


def held(ctx):
    return "rules"
