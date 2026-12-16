"""Drum hits from a drum stem, on the chart's grid (FINDINGS §41). Used by stemchart.py.

    hits = detect(x, grid)        x: mono 44.1 kHz samples, grid: times (s) of the 16ths (or 32nds)
    -> {grid index: set of "K" (kick), "K!" (strong kick), "K?" (maybe a kick), "S" (snare), "S!" (strong snare),
        "C" (hi-hat/ride), "X" (crash)}
    notes(hits) -> [(grid index, GM note, velocity)]: kick 36 (velocity 110 strong, 80, 30 = maybe), snare 38
                   (110 strong, 80), hi-hat 42, crash 49

Onsets are the peaks of the spectral flux (a 20 ms rise of the log spectrum; bins more than 30 dB under the band's
loud level count as silence, so a decaying kick does not flicker into new onsets) in three ranges: kick 40-140 Hz,
snare body 180-1300 Hz, cymbals 5-16 kHz. Each range is scaled by the 90th percentile of its own peaks, so a quiet
kit or a loud AI-separated hi-hat is judged against itself. An onset snaps to the nearest grid point (within 45 ms)
and is classified from the three ranges around it (+-20 ms):
  snare      = snare range >= 0.35, >= the kick range, and >= 0.7 x the cymbal range (a hi-hat alone has little body,
               a snare with a hi-hat on top still counts); strong from 0.8
  kick       = kick range >= 0.35 and above the snare range (or both very strong: a kick and a snare); strong from 1.0
  maybe kick = kick range >= 0.35 and >= 0.7 x the snare range: a kick under a crash or a snare, which autochart
               charts on beats 1 and 3 only
  cymbal     = cymbal range >= 0.2; a crash when it is strong and its highs still ring 0.25 s later
Tuned on the stems of the 22 official songs against their Expert charts (snare and kick told apart 77-80 % of the
time; the official lanes are the charter's choice, so 100 % is not reachable)."""
import numpy as np

SR, HOP, N = 44100, 441, 2048
FPS = SR / HOP
EDGES = np.geomspace(30, 16000, 33)
CENTRES = (EDGES[:-1] * EDGES[1:]) ** 0.5
KICK, BODY, CYM = (40, 140), (180, 1300), (5000, 16000)
FLOOR_DB, LAG = 30, 2          # silence floor under the band's loud level; flux step in frames (20 ms)
ONSET, T_KICK, T_SNARE, T_CYM = 0.30, 0.35, 0.35, 0.20
SNARE_VS_CYM, BOTH, STRONG, MAYBE = 0.7, 1.5, 1.0, 0.7
STRONG_SNARE = 0.8   # a snare between the 8ths outside a fill is kept only from here (a steady shaker is not)
SNAP, PEAK_W, CLASS_W = 0.045, 3, 2   # s; frames either side for a peak; frames either side for the class


def bands(x):
    """Power in 32 log-spaced bands (30 Hz-16 kHz), 10 ms frames."""
    xp = np.pad(np.asarray(x, np.float32), (N // 2, N))
    nf = (len(xp) - N) // HOP + 1
    win = np.hanning(N).astype(np.float32)
    f = np.fft.rfftfreq(N, 1 / SR)
    idx = [(f >= lo) & (f < hi) for lo, hi in zip(EDGES, EDGES[1:])]
    out = np.empty((nf, len(idx)), np.float32)
    for a in range(0, nf, 2000):
        b = min(nf, a + 2000)
        fr = np.lib.stride_tricks.sliding_window_view(xp, N)[a * HOP:(b - 1) * HOP + 1:HOP]
        P = np.abs(np.fft.rfft(fr * win, axis=1)) ** 2
        out[a:b] = np.stack([P[:, s].sum(1) for s in idx], 1)
    return out


def _local_max(v, w):
    p = np.pad(v, w, mode="edge")
    return v >= np.lib.stride_tricks.sliding_window_view(p, 2 * w + 1).max(1)


def detect(x, grid, P=None):
    P = bands(x) if P is None else P
    L = np.log(np.maximum(P, np.percentile(P, 99, axis=0) * 10 ** (-FLOOR_DB / 10)) + 1e-12)
    Fx = np.maximum(0, L - np.vstack([L[:1].repeat(LAG, 0), L[:-LAG]]))
    sel = lambda r: (CENTRES >= r[0]) & (CENTRES < r[1])
    k, s, c = (Fx[:, sel(r)].sum(1) for r in (KICK, BODY, CYM))
    lev = P.sum(1)
    active = lev > 1e-4 * lev.max()
    hi = P[:, CENTRES >= 6000].sum(1)

    def scaled(v):
        pk = v[_local_max(v, PEAK_W) & active & (v > 0)]
        return v / (np.percentile(pk, 90) + 1e-9) if len(pk) else v
    kn, sn, cn = scaled(k), scaled(s), scaled(c)
    o = np.maximum.reduce([kn, sn, cn])
    grid = np.asarray(grid)
    best = {}
    for fr in np.where(_local_max(o, PEAK_W) & (o >= ONSET) & active)[0]:
        t = fr / FPS
        j = int(np.searchsorted(grid, t))
        j = min((x for x in (j - 1, j) if 0 <= x < len(grid)), key=lambda x: abs(grid[x] - t), default=None)
        if j is None or abs(grid[j] - t) > SNAP:
            continue
        a, b = max(0, fr - CLASS_W), fr + CLASS_W + 1
        K, S, C = kn[a:b].max(), sn[a:b].max(), cn[a:b].max()
        body = S >= K
        h = set()
        if S >= T_SNARE and S >= SNARE_VS_CYM * C and (body or S >= BOTH):
            h.add("S")
            if S >= STRONG_SNARE:
                h.add("S!")
        if K >= T_KICK and (not body or K >= BOTH):
            h.add("K")
            if K >= STRONG:
                h.add("K!")
        if K >= T_KICK and K >= MAYBE * S:
            h.add("K?")
        if C >= T_CYM:
            ring = hi[min(fr + 25, len(hi) - 1)] / (hi[min(fr + 2, len(hi) - 1)] + 1e-12)
            h.add("X" if ring > 0.6 and C >= 0.8 else "C")
        if h and (j not in best or o[fr] > best[j][0]):
            best[j] = (o[fr], h)
    return {j: h for j, (_, h) in sorted(best.items())}


def notes(hits):
    """GM notes for stems.mid; the kick's velocity tells autochart how sure the kick is."""
    out = []
    for j, h in hits.items():
        if "K" in h:
            out.append((j, 36, 110 if "K!" in h else 80))
        elif "K?" in h:
            out.append((j, 36, 30))
        if "S" in h:
            out.append((j, 38, 110 if "S!" in h else 80))
        if "X" in h:
            out.append((j, 49, 110))
        elif "C" in h:
            out.append((j, 42, 90))
    return out
