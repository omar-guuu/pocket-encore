"""Chart bench: the chart builders on the official songs, scored against the official Expert charts.

Needs reaper\\official\\<SONG>\\ made from your own disc (personal use; the folder is git-ignored): <SONG>.mid (the
official chart) and the stems drums.wav, bass_guitar.wav, lead_guitar.wav, fill.wav, vocals.wav. genres.json there
gives each song's genre ({"AFTERLIFE": "METAL", ...}).

  python chartbench.py build OUT [--charters drums=...,vocals=...] [--half 0|1] [--songs A,B] [--jobs 4] [--scripts DIR]
      official stems -> stemchart.py -> charters\\transcribe_vocals.py -> autochart.py, as mksong does: OUT\\<SONG>\\
      chart.mid (and the logs). --scripts runs another copy of the scripts folder (e.g. a frozen one, to compare);
      --reuse DIR keeps DIR's transcription and only charts again (for builders that change only `chart`).
  python chartbench.py score OUT [OTHER] [--half 0|1] [--songs A,B] [--per-song]
      the measures below for OUT, or OUT -> OTHER with the songs that got clearly worse. Saves OUT\\scores.json.

Measures (Expert gems, per song, then the mean over the songs):
  timing     a gem within 50 ms of an official gem, any lane (onset F1)
  layout     drums: lane F1 after renaming our lanes in the way that best fits the song's official chart (one of the
             24 orders). Unplugged's charters choose a layout per song (the kick on lane 2 in most songs, on 3 or 0 in
             others), so the layout is not counted; a sound keeping its own lane, as officially, is.
  moves      guitar, bass, vocals: two official gems in a row that we also have (50 ms): we go the same way between
             them (up, down or the same lane; chords by their middle). Which lanes the melody starts from is free.
             "chance" = the same with the moves picked at random (in our and the official shares of up/down/same).
  same lane  lane F1 with the lanes as they are (the old measure; shown for reference only)
  style      distance to the song's own official chart (mean of |ours - official|): gems a second, chords, held gems,
             a lane repeated, jumps of 2+ lanes (between single gems)
"""
import argparse, itertools, json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OFF = os.path.join(os.path.dirname(HERE), "reaper", "official")
sys.path.insert(0, HERE)
from reduce import Timing, TPB  # noqa: E402

PARTS = ("drums", "guitar", "bass", "vocals")
TRACKS = {"drums": (["PART DRUMS"], 97), "guitar": (["PART GUITAR"], 96), "bass": (["PART BASS"], 96),
          "vocals": (["PART VOCALS", "PART KEYS"], 96)}  # the official charts keep the vocals in PART KEYS
TOL = 0.05
WORSE = 0.03  # a song whose timing or layout/moves drops more than this is listed
PERMS = list(itertools.permutations(range(4)))


def songs(a):
    names = sorted(n for n in os.listdir(OFF) if os.path.isfile(os.path.join(OFF, n, n + ".mid")))
    if a.songs:
        want = {s.strip().upper() for s in a.songs.split(",")}
        names = [n for n in names if n in want]
    if a.half is not None:
        names = names[a.half::2]
    return names


# ---------------------------------------------------------------- build

def build_one(N, out, scripts, charters, genres, reuse=None):
    R, O = os.path.join(OFF, N), os.path.join(out, N)
    os.makedirs(O, exist_ok=True)
    w = lambda k: os.path.join(R, k)
    py, ch = sys.executable, (["--charters", charters] if charters else [])
    def run(name, args):
        r = subprocess.run([py] + args, capture_output=True, text=True)
        with open(os.path.join(O, name + ".log"), "w") as f:
            f.write(r.stdout + r.stderr)
        if r.returncode:
            raise RuntimeError(f"{name} failed (see {os.path.join(O, name + '.log')})")
        return r.stdout
    if reuse:  # the transcription of an earlier build (only the charting runs again)
        for f in ("stems.mid", "stemchart.log", "voc.json", "vocals.log"):
            if f != "vocals.log" or os.path.exists(os.path.join(reuse, N, f)):
                shutil.copyfile(os.path.join(reuse, N, f), os.path.join(O, f))
        o = open(os.path.join(O, "stemchart.log")).read()
    else:
        o = run("stemchart", [os.path.join(scripts, "stemchart.py"), os.path.join(O, "stems.mid"), "--drums", w("drums.wav"),
                              "--bass", w("bass_guitar.wav"), "--guitar", w("lead_guitar.wav"), "--fill", w("fill.wav"),
                              "--report"] + ch)
        run("vocals", [os.path.join(scripts, "charters", "transcribe_vocals.py"), w("vocals.wav"), os.path.join(O, "voc.json")] + ch)
    info = json.loads(o.split("STEMCHART ", 1)[1].splitlines()[0])
    g = genres.get(N)
    run("autochart", [os.path.join(scripts, "autochart.py"), os.path.join(O, "stems.mid"), os.path.join(O, "chart.mid"),
                      "--offset", str(info["offset"]), "--bpm", str(info["bpm"]), "--tempo-map", "--name", N,
                      "--drums", "1", "--guitar", "2", "--bass", "3", "--intro-stems", R,
                      "--vocal-events", os.path.join(O, "voc.json")] + (["--genre", g] if g else []) + ch)


def build(a):
    scripts = os.path.abspath(a.scripts or HERE)
    gp = os.path.join(OFF, "genres.json")
    genres = json.load(open(gp)) if os.path.exists(gp) else {}
    names = songs(a)
    os.makedirs(a.out, exist_ok=True)
    env_node = os.environ.setdefault("PE_NODE", "node")  # Classic vocals run vocalchart.js
    print(f"{len(names)} songs -> {a.out}" + (f", chart builders {a.charters}" if a.charters else "") +
          (f", scripts {scripts}" if a.scripts else ""), flush=True)
    fails = 0
    def one(N):
        try:
            build_one(N, a.out, scripts, a.charters, genres, a.reuse)
            return N, None
        except Exception as e:  # noqa: BLE001 - reported per song
            return N, e
    with ThreadPoolExecutor(a.jobs) as ex:
        for N, e in ex.map(one, names):
            print(f"  {N:20s} {'ok' if e is None else e}", flush=True)
            fails += e is not None
    with open(os.path.join(a.out, "bench.json"), "w") as f:
        json.dump({"charters": a.charters or "", "scripts": scripts, "songs": names, "node": env_node}, f, indent=1)
    return 1 if fails else 0


# ---------------------------------------------------------------- score

def load(path, part):
    """Expert gems of one part: [(tick, length ticks, sorted lanes)], seconds per gem, Timing."""
    import mido
    names, base = TRACKS[part]
    m = mido.MidiFile(path)
    sc = TPB / m.ticks_per_beat
    tempos, sigs, on, ev = [], [], {}, {}
    for tr in m.tracks:
        t = 0
        mine = tr.name in names
        for x in tr:
            t += x.time
            if x.type == "set_tempo":
                tempos.append((int(round(t * sc)), x.tempo))
            elif x.type == "time_signature":
                sigs.append((int(round(t * sc)), x.numerator, x.denominator))
            elif mine and x.type in ("note_on", "note_off") and base <= x.note < base + 4:
                tt = int(round(t * sc))
                if x.type == "note_on" and x.velocity:
                    on[x.note] = tt
                elif x.note in on:
                    s = on.pop(x.note)
                    e = ev.setdefault(s, [0, set()])
                    e[0] = max(e[0], tt - s)
                    e[1].add(x.note - base)
    tm = Timing(tempos, sigs)
    gems = [(t, d, tuple(sorted(l))) for t, (d, l) in sorted(ev.items())]
    return gems, [tm.ms(t) / 1000 for t, _, _ in gems], tm


def match(a, b, tol=TOL):
    """Greedy pairs (i, j) of sorted times a[i] ~ b[j] within tol, each used once."""
    b = np.asarray(b)
    used = np.zeros(len(b), bool)
    pairs = []
    for i, x in enumerate(a):
        j = int(np.searchsorted(b, x - tol))
        while j < len(b) and b[j] <= x + tol:
            if not used[j]:
                used[j] = True
                pairs.append((i, j))
                break
            j += 1
    return pairs


def f1(a, b):
    return 2 * len(match(a, b)) / (len(a) + len(b)) if len(a) and len(b) else 0.0


def style(gems, secs):
    n = len(gems)
    if n < 20:
        return None
    single = [(a[2][0], b[2][0]) for a, b in zip(gems, gems[1:]) if len(a[2]) == 1 and len(b[2]) == 1]
    steps = [abs(y - x) for x, y in single]
    return {"gems/s": n / max(1e-9, secs[-1] - secs[0]), "chords": sum(len(l) > 1 for _, _, l in gems) / n,
            "held": sum(d > 160 for _, d, _ in gems) / n,
            "repeats": sum(s == 0 for s in steps) / max(1, len(steps)),
            "jumps": sum(s >= 2 for s in steps) / max(1, len(steps))}


def score_song(chart, official, part):
    A, At, _ = load(chart, part)
    O, Ot, _ = load(official, part)
    if not A or not O:
        return None
    r = {"timing": f1(At, Ot)}
    lanes = lambda G, T, L: [t for g, t in zip(G, T) if L in g[2]]
    F = [[f1(lanes(A, At, L), lanes(O, Ot, M)) for M in range(4)] for L in range(4)]
    r["same lane"] = float(np.mean([F[L][L] for L in range(4)]))
    if part == "drums":
        best = max(PERMS, key=lambda p: sum(F[L][p[L]] for L in range(4)))
        r["layout"] = float(np.mean([F[L][best[L]] for L in range(4)]))
        r["order"] = "".join(map(str, best))  # our lane L plays as official lane order[L]
    else:
        m = dict(match(Ot, At))
        mid = lambda g: sum(g[2]) / len(g[2])
        sgn = lambda x: (x > 1e-9) - (x < -1e-9)
        pairs = [(sgn(mid(O[i + 1]) - mid(O[i])), sgn(mid(A[m[i + 1]]) - mid(A[m[i]])))
                 for i in range(len(O) - 1) if i in m and i + 1 in m and m[i + 1] > m[i]]
        n = max(1, len(pairs))
        r["moves"] = sum(o == x for o, x in pairs) / n
        # what moves chosen at random (with our and the official shares of up, down, same) would give
        r["chance"] = sum(sum(o == c for o, _ in pairs) * sum(x == c for _, x in pairs) for c in (-1, 0, 1)) / n / n
    sa, so = style(A, At), style(O, Ot)
    if sa and so:
        keys = [k for k in sa if not (part == "drums" and k == "held")]
        r["style"] = {k: abs(sa[k] - so[k]) for k in keys}
        r["ours"], r["official"] = {k: sa[k] for k in keys}, {k: so[k] for k in keys}
    return r


def score_dir(d, names):
    out = {}
    for N in names:
        c = os.path.join(d, N, "chart.mid")
        if not os.path.exists(c):
            continue
        out[N] = {p: score_song(c, os.path.join(OFF, N, N + ".mid"), p) for p in PARTS}
    with open(os.path.join(d, "scores.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out


def main_key(part):
    return "layout" if part == "drums" else "moves"


def summary(S, part, names):
    rows = [S[N][part] for N in names if N in S and S[N][part]]
    if not rows:
        return None
    mean = lambda k: float(np.mean([r[k] for r in rows]))
    st = [r["style"] for r in rows if "style" in r]
    extra = {"chance": mean("chance")} if part != "drums" else {}
    return {"songs": len(rows), "timing": mean("timing"), main_key(part): mean(main_key(part)), **extra,
            "same lane": mean("same lane"), "style": {k: float(np.mean([s[k] for s in st])) for k in st[0]} if st else {}}


def fmt(s, part):
    m = main_key(part)
    ch = f" (chance {s['chance']:.3f})" if "chance" in s else ""
    return (f"timing {s['timing']:.3f}  {m} {s[m]:.3f}{ch}  (same lane {s['same lane']:.3f})  style distance " +
            " ".join(f"{k} {v:.3f}" for k, v in s["style"].items()))


def score(a):
    names = songs(a)
    A = score_dir(a.out, names)
    B = score_dir(a.other, names) if a.other else None
    if B is not None:
        names = [N for N in names if N in A and N in B]
    else:
        names = [N for N in names if N in A]
    print(f"{len(names)} songs" + (f": {a.out} -> {a.other}" if B else f": {a.out}"))
    for p in PARTS:
        sa = summary(A, p, names)
        if not sa:
            continue
        if B is None:
            print(f"{p:7s} {fmt(sa, p)}")
        else:
            sb = summary(B, p, names)
            m = main_key(p)
            ch = f" (chance {sa['chance']:.3f} -> {sb['chance']:.3f})" if "chance" in sa else ""
            print(f"{p:7s} timing {sa['timing']:.3f} -> {sb['timing']:.3f}  {m} {sa[m]:.3f} -> {sb[m]:.3f}{ch}  "
                  f"(same lane {sa['same lane']:.3f} -> {sb['same lane']:.3f})")
            print(f"{'':7s} style distance " + "  ".join(f"{k} {sa['style'][k]:.3f} -> {sb['style'][k]:.3f}" for k in sa["style"]))
            worse = [(N, k, A[N][p][k], B[N][p][k]) for N in names for k in ("timing", m)
                     if A[N][p] and B[N][p] and B[N][p][k] < A[N][p][k] - WORSE]
            for N, k, x, y in worse:
                print(f"{'':9s}worse: {N:20s} {k} {x:.3f} -> {y:.3f}")
        if a.per_song:
            m = main_key(p)
            for N in names:
                r, q = A[N][p], (B[N][p] if B else None)
                if not r:
                    continue
                line = f"{'':4s}{N:20s} timing {r['timing']:.2f}  {m} {r[m]:.2f}  same lane {r['same lane']:.2f}"
                if q:
                    line += f"  ->  timing {q['timing']:.2f}  {m} {q[m]:.2f}  same lane {q['same lane']:.2f}"
                elif p == "drums":
                    line += f"  order {r['order']}"
                print(line)
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("build", "score"):
        s = sub.add_parser(name)
        s.add_argument("out")
        if name == "score":
            s.add_argument("other", nargs="?")
            s.add_argument("--per-song", action="store_true")
        else:
            s.add_argument("--charters", help="chart builder per part, e.g. drums=standard,vocals=classic")
            s.add_argument("--jobs", type=int, default=4)
            s.add_argument("--scripts", help="another scripts folder to run (default: this one)")
            s.add_argument("--reuse", help="an earlier build's folder: keep its transcription, chart again (fast; only "
                                           "for builders that transcribe as that build did)")
        s.add_argument("--half", type=int, choices=(0, 1), help="every other song (0: from the first, 1: from the second)")
        s.add_argument("--songs", help="only these songs, e.g. THEKILL,TOXICITY")
    a = ap.parse_args()
    if not os.path.isdir(OFF):
        sys.exit(f"no official songs in {OFF} (see the top of this file)")
    sys.exit(build(a) if a.cmd == "build" else score(a))


if __name__ == "__main__":
    main()
