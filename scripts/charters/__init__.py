"""Chart builders: one module per instrument, chosen in Pocket Encore's Settings (settings.json "charters").

A module is a file here named <part>_<name>.py (part: drums, guitar, bass, vocals), for example drums_standard.py. It
starts with a docstring and two lines the app reads for its Settings menu:

    LABEL = "Standard"                       the name in the menu
    ABOUT = "What it does, in one sentence."  shown under the menu

and has these functions (a missing one is taken from the part's standard module, so a new module can change only
the transcription or only the charting):

  drums, guitar, bass
    transcribe(wav, grid, ctx) -> [(time s, length s, [note, or (note, velocity)])]
        notes heard in the part's stem (charting from stems, stemchart.py). wav: numpy samples (44.1 kHz mono);
        grid: the times (s) notes may sit on (16ths of the detected beats; ctx["sub"] of them per beat).
        Drums give GM drum notes (36 kick, 38 snare, 42 hi-hat, 49 crash).
    chart(notes, timing, ctx) -> [(tick, length ticks, {lanes 0-3})]
        the Expert gems from the part's notes (a song's MIDI, or the transcription above): notes are
        [(tick, length, note, velocity)] at 480 ticks per beat; timing: reduce.Timing (beats, bars, strength).
    held(ctx) -> share of the Expert gems to hold (0-1), None for the usual rule (autochart.SUS), or "rules" for the
        authoring rules (autochart.rules_tail)
    MIN_SPACING = True (optional): no two Expert gems closer than a 16th (autochart.sixteenth_spacing)
    SMALL_JUMPS = True (optional): fast one-thumb alternations go to the middle lanes (autochart.spread_hands)
    chart may set ctx["keep"][part] = {ticks}: Expert gems reduce.py's pruning keeps however close they are
  vocals
    transcribe(wav_path, out_json, ctx)   writes {"notes": [{"t": s, "d": s, "lane": 0-3}]} from the vocal stem
    chart(notes, timing, ctx)             gems from a MIDI vocal track, as above
    chart_sung(syllables, audio_tick, timing, ctx)   gems from transcribe's syllables; audio_tick(s) -> tick
    held(ctx)

ctx: {"genre": song.json genre or None, "bpm": median tempo, "from_stems": True when the notes come from
stemchart.py, "chords": song.json autochart.chords or None, "sub": grid steps per beat}.
Shared by every module, outside them: tempo and time signature (beats.py), lining up a MIDI (align.js, partsync.py),
the intro before a MIDI starts, thumbs for fast runs (autochart.spread_hands), Hard/Medium/Easy (reduce.py),
overdrive, solos and held-note tails (autochart.py)."""
import importlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))  # the scripts folder (mksong runs python -I)
PARTS = ("drums", "guitar", "bass", "vocals")
DEFAULT = "standard"
FUNCS = {"drums": ("transcribe", "chart", "held"), "guitar": ("transcribe", "chart", "held"),
         "bass": ("transcribe", "chart", "held"), "vocals": ("transcribe", "chart", "chart_sung", "held")}


def available(part):
    """Module names for a part, standard first."""
    names = sorted(f[len(part) + 1:-3] for f in os.listdir(HERE) if f.startswith(part + "_") and f.endswith(".py"))
    return sorted(names, key=lambda n: n != DEFAULT)


class Charter:
    def __init__(self, part, name):
        self.part, self.name = part, name
        mod = importlib.import_module(f"charters.{part}_{name}")
        base = mod if name == DEFAULT else importlib.import_module(f"charters.{part}_{DEFAULT}")
        self.label = getattr(mod, "LABEL", name)
        self.min_spacing = getattr(mod, "MIN_SPACING", None)  # True: no two Expert gems closer than a 16th
        self.small_jumps = getattr(mod, "SMALL_JUMPS", None)  # True: fast alternations shared on the middle lanes
        for f in FUNCS[part]:
            setattr(self, f, getattr(mod, f, None) or getattr(base, f))


def load(part, name=None):
    """The chosen module of a part; an unknown name falls back to the standard one (with a warning)."""
    name = name or DEFAULT
    if name not in available(part):
        print(f"{part}: no chart builder \"{name}\" (scripts/charters/{part}_{name}.py); using {DEFAULT}")
        name = DEFAULT
    return Charter(part, name)


def parse(spec):
    """"drums=standard,vocals=classic" -> {part: name}; parts not given are standard."""
    out = {p: DEFAULT for p in PARTS}
    for item in (spec or "").split(","):
        if "=" in item:
            k, v = (x.strip() for x in item.split("=", 1))
            if k not in PARTS:
                raise SystemExit(f"--charters {spec}: part must be one of {', '.join(PARTS)}")
            out[k] = v or DEFAULT
    return out


def load_all(spec):
    return {p: load(p, n) for p, n in parse(spec).items()}
