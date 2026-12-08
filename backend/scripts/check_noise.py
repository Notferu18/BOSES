"""Test the noise-alert rule on recordings (same rule as the recorder page).

Usage (from the backend folder, venv active):
    python scripts/check_noise.py samples/clean_room1.wav samples/noisy_room2.wav
    python scripts/check_noise.py dataset/raw/*.wav --sensitivity high

Name test files clean_*.wav or noisy_*.wav and the script marks each PASS/FAIL against
what you expect (alert OFF for clean, alert ON for noisy). Any other name is just reported.
The alert only warns the teacher; it never changes the audio.
"""
import argparse
import math
import sys
from pathlib import Path

import numpy as np

# keep identical to NOISE_PRESETS in frontend/js/app.js
PRESETS = {"low": (-35, 10), "normal": (-40, 15), "high": (-45, 20)}


def levels_db(y, sr):
    """One dBFS value per 100 ms (the page measures every 100 ms)."""
    hop = int(sr * 0.1)
    n = len(y) // hop
    out = []
    for i in range(n):
        f = y[i * hop:(i + 1) * hop]
        rms = math.sqrt(float(np.mean(f.astype("float64") ** 2))) if len(f) else 0.0
        out.append(20 * math.log10(max(rms, 1e-5)))
    return out


def verdict(levels, floor_lim, snr_lim):
    if len(levels) < 100:
        return None
    s = sorted(levels)
    q = lambda f: s[min(len(s) - 1, int(math.floor(f * (len(s) - 1))))]
    floor, speech = q(0.1), q(0.9)
    if speech < -50:
        return {"noisy": False, "floor": floor, "speech": speech}
    return {"noisy": floor > floor_lim or (speech - floor) < snr_lim, "floor": floor, "speech": speech}


def run(levels, sensitivity):
    floor_lim, snr_lim = PRESETS[sensitivity]
    window, on, bad, good, ticks = [], False, 0, 0, 0
    seconds_on = judged = 0
    floors, speeches = [], []
    for db in levels:
        window.append(db)
        if len(window) > 200:
            window.pop(0)
        ticks += 1
        if ticks % 10:
            continue
        v = verdict(window, floor_lim, snr_lim)
        if v is None:
            continue
        judged += 1
        floors.append(v["floor"]); speeches.append(v["speech"])
        if v["noisy"]:
            bad, good = bad + 1, 0
        else:
            good, bad = good + 1, 0
        if not on and bad >= 5:
            on = True
        elif on and good >= 10:
            on = False
        seconds_on += on
    return {"alert_ever": seconds_on > 0, "alert_pct": 100 * seconds_on / judged if judged else 0.0,
            "floor": float(np.median(floors)) if floors else float("nan"),
            "speech": float(np.median(speeches)) if speeches else float("nan"), "judged": judged}


def load(path):
    import librosa
    y, sr = librosa.load(str(path), sr=16000, mono=True)
    return y, sr


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--sensitivity", choices=PRESETS, default="normal")
    a = ap.parse_args()
    print(f"sensitivity: {a.sensitivity}  (floor limit {PRESETS[a.sensitivity][0]} dBFS, min speech-to-noise {PRESETS[a.sensitivity][1]} dB)\n")
    print(f"{'file':32} {'noise floor':>11} {'speech':>8} {'alert':>6} {'time on':>8}  expected")
    fails = 0
    for f in a.files:
        try:
            y, sr = load(f)
        except Exception as e:
            print(f"{Path(f).name:32} cannot read ({e})")
            continue
        r = run(levels_db(y, sr), a.sensitivity)
        name = Path(f).name.lower()
        exp = "noisy" if name.startswith("noisy") else "clean" if name.startswith("clean") else None
        tag = ""
        if exp:
            ok = r["alert_ever"] == (exp == "noisy")
            tag = f"{exp:6} {'PASS' if ok else 'FAIL'}"
            fails += (not ok)
        note = "  (too short: needs 10+ s)" if r["judged"] == 0 else ""
        print(f"{Path(f).name:32} {r['floor']:>8.1f} dB {r['speech']:>5.1f} dB {'ON' if r['alert_ever'] else 'off':>6} {r['alert_pct']:>7.0f}%  {tag}{note}")
    sys.exit(1 if fails else 0)
