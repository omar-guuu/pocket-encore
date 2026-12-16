"""Tempo and time signature of a song, from its stems: every beat's time and where each bar starts.

    python beats.py <out.json> drums=drums.wav [bass=bass.wav] [guitar=guitar.wav] [--report]

Output: {"version": 1, "beats": [s, ...], "bars": [[beat index, beats in the bar], ...], "bpm": median,
        "split": 4 or 3 (each beat split in 4 or, in a triplet feel, in 3)}.
Used by stemchart.py, which writes it into the chart as tempo changes (one per bar) and time signature changes.

How (FINDINGS §40):
1. Onset strength at 100 frames/s: the drum stem's attacks (three bands), plus the bass's and the guitar's.
2. The beat level. Autocorrelation gives the pulse but not which multiple of it is the beat (half and double
   tempo fit the same hits). The official charts count the beat that the snare backbeat alternates with (kick on
   1 and 3, snare on 2 and 4), so each candidate level is tracked and the one where kick and snare alternate
   from beat to beat wins. Without that cue, the level nearest 120 BPM.
3. Beats: dynamic programming over the onset strength (Ellis 2007), with the beat length free to follow the
   local tempo (tempogram path, Viterbi): live bands speed up and slow down.
4. Feel: when the drums hit on the thirds of the beat far more than on its quarters, the beat splits in 3 (6/8,
   12/8, triplet shuffles) if the snare stays on the beats; if the snare is on the thirds instead, the beat found is
   1.5 real beats (the real 8ths fall on its thirds) and the song is tracked again at 1.5x the tempo.
5. Bars: a bar starts where the kick, the bass and a cymbal crash hit and the harmony changes; dynamic
   programming over bar lengths of 2-7 beats, 4 preferred, changing the time signature only with good reason.
"""
import json, sys
import numpy as np

SR, HOP, N = 44100, 441, 2048
FPS = SR / HOP


def read_wav(path):
    import wave
    with wave.open(path, "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw != 2 or sr != SR:
        raise SystemExit(f"{path}: expected 16-bit 44.1 kHz")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    return x.reshape(-1, ch).mean(1) if ch > 1 else x


def spec(x, n=N):
    """Magnitude spectrogram (frames x bins, float32), computed in chunks to keep memory low."""
    xp = np.pad(x, (n // 2, n)).astype(np.float32)
    nf = (len(xp) - n) // HOP + 1
    win = np.hanning(n).astype(np.float32)
    out = np.empty((nf, n // 2 + 1), np.float32)
    for a in range(0, nf, 2000):
        b = min(nf, a + 2000)
        fr = np.lib.stride_tricks.sliding_window_view(xp, n)[a * HOP:(b - 1) * HOP + 1:HOP]
        out[a:b] = np.abs(np.fft.rfft(fr * win, axis=1))
    return out, np.fft.rfftfreq(n, 1 / SR)


def flux(S, f, lo, hi, floor_db=60):
    B = S[:, (f >= lo) & (f < hi)]
    L = np.log(np.maximum(B, B.max() * 10 ** (-floor_db / 20) + 1e-9))
    return np.maximum(0, np.diff(L, axis=0, prepend=L[:1])).sum(1)


def norm(v, cap=None):
    """Onset curve with its local average (1 s) removed, scaled by its 95th percentile (and capped at `cap`)."""
    k = int(FPS)
    v = v - np.convolve(v, np.ones(k) / k, "same")
    v = np.maximum(v, 0)
    p = np.percentile(v, 95)
    return (np.minimum(v / p, cap) if cap else v / p) if p > 0 else v


def at(env, t, w=0.04):
    a, b = max(0, int(round((t - w) * FPS))), int(round((t + w) * FPS)) + 1
    return float(env[a:b].max()) if a < len(env) and b > a else 0.0


def acf(o, lo_bpm=50, hi_bpm=240):
    o = o - o.mean()
    lags = np.arange(int(60 / hi_bpm * FPS), int(60 / lo_bpm * FPS) + 1)
    return lags, np.array([np.dot(o[:-l], o[l:]) for l in lags]) / np.dot(o, o)


def tempo_path(o, period, spread=1.25, win=8.0, hop=0.5):
    """Local beat length (frames) every frame: windowed autocorrelation restricted to period/spread..period*spread,
    then the smoothest strong path through it (Viterbi)."""
    lags = np.arange(int(period / spread), int(period * spread) + 1)
    w, h = int(win * FPS), int(hop * FPS)
    starts = list(range(0, max(1, len(o) - w), h))
    T = np.zeros((len(starts), len(lags)))
    for i, s in enumerate(starts):
        seg = o[s:s + w] - o[s:s + w].mean()
        e = np.dot(seg, seg) or 1
        T[i] = [np.dot(seg[:-l], seg[l:]) / e for l in lags]
        # a beat length also gets credit from twice that length (the bar pulse), which steadies quiet stretches
        T[i] += 0.5 * np.array([np.dot(seg[:-2 * l], seg[2 * l:]) / e if 2 * l < len(seg) else 0 for l in lags])
    logl = np.log(lags)
    jump = 80.0 * (logl[:, None] - logl[None, :]) ** 2  # cost of a tempo change between windows
    D, back = T[0].copy(), []
    for i in range(1, len(starts)):
        c = D[None, :] - jump
        j = c.argmax(1); back.append(j)
        D = c[np.arange(len(lags)), j] + T[i]
    path = [int(D.argmax())]
    for j in reversed(back): path.append(int(j[path[-1]]))
    path = lags[np.array(path[::-1])].astype(float)
    centers = np.array(starts) + w / 2
    return np.interp(np.arange(len(o)), centers, path)


def track(o, P, tight=80.0):
    """Beats (frames) by dynamic programming: each beat adds its onset strength, and a beat length that differs
    from the local one (P[frame]) costs tight x log(ratio)^2."""
    n = len(o); score = o.astype(float).copy(); prev = -np.ones(n, int)
    for t in range(n):
        p = P[t]
        a, b = int(t - 1.5 * p), int(t - 0.66 * p)
        if b <= 0: continue
        a = max(0, a)
        tau = t - np.arange(a, b)
        c = score[a:b] - tight * np.log(tau / p) ** 2
        k = int(c.argmax())
        score[t] += c[k]; prev[t] = a + k  # always linked: through quiet stretches the beat keeps its length
    # end: the best-scoring frame in the last beat length
    last = n - int(P[-1]) - 1
    t = last + int(score[last:].argmax()) if last > 0 else int(score.argmax())
    beats = [t]
    while prev[beats[-1]] >= 0: beats.append(prev[beats[-1]])
    return np.array(beats[::-1])


def on_the_kick(bt, kick, ratio=2.0):
    """Beats on the "and": in ska and country two-beat songs the guitar chops and the snare all fall between the
    kicks and can pull the beats there. When the kick is much stronger halfway between the beats than on them,
    every beat moves by half a beat (official charts never put the kick mostly off the beat: <= 1.4x)."""
    if len(bt) < 8: return bt
    mids = (bt[:-1] + bt[1:]) // 2
    kon = np.mean([at(kick, t / FPS, 0.03) for t in bt]); kmid = np.mean([at(kick, t / FPS, 0.03) for t in mids])
    if kmid <= ratio * kon: return bt
    return np.concatenate([[max(0, bt[0] - (bt[1] - bt[0]) // 2)], mids])


def level_score(beats_s, kick, snare):
    """How well this beat level matches the backbeat: kick and snare alternate from beat to beat (kick 1/3, snare
    2/4). Negative lag-1 correlation of (snare - kick) per beat."""
    k = np.array([at(kick, t) for t in beats_s]); s = np.array([at(snare, t) for t in beats_s])
    if len(k) < 16 or k.std() == 0 or s.std() == 0: return 0.0
    x = s / s.mean() - k / k.mean()
    x = x - x.mean()
    return float(-np.dot(x[:-1], x[1:]) / (np.dot(x, x) or 1))


def beat_chroma(S, f, beats_s):
    """Chroma (12 pitch classes, 55 Hz-2 kHz) of each beat's span."""
    midi = 69 + 12 * np.log2(np.maximum(f, 1) / 440)
    sel = (f >= 55) & (f < 2000)
    pcs = (np.round(midi[sel]) % 12).astype(int)
    Ssel = S[:, sel]
    C = np.stack([Ssel[:, pcs == pc].sum(1) for pc in range(12)], 1)
    fr = [int(t * FPS) for t in beats_s] + [len(S) - 1]
    return np.array([C[min(a, len(C) - 1):max(a + 1, b)].mean(0) for a, b in zip(fr, fr[1:])])


def harmony_change(Cb, k):
    """At each beat: 1 - cosine between the chroma of the k beats before and the k beats after. With k = a bar,
    this peaks where chords change on the bar line and stays low half a bar off (both windows then hold two
    chords)."""
    n = len(Cb); out = np.zeros(n)
    cs = np.vstack([np.zeros(12), np.cumsum(Cb, 0)])
    for b in range(1, n):
        a = cs[b] - cs[max(0, b - k)]; c = cs[min(n, b + k)] - cs[b]
        na, nc = np.linalg.norm(a), np.linalg.norm(c)
        out[b] = 1 - float(np.dot(a, c) / (na * nc)) if na > 0 and nc > 0 else 0.0
    return out


def z(v):
    v = np.asarray(v, float); s = v.std()
    return (v - v.mean()) / s if s > 0 else v * 0


PEN = {2: 2.5, 3: 1.5, 4: 0.0, 5: 2.5, 6: 2.0, 7: 3.0}  # cost of a bar of other than 4 beats


def bars_of(D, Sn=None, pen=PEN, change=1.5, tmpl=0.25):
    """Bar starts by dynamic programming over the beats: each bar scores its first beat's D minus the cost of its
    length (4 beats free) and of a change of length; a 4-beat bar also scores its backbeat (snare on its 2nd and 4th
    beats, not on its 1st and 3rd). Beats before the first bar start are a pickup. Returns [(beat index, beats)]."""
    n = len(D); NEG = -1e18
    L = sorted(pen)
    Sn = np.zeros(n) if Sn is None else np.asarray(Sn, float)
    sp = np.concatenate([Sn, np.zeros(8)])
    f = np.full((n + 8, len(L)), NEG); nxt = np.full((n + 8, len(L)), -1, int)
    for b in range(n - 1, -1, -1):
        for j, l in enumerate(L):
            base = D[b] - pen[l]
            if l == 4: base += tmpl * (sp[b + 1] + sp[b + 3] - sp[b] - sp[b + 2]) / 2
            if b + l >= n:
                f[b, j] = base; continue
            cont = [f[b + l, j2] - (0 if j2 == j else change) for j2 in range(len(L))]
            k = int(np.argmax(cont))
            f[b, j] = base + cont[k]; nxt[b, j] = k
    b0, j0 = max(((b, j) for b in range(min(8, n)) for j in range(len(L))), key=lambda x: f[x])
    out, b, j = [], b0, j0
    while b < n and j >= 0:
        out.append((b, L[j]))
        j2 = nxt[b, j]; b += L[j]; j = j2
    return out


def bar_features(F, beats):
    """Per beat: kick, snare, crash, harmony change, bass attack (z-scored)."""
    K = [at(F["kick"], t) for t in beats]
    Sn = [at(F["snare"], t) for t in beats]
    crash = []
    for t in beats:
        fr = int(t * FPS); hi_e = F["hi_e"]
        a, b = hi_e[min(fr + 2, len(hi_e) - 1)], hi_e[min(fr + int(0.3 * FPS), len(hi_e) - 1)]
        crash.append(at(F["hats"], t) * min(1.0, b / (a + 1e-12)))
    Cb = beat_chroma(*F["harm"], beats) if F.get("harm") else np.zeros((len(beats), 12))
    Bo = [at(F["bass"], t) for t in beats] if F.get("bass") is not None else np.zeros(len(beats))
    return {"K": z(K), "S": z(Sn), "C": z(crash), "H": z(harmony_change(Cb, 1)), "H2": z(harmony_change(Cb, 2)),
            "H4": z(harmony_change(Cb, 4)), "B": z(Bo)}


def downbeat_score(X, w=(0.5, 0.0, 0.5, 0.4, 0.8, 0.0)):  # kick, harmony (1 beat), crash, bass, harmony (2, 4 beats); tuned
    return w[0] * X["K"] + w[1] * X["H"] + w[2] * X["C"] + w[3] * X["B"] + w[4] * X["H2"] + w[5] * X["H4"]


def features(stems):
    d = stems["drums"]
    S, f = spec(d)
    # snare: its body (150 Hz-1 kHz) without the kick's share of that band; the 1.5-5 kHz crack is no use, hi-hats
    # and cymbals fill it on every beat
    kick = flux(S, f, 30, 120)
    snare = np.maximum(0, norm(flux(S, f, 150, 1000)) - 0.5 * norm(kick))
    hats = flux(S, f, 6000, 16000)
    F = {"hi_e": (S[:, f >= 6000] ** 2).sum(1), "hats": norm(hats), "kick": norm(kick),
         "snare": snare / (np.percentile(snare, 95) or 1), "bass": None, "harm": None}
    del S
    # the kick leads where the beat is: in songs with the snare on every "and" (ska, country two-beat) an equal
    # snare pulls the beats onto the off-beats
    o = norm(kick) + 0.5 * norm(snare) + 0.25 * norm(hats)
    if "bass" in stems:
        Sb, fb = spec(stems["bass"])
        F["bass"] = norm(flux(Sb, fb, 40, 1000))
        if len(F["bass"]) >= len(o): o = o + 0.6 * F["bass"][:len(o)]
    if "guitar" in stems:
        Sg, fg = spec(stems["guitar"])
        go = norm(flux(Sg, fg, 200, 4000))
        if len(go) >= len(o): o = o + 0.3 * go[:len(o)]
        F["harm"] = (Sg, fg)
    for k in ("fill", "keys"):  # the backing track: carries intros without drums (piano, keys, strings)
        if k in stems:
            Sf, ff = spec(stems[k])
            fo = norm(flux(Sf, ff, 100, 6000))
            if len(fo) >= len(o): o = o + 0.3 * fo[:len(o)]
            del Sf
    # capped: AI-separated stems are often gated to near silence between hits, so each hit is a huge jump (peaks
    # 10-20x the official stems') that outweighs the cost of leaving the steady beat, and the beats follow
    # syncopated accents instead (Miracle Man: a beat lost every two bars)
    F["o"] = np.minimum(o / (np.percentile(o, 95) or 1), 6.0)
    return F


def peaks_of(r, k=3, sep=0.06):
    """The k strongest local maxima of r, at least sep (relative lag) apart."""
    idx = [i for i in range(1, len(r) - 1) if r[i] >= r[i - 1] and r[i] >= r[i + 1]]
    out = []
    for i in sorted(idx, key=lambda i: -r[i]):
        if all(abs(i - j) > sep * j for j in out): out.append(i)
        if len(out) == k: break
    return out


def find_beats(F, report=False, bpm=None):
    """bpm: track near this tempo only (the user's choice when the detection picks half or double)."""
    o = F["o"]
    if bpm:
        bt = on_the_kick(track(o, tempo_path(o, 60 * FPS / bpm, spread=1.15)), F["kick"])
        return bt / FPS
    lags, r = acf(o)
    bpms = 60 * FPS / lags
    prior = np.exp(-0.5 * (np.log2(bpms / 120) / 1.0) ** 2)
    base = [lags[i] for i in peaks_of(r * (0.5 + 0.5 * prior))]
    periods = []
    for k, p0 in enumerate(base):
        for m in (0.5, 1, 2):
            p = p0 * m
            if 55 <= 60 * FPS / p <= 240 and all(abs(p - q) > 0.04 * q for q in periods): periods.append(p)
    cands = []
    for p in periods:
        bpm = 60 * FPS / p
        bt = track(o, tempo_path(o, p))
        bt = on_the_kick(bt, F["kick"])
        bs = bt / FPS
        ls = level_score(bs, F["kick"], F["snare"])
        fit = float(np.mean([o[t] for t in bt]))
        # beats on hits, the points halfway between them weaker: true at the beat level and at double or half of
        # it, not at 2/3 or 4/3 of it (beats there fall on and off the beat in turn)
        mid = float(np.mean([at(o, (a + b) / 2 / FPS, 0.02) for a, b in zip(bt, bt[1:])]))
        on = float(np.mean([at(o, t / FPS, 0.02) for t in bt]))
        onmid = float(np.log((on + 1e-6) / (mid + 1e-6)))
        pri = float(np.exp(-0.5 * (np.log2(bpm / 120) / 0.8) ** 2))
        real = float(60 / np.median(np.diff(bs))) if len(bs) > 2 else bpm  # where the tracking ended up
        pri = float(np.exp(-0.5 * (np.log2(real / 120) / 0.8) ** 2))
        cands.append({"bpm": real, "start_bpm": bpm, "beats": bs, "back": ls, "fit": fit, "prior": pri, "onmid": onmid})
    # fit relative to the best candidate's: its scale depends on how sparse the stems' attacks are (AI-separated
    # stems give values 10x the official ones)
    top = max(c["fit"] for c in cands) or 1
    for c in cands: c["fit_rel"] = c["fit"] / top; c["score"] = level_choice(c)
    if report:
        for c in cands:
            print(f"  level {c['start_bpm']:6.1f} -> {c['bpm']:6.1f} BPM: backbeat {c['back']:+.2f} on/mid {c['onmid']:+.2f} fit {c['fit']:.2f} prior {c['prior']:.2f} score {c['score']:+.2f}")
    if report == "all": return cands
    return max(cands, key=lambda c: c["score"])["beats"]


LEVEL_W = (1.0, 0.25, 1.0, 0.0)  # backbeat, nearness to 120 BPM, fit (relative), on/mid (tuned on 22 official songs)


def level_choice(c, w=None):
    w = w or LEVEL_W
    return w[0] * c["back"] + w[1] * c["prior"] + w[2] * c["fit_rel"] + w[3] * c["onmid"]


# Feel (FINDINGS §42). Drum hits on the thirds of the beat over those on its quarters: official songs 0.1-1.7, beats
# split in 3 (The Kill, Toxicity) 8-10, a beat found 1.5x too long (Sin Wagon, Wake Up Dead: their real 8ths fall
# on its thirds) 2.8-20. The snare on the beat over the snare on the thirds tells those apart: 3.2-3.7 vs 1.1-1.8.
TRIPLET, SNARE_ON_BEAT = 2.3, 2.5


def feel(F, beats):
    """(drum hits on the thirds / on the quarters of the beat, snare on the beat / on its thirds)"""
    d = norm(F["kick"]) + norm(F["snare"]) + F["hats"]
    pairs = list(zip(beats, beats[1:]))
    mean = lambda v, qs: float(np.mean([at(v, a + (b - a) * q, 0.02) for a, b in pairs for q in qs])) if pairs else 0.0
    thirds = mean(d, (1 / 3, 2 / 3)) / (mean(d, (1 / 4, 3 / 4)) + 1e-9)
    snare = mean(F["snare"], (0,)) / (mean(F["snare"], (1 / 3, 2 / 3)) + 1e-9)
    return thirds, snare


def detect(stems, report=False, bpm=None):
    F = features(stems)
    beats = find_beats(F, report, bpm)
    split, (thirds, snare), retracked = 4, feel(F, beats), False
    if thirds >= TRIPLET:
        if snare >= SNARE_ON_BEAT:
            split = 3
        elif not bpm:  # the real beat is 2/3 of this one (a --bpm from the user is kept as it is)
            p = float(np.median(np.diff(beats))) * FPS * 2 / 3
            beats = on_the_kick(track(F["o"], tempo_path(F["o"], p)), F["kick"]) / FPS
            retracked = True
    if report:
        print(f"  feel: hits on the thirds {thirds:.2f}x the quarters, snare on the beat {snare:.2f}x the thirds -> "
              + ("beats split in 3" if split == 3 else f"beat 1.5x too long: tracked again at {60 / np.median(np.diff(beats)):.1f} BPM"
                 if retracked else "beats split in 4"))
    X = bar_features(F, beats)
    bars = bars_of(downbeat_score(X), X["S"])
    return {"version": 1, "beats": [round(float(t), 4) for t in beats], "bars": [[int(b), int(l)] for b, l in bars],
            "bpm": round(float(60 / np.median(np.diff(beats))), 2), "split": split,
            "feel": {"thirds": round(thirds, 2), "snare_on_beat": round(snare, 2), "retracked": retracked}}


if __name__ == "__main__":
    out = sys.argv[1]
    stems = {}
    for a in sys.argv[2:]:
        if "=" in a:
            k, p = a.split("=", 1); stems[k] = read_wav(p)
    r = detect(stems, report="--report" in sys.argv)
    json.dump(r, open(out, "w"))
    sigs = {}
    for _, l in r["bars"]: sigs[l] = sigs.get(l, 0) + 1
    print("BEATS " + json.dumps({"bpm": r["bpm"], "beats": len(r["beats"]), "bars": len(r["bars"]),
                                 "time_signatures": {f"{l}/4": n for l, n in sorted(sigs.items())}}))
