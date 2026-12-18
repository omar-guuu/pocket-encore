"""Vocal notes from a vocal stem (charting from stems, or rapped/spoken parts with no melody in the MIDI).

    python vocalchart.py <vocals.wav 44.1 kHz mono 16-bit (prepwav output)> <out.json> [--start s] [--end s]
                         [--bg-db 15] [--keep-all]

Output: {"notes": [{"t": s, "d": s, "lane": 0..3}, ...]}, read by autochart.py --vocal-events. The standard vocals chart
builder's transcription (charters/vocals_standard.py; vocalchart.js is the classic one), FINDINGS §49: same output
and filters as vocalchart.js, and more of the syllables:
- Syllables: 10 ms frames. A syllable starts where the level rises >= RISE_DB over 30 ms (a new word after a gap) or
  where the spectrum changes (rise of the log spectrum, 150 Hz-8 kHz, a local peak >= FLUX_K x its 90th percentile:
  the next syllable of a legato line, whose level never dips), at least MIN_GAP_F frames after the previous one, in
  frames within FLOOR_DB of the stem's loud level (99th percentile). The note sits SHIFT_S later than that frame: the
  official charts put a syllable on its vowel, about 10-20 ms after the change starts.
  On the 22 official songs' vocal stems (syllables within 50 ms of an official vocal gem): vocalchart.js precision
  0.61 recall 0.46; this 0.62 / 0.63.
- Length: until the level falls 12 dB below the syllable's peak, or the next syllable.
- Breaths / background (--keep-all off): dropped when > --bg-db dB under the lead voice around it (90th percentile of
  syllable peaks within +-4 s), or unpitched and short (< 0.15 s) or > 6 dB under it.
- Lane: pitch of the syllable (YIN, 75-800 Hz, median over its first 60 ms) ranked against the voiced syllables within
  +-6 s, so the four lanes follow the voice going up and down. Unvoiced syllables keep the previous lane."""
import argparse, json, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # mksong runs python -I
from stemchart import read_wav

SR, HOP, N = 44100, 441, 2048
RISE_DB, FLUX_K, FLOOR_DB, MIN_GAP_F, SHIFT_S = 6.0, 1.25, 18.0, 9, 0.02


def frames(x):
    return np.lib.stride_tricks.sliding_window_view(np.pad(x, (N // 2, N)), N)[::HOP]


def analyse(x):
    """Per 10 ms frame: level (dB, 20 ms window), spectral rise (150 Hz-8 kHz), pitch (Hz, 0 = none)."""
    allf = frames(x)
    nf = len(allf)
    lev = np.empty(nf); flux = np.zeros(nf); hz = np.zeros(nf)
    f = np.fft.rfftfreq(N, 1 / SR); band = (f >= 150) & (f < 8000)
    lo, hi = int(SR / 800), int(SR / 75)
    prev = None
    win = np.hanning(N)
    for a in range(0, nf, 1000):
        fr = allf[a:a + 1000]
        lev[a:a + len(fr)] = 10 * np.log10((fr[:, N // 2 - 220:N // 2 + 221] ** 2).mean(1) + 1e-12)
        S = np.abs(np.fft.rfft(fr * win, axis=1))
        L = np.log(S[:, band] + 1e-6)
        if prev is not None:
            L2 = np.vstack([prev[None, :], L])
        else:
            L2 = np.vstack([L[:1], L])
        flux[a:a + len(fr)] = np.maximum(0, np.diff(L2, axis=0)).mean(1)
        prev = L[-1]
        # YIN-like: difference function from the autocorrelation of each frame (power spectrum -> irfft)
        ac = np.fft.irfft(S ** 2, axis=1)[:, :hi + 1]
        d = 2 * (ac[:, :1] - ac)
        cum = np.cumsum(d[:, 1:], axis=1) / np.arange(1, d.shape[1])
        cm = d[:, 1:] / (cum + 1e-12)
        lag = lo + np.argmin(cm[:, lo - 1:hi], axis=1)
        conf = 1 - cm[np.arange(len(lag)), lag - 1]
        hz[a:a + len(fr)] = np.where(conf > 0.6, SR / lag, 0.0)
    return lev, flux, hz


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("wav"); ap.add_argument("out")
    ap.add_argument("--start", type=float); ap.add_argument("--end", type=float)
    ap.add_argument("--bg-db", type=float, default=15.0); ap.add_argument("--keep-all", action="store_true")
    a = ap.parse_args()
    transcribe(a.wav, a.out, a.start, a.end, a.bg_db, a.keep_all)


def transcribe(wav, out, start=None, end=None, bg_db=15.0, keep_all=False):
    """The syllables of a vocal stem -> out (JSON); the standard vocals chart builder (charters/vocals_standard.py)."""
    a = argparse.Namespace(wav=wav, out=out, start=start, end=end, bg_db=bg_db, keep_all=keep_all)
    x = read_wav(a.wav)
    lev, flux, hz = analyse(x)
    F = len(lev)
    loud = float(np.percentile(lev, 99))
    f0 = max(3, int((a.start or 0) * 100)); f1 = min(F - 3, int((a.end if a.end is not None else len(x) / SR) * 100))
    loud_frames = lev > loud - FLOOR_DB
    thr = float(np.percentile(flux[loud_frames], 90)) * FLUX_K if loud_frames.any() else np.inf
    on = []
    for fr in range(f0, f1):
        if not loud_frames[fr]:
            continue
        rise = lev[fr] - lev[fr - 3] >= RISE_DB and lev[fr] >= lev[fr - 1]
        change = flux[fr] >= thr and flux[fr] == flux[fr - 2:fr + 3].max()
        if (rise or change) and (not on or fr - on[-1] >= MIN_GAP_F):
            on.append(fr)
    syl = []
    for k, fr in enumerate(on):
        nxt = on[k + 1] if k + 1 < len(on) else f1
        peak, g = lev[fr], fr
        while g < nxt and g < fr + 300:
            peak = max(peak, lev[g])
            if lev[g] < peak - 12:
                break
            g += 1
        v = hz[fr + 2:fr + 8]; v = v[v > 0]
        syl.append({"f": fr, "end": max(fr + 5, min(g, nxt - 2)), "hz": float(np.median(v)) if len(v) >= 3 else 0.0, "peak": peak})
    drop_bg = drop_breath = 0
    if a.keep_all:
        notes = syl
    else:
        notes = []
        peaks = np.array([s["peak"] for s in syl]); fs = np.array([s["f"] for s in syl])
        for s in syl:
            near = np.sort(peaks[np.abs(fs - s["f"]) <= 400])
            ref = near[int((len(near) - 1) * 0.9)]
            if s["peak"] < ref - a.bg_db:
                drop_bg += 1; continue
            if not s["hz"] and (s["end"] - s["f"] < 15 or s["peak"] < ref - 6):
                drop_breath += 1; continue
            notes.append(s)
    st = lambda h: 12 * np.log2(h / 110)
    last = 1
    voiced = [(s["f"], st(s["hz"])) for s in notes if s["hz"]]
    for s in notes:
        if not s["hz"]:
            s["lane"] = last; continue
        around = sorted(v for g, v in voiced if abs(g - s["f"]) <= 600)
        me = st(s["hz"])
        below = sum(v < me for v in around); equal = sum(v == me for v in around)
        s["lane"] = min(3, int((below + equal / 2) / len(around) * 4)); last = s["lane"]
    res = {"notes": [{"t": round(s["f"] / 100 + SHIFT_S, 3), "d": round((s["end"] - s["f"]) / 100, 3), "lane": s["lane"]} for s in notes]}
    with open(a.out, "w") as fh:
        json.dump(res, fh)
    lanes = [sum(s["lane"] == l for s in notes) for l in range(4)]
    print(f"{a.out}: {len(notes)} syllables ({sum(1 for s in notes if s['hz'])} with a clear pitch; dropped {drop_bg} background, "
          f"{drop_breath} breath/noise), lanes {'/'.join(map(str, lanes))}, first {notes[0]['f'] / 100 if notes else 0:.2f} s, "
          f"last {notes[-1]['f'] / 100 if notes else 0:.2f} s")


if __name__ == "__main__":
    main()
