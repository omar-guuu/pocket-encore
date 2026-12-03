"""Song sections suggested from the audio, on the chart's bar lines (the chart editor's sections strip).
Per bar: harmony (12 pitch classes) and sound (log energy in 24 bands) of the mixed tracks, plus each track's level.
Every bar is compared with every other bar; a section starts where the music before and after a bar differ most
(checkerboard novelty, sections at least 4 bars long). Bars where every track is close to silent before and after
the music are marked "-". Sections that sound alike get the same letter (a hint only: the user names them).
    python sections.py <out.json> <downbeats.json> name=track.wav ...
downbeats.json: the chart's bar starts in seconds. Output: {"version": 2, "sections": [{"bar", "bars", "label", "act"}]},
bar = index of the section's first bar in downbeats; act = how much each track plays in it (0 silent, 1 as loud as
it usually gets)."""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stemchart as sc


def cos_ssm(X):
    X = X - X.mean(0); n = np.linalg.norm(X, axis=1, keepdims=True); X = X / np.maximum(n, 1e-9)
    return X @ X.T


def analyze(xs, downs):
    n = min(len(v) for v in xs.values())
    mix = sum(v[:n] for v in xs.values())
    S, f = sc.stft(mix, 4096)
    fps = sc.FPS
    edges = np.geomspace(60, 12000, 25)
    bands = np.stack([S[:, (f >= edges[i]) & (f < edges[i + 1])].sum(1) for i in range(24)], 1)
    midi = 69 + 12 * np.log2(np.maximum(f, 1) / 440)
    chroma = np.zeros((len(S), 12))
    for pc in range(12):
        sel = (f >= 55) & (f < 2000) & (np.round(midi) % 12 == pc)
        chroma[:, pc] = S[:, sel].sum(1)
    levels = [np.sqrt(np.convolve(v[:n] ** 2, np.ones(sc.HOP) / sc.HOP, "same")[::sc.HOP][:len(S)]) for v in xs.values()]
    downs = [d for d in downs if d * fps < len(S) - 1]
    B = []
    for a, b in zip(downs, downs[1:]):
        i, j = int(a * fps), max(int(a * fps) + 1, int(b * fps))
        c = chroma[i:j].mean(0); c = c / (np.linalg.norm(c) or 1)
        tb = np.log1p(bands[i:j].mean(0) * 100)
        lv = [float(np.log1p(l[i:j].mean() * 1000)) for l in levels]
        B.append((c, tb, lv, [float(l[i:j].mean()) for l in levels]))
    N = len(B)
    if N < 12: return []
    C = np.array([x[0] for x in B]); T = np.array([x[1] for x in B]); L = np.array([x[2] for x in B])
    SSM = 0.4 * cos_ssm(C) + 0.4 * cos_ssm(T) + 0.2 * cos_ssm(L)
    k = 4; nov = np.zeros(N)
    for i in range(k, N - k + 1):
        nov[i] = SSM[i - k:i, i - k:i].mean() + SSM[i:i + k, i:i + k].mean() - 2 * SSM[i - k:i, i:i + k].mean()
    nov = np.maximum(nov, 0)
    thr = nov.mean() + 0.5 * nov.std()
    cands = sorted([i for i in range(1, N) if nov[i] >= thr and nov[i] == nov[max(0, i - 2):i + 3].max()], key=lambda i: -nov[i])
    bounds = []
    for i in cands:
        if all(abs(i - j) >= 4 for j in bounds): bounds.append(i)
    loud = L.max(1)
    quiet = loud < 0.05 * loud.max()  # every track close to silent
    first = next((i for i in range(N) if not quiet[i]), 0); last = max((i for i in range(N) if not quiet[i]), default=N - 1)
    bounds = sorted(set([0, first, last + 1, N] + [b for b in bounds if first + 2 <= b <= last - 1]))
    segs = [(a, b) for a, b in zip(bounds, bounds[1:]) if b > a]

    def sim(s, t):  # bar by bar (chorus 1 bar 1 with chorus 2 bar 1, ...), a longer one may hold the shorter one
        la, lb = s[1] - s[0], t[1] - t[0]; m = min(la, lb)
        best = -1
        for off in range(0, max(la, lb) - m + 1, 2):
            a0, b0 = (s[0] + off, t[0]) if la > lb else (s[0], t[0] + off)
            best = max(best, float(np.mean([SSM[a0 + i, b0 + i] for i in range(m)])) * (0.85 + 0.15 * m / max(la, lb)))
        return best
    labels = [None] * len(segs); nxt = 0; letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    music = [i for i, (a, b) in enumerate(segs) if not all(quiet[a:b])]
    sims = [sim(segs[i], segs[j]) for i in music for j in music if i < j]
    lthr = float(np.percentile(sims, 70)) if sims else 1
    for i in music:
        if labels[i] is not None: continue
        labels[i] = letters[min(nxt, 25)]; nxt += 1
        for j in music:
            if j > i and labels[j] is None and sim(segs[i], segs[j]) >= lthr: labels[j] = labels[i]
    # how much each track plays in each section: its mean level / the track's 90th percentile bar (1 = as loud as
    # it usually gets, 0 = silent), for guessing Intro / Solo / Outro
    R = np.array([x[3] for x in B]); names = list(xs.keys())
    ref = np.maximum(np.percentile(R[first:last + 1], 90, axis=0), 1e-9)
    act = lambda a, b: {names[k]: round(float(min(2, R[a:b, k].mean() / ref[k])), 2) for k in range(len(names))}
    return [{"bar": a, "bars": b - a, "label": lab or "-", "act": act(a, b)} for (a, b), lab in zip(segs, labels)]


if __name__ == "__main__":
    out, downs_file = sys.argv[1], sys.argv[2]
    downs = json.load(open(downs_file))
    xs = {}
    for arg in sys.argv[3:]:
        name, wav = arg.split("=", 1)
        try: xs[name] = sc.read_wav(wav)
        except Exception as e: print(f"skipped {name}: {e}", file=sys.stderr)
    if not xs: sys.exit("no tracks to read")
    json.dump({"version": 2, "sections": analyze(xs, downs)}, open(out, "w"))
