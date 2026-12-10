# Float signatures fail even without a sliding window

The real-data study in `bench/realdata/` measures sliding windows. This folder shows the same cancellation in
plain forward computations: iisignature 0.24 and pySigLib 4.2 computing one signature of one path, and a plain f64 Chen
product. Each case has a large excursion that comes back and a small signal that remains; float rounding of size
about eps * M^N buries the signal. sigring keeps the state in integers, so the signal survives exactly.

`python3 forward_cancellation.py` (about 5 s) writes `results.json`. Numbers below are from that file.

| Case | M | iisignature | pySigLib | sigring |
|---|---|---|---|---|
| Out-and-back path, true signature exactly 0: largest computed entry | 1e6 | 1.5e10 | 8.2e9 | 0 |
| | 1e8 | 1.5e18 | 2.1e18 | 0 |
| Unit loop hidden in an out-and-back path: correct detections out of 50 | 1e8 | 27 (chance) | 30 (chance) | 50 |
| Expected signature of 495 unit loops + 5 out-and-back shocks: level-4 relative error | 5e4 | 2,757% | 1,222% | 0 |
| | 5e5 | 1.2e7 % | 6.2e6 % | 0 |
| Small step (3, -7) recovered after a step (M, M): level-3 error, true size 57.2 | 1e6 | 57.2 (f64 Chen) | | 0 |
| Figure-8 motifs (levels 1 and 2 exactly 0), same features, 200 test paths x 5 seeds: accuracy | 1e6 | 97.9% | | 100% |
| | 1e7 | 64.5% | | 100% |

Below M = 1e4-1e5 the float libraries are fine on these cases; the failures grow with the size of the excursion
relative to the signal. These are constructed cases that isolate the mechanism; the real-data study shows how often it
occurs on market data. Exactness requires the 128-bit certificate (`interval_guard_ok`), which holds in every case here.
