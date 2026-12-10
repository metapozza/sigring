# On-chain cumulative signature (prototype)

This folder tests whether an on-chain accumulator can keep a cumulative path signature, the way the Uniswap v2 TWAP keeps a cumulative price. Uniswap v2's `price0CumulativeLast` is level 1 of a prefix signature in Z/2^256: interval values come out exact by subtraction, even after wrap-around. Here the same idea is pushed to levels 2-4 with sigring's integer formulation. Two results follow:

- **A volatility accumulator.** On a lead-lag path, level 2 holds the realised quadratic variation exactly.
- **Interval signatures.** Any interval's signature is `antipode(P_i) * P_j`, computed from two checkpoints.

Run (needs Foundry and solc 0.8.28; set `solc` in `foundry.toml` to your solc path):

```bash
forge test -vv                                                  # correctness
forge test --isolate --gas-report --match-contract GasTest       # gas, one transaction per update
```

## Correctness

- After 64 real BTCUSDT-perp increments, the on-chain state equals sigring's exact i128 state. The test vectors in `test/Vectors.sol` were generated with the sigring Python package. This holds for the full-width, packed (2 x int128 per word) and lead-lag variants.
- On the lead-lag variant, the level-2 difference `t[01] - t[10]` equals `2 * sum(dp^2)` exactly.
- An interval taken from two checkpoints equals the signature of that stretch recomputed from zero. This still holds after the prefix state has wrapped past 2^256.

## Gas (steady state, storage already non-zero; `results_gas.json`)

| Variant | Gas per update tx | vs TWAP |
|---|---|---|
| Uniswap v2-style TWAP accumulator (baseline) | 31,722 | 1.0x |
| Lead-lag volatility, d=2, N=2, packed (3 words) | 64,931 | 2.0x |
| (price, time), d=2, N=3, packed (7 words) | 98,889 | 3.1x |
| (price, time), d=2, N=2, full (6 words) | 81,258 | 2.6x |
| (price, time), d=2, N=3, full (14 words) | 145,220 | 4.6x |
| same + checkpoint into a ring buffer | 231,320 | 7.3x |
| d=2, N=4, full (30 words) | 279,092 | 8.8x |
| d=3, N=3, full (39 words) | 330,805 | 10.4x |
| interval signature (view, d=2, N=3) | 112,004 | - |

Every figure includes the 21,000 intrinsic gas and about 5,000 of test-harness overhead. Storage dominates the cost, so packing into 128-bit lanes is exact under the i128 guard, which certified every window of the real-data study. Packing cuts gas by about a third.

## Manipulation sensitivity (`../realdata/oracle_manipulation.py`, `Oracle_manipulation.png`)

Setup: Binance BTCUSDT trades over 7 days, sampled as the last trade per 12 s block (50,400 blocks). An attacker pushes the price by delta for one block and then lets it return; the result is the median over every window position.

| One-block push | TWAP, 30 min | realised variance (lead-lag accumulator), 30 min | same with clipped increments |
|---|---|---|---|
| 0.25% | 0.0017% | +24% | +21% |
| 1% | 0.0067% | +361% | +27% |
| 2% | 0.013% | +1,440% | +27% |

Even with clipping, a volatility accumulator is orders of magnitude easier to move than a TWAP. Clipping caps the damage per attack (+27% over 30 minutes, +13% over 1 hour) but does not remove it. Any use as an oracle needs clipping, long windows and multi-block attack analysis. On-chain arithmetic is exact anyway, so sigring's contribution here is the algebra (antipode, guard), not exactness.

## Not done yet

- No deployment on a live L2.
- No bound check on-chain: the L1 guard is checked off-chain by consumers.
- No audit. Prototype only.
