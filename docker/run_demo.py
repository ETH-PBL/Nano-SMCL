#!/usr/bin/env python3
"""Synthetic flights -> authors' filter on the PC -> success rate, ATE, convergence time.

usage: run_demo.py [REPOSITORY_FOLDER]
environment: FLIGHTS (10), SEEDS (6), JOBS (2), VARIANTS ("single focal"; also
multi, multi_r, multi_free), OUT_DIR (a new temporary folder)
The first variant is the judged one. The criterion is ours, for these synthetic
flights: it does not judge the method or the results of the paper. The exit code
is 1 if the criterion is not met.
"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from detect import detect

HERE = Path(__file__).resolve().parent
LIMIT = 0.5  # m, paper Sec. V-C
MIN_LEFT = 15.0  # s
LABELS = {"single": "as shipped", "focal": "focal length scaled", "multi": "8 cores, in turns",
          "multi_free": "8 cores, free threads", "multi_r": "8 cores, private r"}


def evaluate(prediction_file, truth_file):
    """Returns (convergence time [s] or None, ATE [m], final error [m], strict success)."""
    truth = np.loadtxt(truth_file, delimiter=",")
    pred = np.loadtxt(prediction_file, delimiter=",", ndmin=2)
    index = np.searchsorted(pred[:, 0], truth[:, 0] + 0.5) - 1  # last prediction so far
    error = np.full(len(truth), np.inf)
    ok = index >= 0
    error[ok] = np.hypot(*(pred[index[ok], 1:3] - truth[ok, 1:3]).T)
    seconds = (truth[:, 0] - truth[0, 0]) / 1000.0
    for i in np.nonzero((error < LIMIT) & (seconds <= seconds[-1] - MIN_LEFT))[0]:
        ate = float(np.sqrt(np.mean(error[i:] ** 2)))
        if ate < LIMIT:
            return float(seconds[i]), ate, float(error[-1]), bool((error[i:] < LIMIT).all())
    return None, float("nan"), float(error[-1]), False


def one_run(job):
    binary, flight, seed, options, out, truth = job
    done = subprocess.run([str(binary), str(seed), str(out), *options], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, timeout=600, check=False)
    if done.returncode != 0 or not out.exists():
        print(f"{out.name}: exit code {done.returncode}\n{done.stdout.decode()[-400:]}")
        return flight, None
    return flight, evaluate(out, truth)


def main():
    root = Path(sys.argv[1] if len(sys.argv) > 1 else HERE.parent).resolve()
    out = Path(os.environ.get("OUT_DIR") or tempfile.mkdtemp(prefix="smcl_"))
    flights, seeds = int(os.environ.get("FLIGHTS", 10)), int(os.environ.get("SEEDS", 6))
    variants = os.environ.get("VARIANTS", "single focal").split()
    gap9 = root / "code/smcl_yolo_fused/gap9"
    out.mkdir(parents=True, exist_ok=True)

    found = detect(root)
    print("[demo] detector on Input_1.bin: " + ", ".join(f"{d[0]} {d[1]:.2f}" for d in found), flush=True)
    names = {d[0] for d in found}

    subprocess.run([sys.executable, str(HERE / "simulate_flights.py"), str(gap9),
                    str(out / "flights"), str(flights)], check=True)
    subprocess.run(["bash", str(HERE / "build_host.sh"), str(gap9), str(out / "flights"), str(out / "bin")], check=True)

    methods = {}
    for variant in variants:
        free = ["free_threads"] if variant.endswith("_free") else []
        base = variant.removesuffix("_free")
        methods[f"Nano-SMCL {variant}"] = (base, free)
        methods[f"ToF only  {variant}"] = (base, ["tof_only", *free])
    summary, crashed = {}, 0
    with ThreadPoolExecutor(int(os.environ.get("JOBS", 2))) as pool:
        for name, (variant, options) in methods.items():
            tag = name.replace(" ", "_")
            jobs = [(out / "bin" / f"F{k}_{variant}", k, seed, options, out / f"{tag}_F{k}_s{seed}.txt",
                     out / "flights" / f"F{k}" / "truth.csv")
                    for k in range(1, flights + 1) for seed in range(1, seeds + 1)]
            results = list(pool.map(one_run, jobs))
            crashed += sum(r is None for _, r in results)
            good = [r for _, r in results if r is not None and r[0] is not None]
            per_flight = [sum(1 for f, r in results if f == k and r and r[0] is not None)
                          for k in range(1, flights + 1)]
            rate = 100.0 * len(good) / len(jobs)
            ate = float(np.mean([r[1] for r in good])) if good else float("nan")
            when = float(np.mean([r[0] for r in good])) if good else float("nan")
            strict = 100.0 * sum(r[3] for r in good) / len(jobs)
            summary[name] = (rate, ate, when)
            print(f"[demo] {name:22s} success {len(good)}/{len(jobs)} = {rate:.0f} %  ATE {ate:.2f} m  "
                  f"convergence {when:.1f} s  never above 0.5 m again {strict:.0f} %  per flight {per_flight}", flush=True)

    smcl, tof = summary[f"Nano-SMCL {variants[0]}"], summary[f"ToF only  {variants[0]}"]
    checks = {
        "C1 all runs ended": crashed == 0,
        "C2 Nano-SMCL success >= 50 %": smcl[0] >= 50,
        "C3 at least 30 points above ToF only": smcl[0] - tof[0] >= 30,
        "C4 mean ATE <= 0.42 m": smcl[1] <= 0.42,
        "C5 detector sees chair and drawers": {"chair", "drawers"} <= names,
    }
    print("[demo] our own criterion, written before the first run, for the filter as shipped:")
    for name, passed in checks.items():
        print(f"[demo] {'ok  ' if passed else 'FAIL'} {name}")
    passed = all(checks.values())
    print(f"[demo] RESULT: {'PASS' if passed else 'FAIL'} (our criterion, synthetic flights)")
    print("[demo] measured on the synthetic flights (success, ATE, convergence):")
    for name, (rate, ate, when) in summary.items():
        method, variant = name.rsplit(maxsplit=1)
        print(f"[demo]   {method:9s} {LABELS.get(variant, variant):21s} {rate:3.0f} %  {ate:.2f} m  {when:.0f} s")
    print("[demo] The scaled focal length is the one of our simulated camera; if the real images were made in another")
    print("[demo] way, the shipped value can be right.")
    print("[demo] The flights, the camera and the detections are simulated, on an almost complete plan, which favours")
    print("[demo] ranges alone. These numbers can not be compared with Table III of the paper (recorded flights).")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
