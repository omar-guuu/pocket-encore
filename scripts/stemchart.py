"""Transcribes stems into a plain MIDI for autochart.py when a song has no MIDI (charting from stems alone).

    python stemchart.py <out.mid> --drums drums.wav [--bass bass.wav] [--guitar guitar.wav] [--fill fill.wav]
                        [--bpm 140] [--report] [--charters drums=standard,...]

Prints  STEMCHART {"offset": s, "bpm": x, ...}  = the audio time of MIDI tick 0 and the median tempo, for autochart.

How:
- Tempo and time signature: beats.py finds every beat and where each bar starts (the tempo may change along the
  song, and bars may have 2-7 beats). The MIDI gets one tempo change per bar (its beats evenly spaced) and a time
  signature change wherever the bar length changes. MIDI tick 0 = the first bar start after 0.5 s. --bpm keeps
  the tempo near that value (for songs where the detection picks half or double).
- Triplet feel (beats.py: the drums play on the thirds of the beat): each beat is a dotted quarter (720 ticks) and
  the bars are 6/8, 9/8, 12/8..., the way the official charts write The Kill; the grid splits the beat in 6 (in 3
  when a beat is shorter than 0.45 s). In the stems' report "bpm" is then the MIDI's quarter-note tempo (1.5x).
- Every 16th note of the grid (each beat split in four) is checked by the part's chart builder (charters/, --charters;
  the standard ones below):
  - drums (drumhits.py): onsets in the kick, snare-body and cymbal ranges, each judged against its own level, told
    apart by which range leads; GM notes 36 (velocity 110 strong kick, 80 kick, 30 maybe a kick), 38, 42, 49
    (crash: its highs still ring 0.25 s later). autochart.py decides which hits become gems.
  - bass / guitar: onset in the stem's band, pitch from the harmonic spectrum (lowest strong fundamental); bass keeps
    notes whose pitch can't be read and fills a beat without a note while it still sounds (softer attacks),
    length = until the next onset or until the level drops to a quarter; guitar adds the fifth (power chord) when
    it is clearly there.
- Thresholds are relative to each stem's own level (AI-separated stems leak into each other, so a fixed threshold
  would turn bleed into notes).
Tracks: 1 drums, 2 guitar, 3 bass (autochart's defaults); vocals come from the vocal stem (charters/transcribe_vocals.py)."""
import argparse, json, math, os, sys, wave
import numpy as np
import mido
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # mksong runs python -I
import beats as beats_mod
import charters

SR, HOP, NFFT = 44100, 441, 2048
FPS = SR / HOP
TPB = 480


def read_wav(path):
    with wave.open(path, "rb") as w:
        n, ch, sw, sr = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw != 2 or sr != SR:
        raise SystemExit(f"{path}: expected 16-bit 44.1 kHz (mksong's build/wav)")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768
    return x.reshape(-1, ch).mean(1) if ch > 1 else x


def stft(x, n=NFFT):
    frames = np.lib.stride_tricks.sliding_window_view(np.pad(x, (n // 2, n)), n)[::HOP]
    return np.abs(np.fft.rfft(frames * np.hanning(n), axis=1)), np.fft.rfftfreq(n, 1 / SR)


def flux(S, f, lo, hi, floor_db=60):
    """Onset strength: summed rise of the log spectrum in a band. Bins below floor_db under the band's loudest bin
    count as silence, so faint bleed (or the step from digital silence of a lead-in into bleed) is no attack."""
    B = S[:, (f >= lo) & (f < hi)]
    L = np.log(np.maximum(B, B.max() * 10 ** (-floor_db / 20) + 1e-12))
    return np.maximum(0, np.diff(L, axis=0, prepend=L[:1])).sum(1)


def energy(S, f, lo, hi):
    return (S[:, (f >= lo) & (f < hi)] ** 2).sum(1)


def peak(env, t, w=0.03):
    a, b = int((t - w) * FPS), int((t + w) * FPS) + 1
    a = max(0, a)
    return float(env[a:max(a + 1, b)].max()) if a < len(env) else 0.0


def comb(oc, bpm):
    period = 60 / bpm * FPS
    k = np.arange(0, len(oc) / period - 1) * period
    return max((oc[(ph + k).astype(int)].mean(), ph / FPS) for ph in np.arange(0, period, 0.5))


def tempo_phase(onset, bpm_fixed=None):
    """Best (bpm, phase). Half and double tempo score alike (every other beat is still a beat), so a tempo under
    100 BPM is doubled when the double scores at least 60 % as well: rock charts count the faster pulse."""
    oc = onset - onset.mean()
    if bpm_fixed:
        return bpm_fixed, comb(oc, bpm_fixed)[1]
    best = max((comb(oc, b) + (float(b),) for b in np.arange(70, 180, 0.02)), key=lambda r: r[0])
    sc, ph, bpm = best
    if bpm < 100:
        sc2, ph2 = comb(oc, 2 * bpm)
        if sc2 >= 0.6 * sc:
            return 2 * bpm, ph2
    return bpm, ph


def drift(onset, bpm, ph):
    """Largest local shift (s) of the beat grid against the onsets, over 8-beat windows that have drums."""
    beat, oc, out = 60 / bpm, onset - onset.mean(), []
    n = int((len(onset) / FPS - ph) / beat)
    for b in range(0, n - 8, 8):
        t0 = ph + b * beat
        vals = [(oc[((t0 + s + np.arange(8) * beat) * FPS).astype(int)].sum(), s) for s in np.arange(-0.06, 0.0601, 0.005)]
        v, s = max(vals)
        if v > 0:
            out.append(abs(s))
    return max(out) if out else 0.0


def f0_of(S, f, frame, lo, hi):
    """Lowest strong fundamental between lo and hi Hz: harmonic sum over the first 5 partials."""
    spec = S[frame]
    cand = np.arange(lo, hi, 0.5)
    df = f[1] - f[0]
    score = np.zeros(len(cand))
    for h in range(1, 6):
        idx = np.clip((cand * h / df).round().astype(int), 0, len(spec) - 1)
        score += spec[idx] / h
    best = score.max()
    if best <= 0:
        return None, 0.0
    ok = np.where(score >= 0.8 * best)[0]
    return float(cand[ok[0]]), float(best)


def midi_of(hz):
    return int(round(69 + 12 * math.log2(hz / 440)))


def yin(x, t, lo, hi, w=2048, thr=0.15):
    """f0 (Hz) of a single voice at time t (YIN), or None when nothing periodic is there."""
    a = int(t * SR)
    tmax = int(SR / lo) + 2
    seg = x[a:a + w + tmax]
    if len(seg) < w + tmax or not seg.any():
        return None
    n = 1 << (2 * (w + tmax) - 1).bit_length()
    F = np.fft.rfft(seg, n)
    r = np.fft.irfft(F * np.conj(np.fft.rfft(seg[:w], n)), n)[:tmax]
    c = np.concatenate(([0.0], np.cumsum(seg ** 2)))
    e0 = c[w]
    taus = np.arange(tmax)
    d = e0 + (c[taus + w] - c[taus]) - 2 * r
    d[0] = 0
    cm = np.ones(tmax)
    cs = np.cumsum(d[1:])
    cm[1:] = d[1:] * np.arange(1, tmax) / np.where(cs > 0, cs, 1)
    tmin = int(SR / hi)
    below = np.where(cm[tmin:] < thr)[0]
    if not len(below):
        return None
    tau = tmin + below[0]
    while tau + 1 < tmax and cm[tau + 1] < cm[tau]:
        tau += 1
    if 0 < tau < tmax - 1:
        den = cm[tau - 1] - 2 * cm[tau] + cm[tau + 1]
        tau = tau + 0.5 * (cm[tau - 1] - cm[tau + 1]) / den if den else tau
    return SR / tau


def fold(pitches, span=7, lo=0, hi=127):
    """Octave errors: a pitch more than `span` semitones from the median of the last 8 is moved by octaves toward it,
    never out of lo..hi (the MIDI range the part is looked for in: without it a run of too-low readings dragged the
    median, and every note after it, below MIDI note 0; Hysteria's fuzz bass)."""
    out = []
    for p in pitches:
        if out:
            med = float(np.median(out[-8:]))
            while p - med > span and p - 12 >= lo:
                p -= 12
            while med - p > span and p + 12 <= hi:
                p += 12
        out.append(p)
    return out


def power_chord(x, t, midi_note, thr=0.45):
    """A fifth above the note: its partials at 1.5, 4.5 and 7.5 x the root frequency, where a single note has none
    (its own partials are whole multiples), against the root's at 1, 2 and 4 x. Measured with a 0.37 s window
    (2.7 Hz resolution), which a low E needs. Miracle Man: 25 % of the guitar onsets over 0.5, in every section."""
    nf = 16384
    a = int((t + 0.03) * SR)
    seg = x[a:a + nf]
    if len(seg) < nf:
        return False
    sp = np.abs(np.fft.rfft(seg * np.hanning(nf)))
    f0 = 440 * 2 ** ((midi_note - 69) / 12)
    amp = lambda hz: sp[max(0, int(round(hz * nf / SR)) - 1):int(round(hz * nf / SR)) + 2].max()
    fifth = amp(1.5 * f0) + amp(4.5 * f0) + amp(7.5 * f0)
    root = amp(f0) + amp(2 * f0) + amp(4 * f0)
    return fifth >= thr * root


# where a note's pitch is read, after its grid point: past the pick or pluck, when the pitch has settled. The grid
# sits on the beats as detected (beats.py), a few ms before the official charts' notes.
PITCH_AT = 0.045


# bass gaps (FINDINGS §47): once FILL_BEAT/4 of a beat passes without a note while the bass still sounds, attacks down to
# FILL_REL x the threshold count too
FILL_REL, FILL_BEAT = 0.7, 4


def pitched_notes(x, grid, lo_hz, hi_hz, band, rel=0.2, chords=False, mono=False, fill=False, beat_steps=4):
    """Notes on the 16th grid: a new note where the stem attacks (onset strength over rel x its 95th percentile and a
    local peak) or where the pitch moves by a semitone or more while it keeps sounding (AI-separated bass has soft
    attacks, so the pitch change is often the only sign of a new note).
    fill (bass): a note whose pitch can't be read keeps its place (harmonic estimate, else the nearest pitch read in
    the same stretch of sound), and softer attacks count after a beat without a note, so the bass has no holes while
    it sounds; beat_steps = grid points per beat."""
    S, f = stft(x, 4096)
    on = flux(S, f, *band)
    lev = energy(S, f, lo_hz, hi_hz * 4)
    active = lev > 3e-3 * lev.max()
    vals = np.array([peak(on, t) for t in grid])
    act = np.array([active[min(int(t * FPS), len(active) - 1)] for t in grid])
    thr = rel * (np.percentile(vals[act], 95) if act.any() else 1)
    pitch = []
    for t in grid:
        if mono:
            hz = yin(x, t + PITCH_AT, lo_hz, hi_hz)
        else:
            hz, _ = f0_of(S, f, min(int((t + PITCH_AT + 0.01) * FPS), len(S) - 1), lo_hz, hi_hz)
        pitch.append(midi_of(hz) if hz else None)
    if fill:
        # the bass never really stops (FINDINGS §47): a note whose pitch YIN can't read (very low or distorted bass)
        # takes the harmonic estimate, else the nearest pitch read in the same stretch of sound, instead of being lost
        for i, t in enumerate(grid):
            if act[i] and pitch[i] is None:
                hz, _ = f0_of(S, f, min(int((t + PITCH_AT + 0.01) * FPS), len(S) - 1), lo_hz, hi_hz)
                pitch[i] = midi_of(hz) if hz else None
        i = 0
        while i < len(grid):
            if not act[i]:
                i += 1; continue
            j = i
            while j + 1 < len(grid) and act[j + 1]:
                j += 1
            known = [k for k in range(i, j + 1) if pitch[k] is not None]
            for k in range(i, j + 1):
                if pitch[k] is None and known:
                    pitch[k] = pitch[min(known, key=lambda q: abs(q - k))]
            i = j + 1
    hits = []
    for i in range(len(grid)):
        if not act[i] or pitch[i] is None:
            continue
        attack = vals[i] >= thr and vals[i] >= 0.6 * max(vals[max(0, i - 1)], vals[min(len(vals) - 1, i + 1)])
        moved = i > 0 and act[i - 1] and pitch[i - 1] is not None and abs(pitch[i] - pitch[i - 1]) >= 1             and i + 1 < len(grid) and pitch[i + 1] == pitch[i]  # the new pitch holds for at least a 16th
        start = i == 0 or not act[i - 1]
        if attack or moved or start:
            hits.append(i)
        elif (fill and act[i] and vals[i] >= FILL_REL * thr and (not hits or i - hits[-1] >= beat_steps * FILL_BEAT // 4)
              and vals[i] >= 0.6 * max(vals[max(0, i - 1)], vals[min(len(vals) - 1, i + 1)])):
            hits.append(i)  # a softer attack after a beat without a note, while the bass still sounds
    ps = fold([pitch[i] for i in hits], lo=midi_of(lo_hz), hi=midi_of(hi_hz))
    out = []
    for k, i in enumerate(hits):
        t = grid[i]
        fr = min(int((t + PITCH_AT + 0.01) * FPS), len(S) - 1)
        nxt = grid[hits[k + 1]] if k + 1 < len(hits) else grid[i] + 0.5
        e0, end = lev[fr], t
        while end < nxt and lev[min(int(end * FPS), len(lev) - 1)] > 0.25 * e0:
            end += 0.01
        p = ps[k]
        notes = [p]
        if chords and power_chord(x, t, pitch[i]):
            notes.append(p + 7)
        out.append((t, max(0.06, min(end, nxt) - t), notes))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--drums", required=True)
    ap.add_argument("--bass")
    ap.add_argument("--guitar")
    ap.add_argument("--fill")
    ap.add_argument("--bpm", type=float)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--charters", help="chart builder per part, e.g. drums=standard (charters/): who transcribes each stem")
    a = ap.parse_args()
    ch = charters.load_all(a.charters)

    d = read_wav(a.drums)
    wavs = {"drums": d}
    for k in ("bass", "guitar", "fill"):
        if getattr(a, k): wavs[k] = read_wav(getattr(a, k))
    R = beats_mod.detect(wavs, bpm=a.bpm)
    bts, bars = np.array(R["beats"]), R["bars"]
    trip = R.get("split") == 3
    BT = TPB * 3 // 2 if trip else TPB  # MIDI ticks per beat: a dotted quarter in a triplet feel
    # smooth out single misplaced beats: each beat on a straight line fitted through its 5-beat neighbourhood
    sm = bts.copy()
    for i in range(2, len(bts) - 2):
        k = np.arange(i - 2, i + 3); c = np.polyfit(k, bts[k], 1); sm[i] = c[0] * i + c[1]
    bts = sm
    # tick 0 = the first bar start after 0.5 s; each bar's beats evenly spaced (one tempo per bar)
    k0 = next((i for i, (b, _) in enumerate(bars) if bts[b] >= 0.5), 0)
    bars = [(b, l) for b, l in bars[k0:] if b + l < len(bts)]
    t0 = bts[bars[0][0]]
    # one tempo for as many whole bars as it fits within 15 ms (a steady song keeps one tempo, like the official
    # charts); a new tempo starts where the song speeds up or slows down
    segs, p, pt = [], bars[0][0], t0
    ends = [b + l for b, l in bars]
    k = 0
    while k < len(ends):
        best, j = None, k
        while j < len(ends):
            q = ends[j]; i = np.arange(p + 1, q + 1); x = i - p
            slope = float(np.dot(bts[i] - pt, x) / np.dot(x, x))
            if np.max(np.abs(bts[i] - (pt + slope * x))) > 0.015 and best is not None: break
            best = (q, slope); j += 1
        q, slope = best
        segs.append((p, pt, slope)); pt = pt + slope * (q - p); p = q; k = j
    even = []
    for (sa, ta, sl), nxt in zip(segs, [x[0] for x in segs[1:]] + [p]):
        even += [ta + sl * i for i in range(nxt - sa)]
    end_s = len(d) / SR
    step = segs[-1][2]
    even.append(pt)
    while even[-1] < end_s + 2: even.append(even[-1] + step)
    even = np.array(even)
    seg_starts = {sa - bars[0][0] for sa, _, _ in segs}
    dr = max(abs(bts[i] - even[np.argmin(np.abs(even - bts[i]))]) for i in range(len(bts)) if t0 <= bts[i] <= even[-1])
    bpm = float(60 / np.median(np.diff(even)))
    beat = 60 / bpm
    # notes are looked for on a grid of 16ths, or 32nds in slow songs (under 100 BPM, a 16th is longer than 150 ms
    # and fast parts play 32nds: official charts at 79 BPM have bass notes 95 ms apart); in a triplet feel 6 per beat
    # (3 when a beat is shorter than 0.45 s)
    sub = (6 if beat > 0.45 else 3) if trip else 8 if beat > 0.6 else 4
    grid = [e + q * (n - e) / sub for e, n in zip(even, even[1:]) for q in range(sub) if e + q * (n - e) / sub < end_s]
    tick = lambda t: int(round(np.interp(t, even, np.arange(len(even)) * BT)))
    sig = lambda l: (3 * l, 8) if trip else (l, 4)

    # each stem's notes on the grid, from its part's chart builder (charters/): drums kick / snare / hi-hat / crash
    # hits (the kick's velocity says how sure it is), guitar and bass pitched notes
    ctx = {"sub": sub}
    parts = {p: ch[p].transcribe(wavs[p], grid, ctx) for p in ("drums", "guitar", "bass") if p in wavs}
    drums = [(t, n, v) for t, _, notes in parts["drums"] for n, v in (x if isinstance(x, tuple) else (x, 100) for x in notes)]

    m = mido.MidiFile(type=1, ticks_per_beat=TPB)
    # tempo and time signature: one tempo per bar, a time signature wherever the bar length changes
    conductor, now, cur_l, pos, last_us = [mido.MetaMessage("track_name", name="stemchart", time=0)], 0, None, 0, None
    for b, l in bars:
        tk = pos * BT
        us = int(round((even[pos + 1] - even[pos]) * 1e6 * TPB / BT)) if pos in seg_starts else last_us
        if l != cur_l:
            num, den = sig(l)
            conductor.append(mido.MetaMessage("time_signature", numerator=num, denominator=den, time=tk - now)); now = tk; cur_l = l
        if us != last_us:
            conductor.append(mido.MetaMessage("set_tempo", tempo=us, time=tk - now)); now = tk; last_us = us
        pos += l
    us = int(round(step * 1e6 * TPB / BT))
    if us != last_us: conductor.append(mido.MetaMessage("set_tempo", tempo=us, time=pos * BT - now)); now = pos * BT
    conductor.append(mido.MetaMessage("end_of_track", time=0))
    m.tracks.append(mido.MidiTrack(conductor))
    sigs = {}
    for _, l in bars: sigs["%d/%d" % sig(l)] = sigs.get("%d/%d" % sig(l), 0) + 1
    def track(name, ev, ch):
        msgs = []
        for t, dur, notes in ev:
            for n in notes:
                n, vel = n if isinstance(n, tuple) else (n, 100)
                msgs.append((tick(t), 1, mido.Message("note_on", note=n, velocity=vel, channel=ch)))
                msgs.append((tick(t) + max(30, int(dur / beat * BT)), 0, mido.Message("note_off", note=n, velocity=0, channel=ch)))
        tr = mido.MidiTrack([mido.MetaMessage("track_name", name=name, time=0)])
        now = 0
        for tk, _, msg in sorted(msgs, key=lambda e: (e[0], e[1])):
            tr.append(msg.copy(time=tk - now)); now = tk
        tr.append(mido.MetaMessage("end_of_track", time=0))
        m.tracks.append(tr)
    track("drums", parts["drums"], 9)
    track("guitar", parts.get("guitar", []), 0)
    track("bass", parts.get("bass", []), 1)
    track("vocals", [], 2)
    m.save(a.out)

    q = BT / TPB  # MIDI tempo (quarter notes) = beats x 1.5 in a triplet feel
    info = {"offset": round(float(t0), 4), "bpm": round(bpm * q, 3), "drift_s": round(float(dr), 3), "tempo_map": True,
            "feel": "triplet" if trip else "straight", "beat_bpm": round(bpm, 3),
            "tempo_changes": sum(1 for x in conductor if x.type == "set_tempo"), "time_signatures": sigs,
            "bpm_range": [round(float(60 / np.max(np.diff(even)) * q), 1), round(float(60 / np.min(np.diff(even)) * q), 1)],
            "crashes": sum(1 for _, n, _ in drums if n == 49),
            "drums": len(drums), "guitar": len(parts.get("guitar", [])), "bass": len(parts.get("bass", []))}
    if a.report:
        sym = {36: "K", 38: "S", 42: "h", 49: "C"}
        by = {}
        cells = BT // 120  # 16ths per beat: 4, or 6 in a triplet feel
        for t, n, v in drums:
            by.setdefault(int(round(tick(t) / 120)), set()).add("k" if n == 36 and v < 40 else sym[n])
        p = 0
        print(f"  feel: {'triplet (beats split in 3)' if trip else 'straight'}; drum hits on the beat's thirds "
              f"{R['feel']['thirds']:.2f}x its quarters, snare on the beat {R['feel']['snare_on_beat']:.2f}x its thirds"
              + ("; first beat found was 1.5x too long, tracked again" if R["feel"]["retracked"] else ""))
        for k, (b, l) in enumerate(bars):
            if k % 4 == 0:
                row = "".join(("|" if q % cells == 0 else "") + ("".join(sorted(by.get(p * cells + q, set()))) or ".").ljust(2) for q in range(cells * l))
                print(f"  bar {k + 1:3} {even[p]:6.1f}s {'%d/%d' % sig(l)} {60 / ((even[p + l] - even[p]) / l):5.1f} BPM {row}")
            p += l
    print("STEMCHART " + json.dumps(info))


if __name__ == "__main__":
    main()
