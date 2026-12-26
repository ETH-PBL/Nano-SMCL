---
venue: ICRA
year: 2024
repo: ETH-PBL__Nano-SMCL
url: https://github.com/ETH-PBL/Nano-SMCL
commit: f7d820f
paper: Fully Onboard Low-Power Localization with Semantic Sensor Fusion on a Nano-UAV using Floor Plans
languages: C, Python
ros: none
upstream_docker: none
replication_files: Dockerfile, docker/ (run_demo.py, simulate_flights.py, detect.py, build_host.sh, host/, DSP_Libraries/)
base_image: python:3.12
gpu_required: "no"
data: "synthetic flights on the authors' bundled floor plan; the recordings S1-S10 and their ground truth are not published"
demo: "authors' particle filter (smcl.c, MCL_utils.c) compiled for the PC with own stand-in headers, offline mode on 10 synthetic flights x 6 seeds, with and without semantics; ONNX detector on the bundled drone image"
run_command: docker build -t nano-smcl . && docker run --rm nano-smcl
result: partial
result_detail: "Demo FAIL on synthetic flights: Nano-SMCL as shipped 11/60 runs localised (18 %, ATE 0.41 m), ToF only 46/60 (77 %, 0.30 m); paper 9/10 vs 1/10 on unpublished recordings. With the focal length scaled to the 256-pixel image Nano-SMCL reaches 35/60 (58 %, 0.34 m). Detector finds chair and drawers in the bundled image"
fixes: "stand-in headers for PMSIS, gap_lib and Autotiler (we do not have the GAP9 SDK); WriteRowToFile() supplied (declared and called, never defined); single-core path selected in a copy (the 8-core path depends on the timing of the cores, which threads on a PC do not reproduce); synthetic odom.h, scan.h, sem_q.h"
image_size: 1.52 GB
build_minutes: 8
work_minutes: 45
date: "2026-12-26"
---

## Summary

The repository holds the firmware of a nano-UAV that localises itself in a floor plan with a particle filter, using
time-of-flight (ToF) ranges and detected objects. The firmware needs the GAP9 SDK, which we do not have, and the ten
recorded flights of the paper are not published. **Table III was therefore not repeated on the authors' data.**

What was done: the authors' filter was compiled for the PC and run through their own offline mode on synthetic flights
made on their floor plan. The demo **fails** the criterion set before the first run: as shipped, the semantic filter
localises in 18 % of the runs, the ToF-only filter in 77 %. One possible cause: the focal length in
`MCL_config.h` is the one of the 640-pixel image, while the boxes are in the 256-pixel image. With the scaled focal length the
success rate rises to 58 %. This is no proof, because our simulated camera uses the scaled value. All of this holds for a simulated camera and world, not for the authors' recordings.

## Repository

- `code/smcl_yolo_fused/gap9`: filter (`MCL_utils.c`, `smcl.c`), floor plan (`data/map.h`) and distance transform
  (`data/edt.h`), detector for the GAP9 Autotiler, one raw drone image (`Input_1.bin`, 256 x 256).
- `code/smcl_yolo_fused/crazyflie`: drone-side app. `model/`: detector as `best.pt` and `best.onnx`.
- Missing: `odom.h`, `scan.h`, `sem_q.h` (the README shows only a few rows), ground truth, detector test set.
- One branch, one commit, no issues, pull requests or releases (checked 2026-12-26). A code search on GitHub for the
  three array names finds only this repository.
- SDK: the public `GreenWaves-Technologies/gap_sdk` (Apache-2.0) describes itself as the SDK for GAP8 and has only GAP8
  board configurations. The authors' `run_make.sh` points to `gap_sdk_private`, and the README says to contact the vendor.
  No access was requested. The Autotiler was not requested either.

## Steps

1. Read the paper (arXiv 2310.12536v2; Table III also from the page image) and the code.
2. Checked the bundled map: 302 x 371 cells of 0.05 m, 10 localisation classes. `edt.h` agrees with an independent
   Euclidean distance transform of its own zero cells (truncated at 40 cells, 8 bit; difference below 1 level).
3. Wrote the pass criterion before the first filter or detector run (`CRITERION.txt`), and did not change it:
   C1 all runs end; C2 Nano-SMCL success >= 50 % of 60 runs; C3 at least 30 points above ToF only; C4 mean ATE of the
   successful runs <= 0.42 m; C5 the ONNX detector reports the chair and the drawers visible in `Input_1.bin` (score >= 0.2).
4. Wrote stand-in headers (`docker/host`, **an adaptation**) and `host_main.c`, which calls the authors'
   `test_sequential_from_file()`. The linker needs `WriteRowToFile()`: declared in `MCL_utils.h:79` and called in
   `smcl.c`, but defined nowhere. A one-line version was added in `host_main.c`.
5. Wrote `simulate_flights.py`: 120 s flights, 15 Hz odometry and ToF, about 2 Hz detections, with odometry drift, range noise
   and losses, missed and false detections, and objects moved by about 0.1 m from the plan. The camera is the authors' 640 x 480
   calibration scaled by 0.4. The generator was not tuned after seeing results.
6. First build with `python:3.10-slim` was stopped: the Debian mirror was very slow. `python:3.12` already contains gcc.
7. Default run: FAIL. Then variants on the same flights, a check of the sensor model at the true pose, an address-sanitizer
   run, and one exploratory setting with furniture that is not on the plan.

Success, after the paper (Sec. V-C): converged when the error is below 0.5 m and localised until the end. Here: from the
convergence point, the RMSE to the end of the flight is below 0.5 m, with at least 15 s left. This is my reading; the paper
gives no exact rule. ToF only = same program with all detection scores set to 0, a stand-in for Nano-MCL, not the original.

## Result

Default run:

```
[demo] detector on Input_1.bin: drawers 0.32, drawers 0.32, chair 0.30, chair 0.26, drawers 0.23
[demo] Nano-SMCL single       success 11/60 = 18 %  ATE 0.41 m  convergence 78.7 s  ...  per flight [1, 2, 0, 1, 0, 0, 0, 2, 0, 5]
[demo] ToF only  single       success 46/60 = 77 %  ATE 0.30 m  convergence 50.7 s  ...  per flight [0, 5, 6, 6, 6, 6, 6, 0, 5, 6]
[demo] ok   C1 all runs ended
[demo] FAIL C2 Nano-SMCL success >= 50 %
[demo] FAIL C3 at least 30 points above ToF only
[demo] ok   C4 mean ATE <= 0.42 m
[demo] ok   C5 detector sees chair and drawers
[demo] RESULT: FAIL (synthetic flights)
```

| Case (60 runs each) | Nano-SMCL success | ATE | Convergence | ToF only success | ATE |
| --- | --- | --- | --- | --- | --- |
| **Paper, Table III, 10 recordings** | **9/10** | **0.32 m** | **45 s** | **1/10** | **0.26 m** |
| Single-core path, as shipped (judged) | 11/60 (18 %) | 0.41 m | 79 s | 46/60 (77 %) | 0.30 m |
| Single-core, focal length scaled | 35/60 (58 %) | 0.34 m | 43 s | 46/60 (77 %) | 0.30 m |
| 8-core path as shipped, cores take turns | 2/60 (3 %) | 0.42 m | 81 s | 1/60 (2 %) | 0.47 m |
| 8-core path as shipped, free threads | 3/60 (5 %) | 0.48 m | 82 s | 6/60 (10 %) | 0.42 m |
| 8-core path, private `r` | 17/60 (28 %) | 0.40 m | 57 s | 47/60 (78 %) | 0.30 m |
| Exploratory, 40 boxes not on the plan, as shipped | 0/60 | - | - | 0/60 | - |
| Exploratory, 40 boxes, focal length scaled | 18/60 (30 %) | 0.34 m | 65 s | 0/60 | - |

The paper's ordering (semantics better than ranges alone) appeared only in the last row: with unmapped furniture and the scaled
focal length. In the clean synthetic world the ToF ranges fit the plan far better than in a real, furnished lab, which favours
the ToF-only filter. The two exploratory rows were added after the failed default run and are not part of the criterion.

### Findings in the code

1. **Focal length: a question of the image size** (`MCL_config.h`, the "256x192" block). For 640 x 480 the comment gives fx = 587.3 and
   cx = 303.9. For 256 x 192 it scales the centre (121.6 = 303.9 x 0.4) but keeps fx = 587.3; for a resized image it would be 234.9.
   `pred2header.py` resizes images to 256 x 192 and writes boxes in those pixels, and the README example (x2 = 256) agrees.
   The code's own ToF table agrees with 234.9 too: eight zones cover 216 pixels, about 49 degrees with fx = 234.9 but only 21 degrees
   with 587.3, for a 45 degree sensor. For a resized image, bearings to objects are thus too small by up to 2.5 times. Measured with the authors' functions
   at the true pose of the synthetic flights: the ray misses the detected object for 54 % of 3710 detections, and 8 % after scaling.
2. **Shared variable in the 8-core resampling** (`smcl.c`, `cluster_resample`). `r` is one global variable that all eight cores
   change. On the PC the filter fails with it (2 % against 78 % for ToF only with a private copy), but
   this is an effect of our threads. On the GAP9 it is probably harmless, see "Test of this branch".
3. **Read outside an array** (`MCL_utils.c:480`, `compute_average_range`). Column 8 is not excluded for boxes that reach beyond
   x = 236, so the wrong zone is read, and for the last row `ranges[64]`. Address sanitizer confirms it.
4. **The live path as published does not match its sender.** A packet built like `spi_send_data()` was given to the authors'
   decoder: sent x = 1, y = 2, z = 0.9, roll = 0.5; the filter reads x = 2, y = 0.9, height = 0.5, yaw = 0. The consumer expects a timestamp
   in element 0, which the decoder does not write. Ranges arrive as 1000 (mm) against a limit of 4.0 (m), so all 32 beams are
   rejected. `fusion` is increased only in the offline mode, so the live ToF update (`fusion > 2`) never runs. By reading only: the live
   boxes store width and height where the filter expects x2 and y2. Did the flights use another version? Not known.
5. The offline mode reads one row past the last detection; the synthetic file ends with a far-future row for this reason.

Smaller differences between paper and code: movement thresholds 0.1 m / 0.1 rad in the code, 0.05 in Table II; range limit 4 m in the
code, 3 m in the text. The paper's text calls S7 the failed sequence, while Table III has the dash at S2. A comment
in `smcl.c` lists random seeds that "seem to work" per sequence, so results depend on the seed there as well.

## How to reproduce

```
git clone -b osrr-replication https://github.com/OpenSourceRoboticsRepos/ETH-PBL__Nano-SMCL.git
cd ETH-PBL__Nano-SMCL
docker build -t nano-smcl .
docker run --rm nano-smcl                                                                  # about 2 minutes (this branch: 4)
docker run --rm -e VARIANTS="single focal multi_r multi multi_free" nano-smcl              # about 9 minutes
docker run --rm -e CLUTTER=40 -e VARIANTS="single focal" nano-smcl                         # about 3 minutes
```

The single-core results are repeatable (fixed seeds; three runs gave identical numbers). `multi_free` is not.

## Limitations / notes

- All localisation numbers come from synthetic flights and a simulated camera; they say nothing certain about S1-S10.
- Not done: detector accuracy (Table I, test set not published), execution time, power and memory on GAP9 (Table IV),
  the 8-bit network, the Crazyflie app.
- The detector check is one image, judged by eye; scores are low (0.23 to 0.32) and boxes are duplicated.
- Containers ran with `--cpus=2 --memory=24g`, CPU only, two jobs. No network was trained.

## Reviewer note (2026-12-26)

Checked: the criterion file is older than the first run and was not changed; the printed counts agree with the four run logs; the scoring script does what
the text says; findings 1 to 3 and the `fusion` part of 4 were read again in the source. `partial` is correct at most: the authors' filter and detector
run, but on simulated flights, and the demo fails its own criterion. The 18 % against 77 % must not be read as a result about the paper's
method: in the simulation the plan is nearly complete, which favours ranges alone, and the focal length of the simulated camera is our reading of the configuration.

## Test of this branch

Changes against the tested files of 2026-12-26: the demo now also runs the copy with the scaled focal length by default, and prints both
results side by side after the criterion. The criterion and its limits are unchanged, and it is still not met. Comments were
added to the stand-in headers: all were written for this replication, no line comes from the vendor's SDK.

Built from a fresh clone of the branch (52 s, with the Python packages already in the build cache) and run with 2 cores, CPU only (4 min 15 s, exit code 1 because the criterion is not met).
All numbers are identical to the table above:

```
[demo] FAIL C2 Nano-SMCL success >= 50 %
[demo] FAIL C3 at least 30 points above ToF only
[demo] RESULT: FAIL (our criterion, synthetic flights)
[demo]   Nano-SMCL as shipped             18 %  0.41 m  79 s
[demo]   ToF only  as shipped             77 %  0.30 m  51 s
[demo]   Nano-SMCL focal length scaled    58 %  0.34 m  43 s
```

Further checks:

- **Focal length.** No convention was found under which 587.3 and 121.6 belong together. A crop would keep the focal length and subtract an
  offset from the centre, but both centre values are exactly 0.4 times those of the 640 x 480 image (303.93 and 219.94), as after a resize.
  `pred2header.py` resizes the images to 256 x 192. The ToF table was scaled in the same way (offset 52 to 20, block 67 to 27): eight zones cover 536 of
  640 pixels, 49.1 degrees with 587.3, and 216 of 256 pixels, 49.4 degrees with 234.9 or 20.8 degrees with 587.3.
  The live path is different again: `run_yolo()` takes every second pixel, 256 columns from the left edge, without a resize. There the focal length would be 293.7 and
  the centre 152.0. `Input_1.bin` is a square 256 x 256 image; how it was made is not known.
- **Shared `r` in `cluster_resample`: the finding is withdrawn as an error.** `PI_CL_L1` places the variable in the memory shared by the
  cores (`sum_part` and `detNum` rely on this), so there is one `r`. But gcc keeps it in a register: compiled for x86 (`-O2`, `-O3`) and for
  32-bit RISC-V (gcc 14.2, `-O2`, `-O3`; the authors use `-O3`), the function reads `r` once, before the loop, and writes it once after the loop. If the cores start
  together, as after a fork on the chip, each one works with its own copy. We imitated this (all cores do the first line, then a barrier, then private copies):
  ToF only 44/60 = 73 %, Nano-SMCL 14/60 = 23 %, near the version with a private `r` (78 %, 28 %). The failures of the 8-core rows in the table come from threads that
  start one after the other. The compiler of the GAP9 SDK was not available, so this was not checked on its output.
- **Read outside `ranges[64]`.** Address sanitizer reports it again on flights 1 and 4. With `if (max_u > SCAN_SIZE - 1) max_u = SCAN_SIZE - 1;` before
  `beamNum` is computed, both flights run without a report. The effect on the success rate was not measured.
