"""Syllables from a vocal stem with the chosen vocals chart builder (mksong.js runs it before autochart.py).

    python transcribe_vocals.py <vocals.wav 44.1 kHz mono 16-bit> <out.json> [--charters vocals=classic,...]

Output: {"notes": [{"t": s, "d": s, "lane": 0..3}, ...]}, read by autochart.py --vocal-events."""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # the scripts folder
import charters

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("wav"); ap.add_argument("out"); ap.add_argument("--charters")
    a = ap.parse_args()
    v = charters.load("vocals", charters.parse(a.charters)["vocals"])
    print(f"vocals: {v.label} chart builder")
    v.transcribe(a.wav, a.out, {})
