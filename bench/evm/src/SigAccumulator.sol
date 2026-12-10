// SPDX-License-Identifier: LicenseRef-PolyForm-Noncommercial-1.0.0
pragma solidity ^0.8.28;

/// @notice Prototype: an on-chain cumulative path signature, a higher-order generalisation of the Uniswap v2
/// price accumulator. State = factorial-cleared prefix signature t_m = m! S_m of integer increments, kept in
/// Z/2^256 (unchecked int256) or packed Z/2^128 lanes. Wrapping is a ring homomorphism: any interval
/// signature antipode(P_i) * P_j is exact whenever its true value fits (|t_m| <= L1^m, checkable off-chain).
library SigKernel {
    function binom(uint256 m, uint256 j) internal pure returns (int256 c) {
        c = 1;
        for (uint256 i = 0; i < j; i++) c = (c * int256(m - i)) / int256(i + 1);
    }

    /// Right-multiply the scaled state t (levels 1..n, layout by offsets) by E(x).
    function push(int256[] memory t, int256[] memory x, uint256 d, uint256 n) internal pure {
        unchecked {
            uint256[] memory off = new uint256[](n + 1);
            uint256 sz = 1;
            for (uint256 k = 1; k <= n; k++) { sz *= d; off[k] = off[k - 1] + sz; }
            int256[] memory pw = new int256[](off[n]);
            for (uint256 i = 0; i < d; i++) pw[i] = x[i];
            for (uint256 k = 2; k <= n; k++) {
                uint256 pn = off[k - 1] - off[k - 2];
                for (uint256 a = 0; a < pn; a++) for (uint256 b = 0; b < d; b++) pw[off[k - 1] + a * d + b] = pw[off[k - 2] + a] * x[b];
            }
            for (uint256 m = n; m >= 1; m--) {
                uint256 base = off[m - 1];
                for (uint256 i = 0; i < off[m] - base; i++) t[base + i] = t[base + i] + pw[base + i];
                for (uint256 j = 1; j < m; j++) {
                    int256 c = binom(m, j);
                    uint256 la = off[m - j] - off[m - j - 1];
                    uint256 lb = off[j] - off[j - 1];
                    for (uint256 a = 0; a < la; a++) {
                        int256 ca = c * t[off[m - j - 1] + a];
                        if (ca == 0) continue;
                        for (uint256 b = 0; b < lb; b++) t[base + a * lb + b] = t[base + a * lb + b] + ca * pw[off[j - 1] + b];
                    }
                }
                if (m == 1) break;
            }
        }
    }

    /// Chen product of scaled states: c_m = a_m + b_m + sum_k C(m,k) a_k (x) b_{m-k}.
    function concat(int256[] memory a, int256[] memory b, uint256 d, uint256 n) internal pure returns (int256[] memory c) {
        unchecked {
            uint256[] memory off = new uint256[](n + 1);
            uint256 sz = 1;
            for (uint256 k = 1; k <= n; k++) { sz *= d; off[k] = off[k - 1] + sz; }
            c = new int256[](off[n]);
            for (uint256 i = 0; i < off[n]; i++) c[i] = a[i] + b[i];
            for (uint256 m = 2; m <= n; m++) for (uint256 k = 1; k < m; k++) {
                int256 coef = binom(m, k);
                uint256 la = off[k] - off[k - 1]; uint256 lb = off[m - k] - off[m - k - 1];
                for (uint256 i = 0; i < la; i++) {
                    int256 cx = coef * a[off[k - 1] + i];
                    for (uint256 j = 0; j < lb; j++) c[off[m - 1] + i * lb + j] = c[off[m - 1] + i * lb + j] + cx * b[off[m - k - 1] + j];
                }
            }
        }
    }

    /// Antipode (group inverse): level m, word reversed, sign (-1)^m.
    function antipode(int256[] memory a, uint256 d, uint256 n) internal pure returns (int256[] memory r) {
        unchecked {
            r = new int256[](a.length);
            uint256 base = 0; uint256 sz = 1;
            for (uint256 m = 1; m <= n; m++) {
                sz *= d;
                for (uint256 idx = 0; idx < sz; idx++) {
                    uint256 rem = idx; uint256 rev = 0;
                    for (uint256 q = 0; q < m; q++) { rev = rev * d + rem % d; rem /= d; }
                    r[base + rev] = (m % 2 == 1) ? -a[base + idx] : a[base + idx];
                }
                base += sz;
            }
        }
    }
}

/// Full-width variant: one int256 storage word per coordinate, plus a ring buffer of checkpoints.
contract SigAccumulator {
    uint256 public immutable D;
    uint256 public immutable N;
    uint256 public immutable DIM;
    uint256 public immutable RING;
    int256[] internal state;
    int256[][] internal ring;  // ring[slot] = prefix state at a checkpoint
    uint256 public checkpoints;

    constructor(uint256 d, uint256 n, uint256 ringSize) {
        D = d; N = n; RING = ringSize;
        uint256 dim = 0; uint256 sz = 1;
        for (uint256 k = 1; k <= n; k++) { sz *= d; dim += sz; }
        DIM = dim;
        for (uint256 i = 0; i < dim; i++) state.push(0);
        // pre-fill the ring with non-zero words so that rewriting a slot costs the same as in steady state
        for (uint256 r = 0; r < ringSize; r++) { ring.push(); for (uint256 i = 0; i < dim; i++) ring[r].push(1); }
    }

    /// Append one integer increment x (length D).
    function push(int256[] calldata x) external {
        int256[] memory t = state;
        int256[] memory xm = x;
        SigKernel.push(t, xm, D, N);
        for (uint256 i = 0; i < DIM; i++) state[i] = t[i];
    }

    /// Append one increment and store the new prefix as a checkpoint (ring buffer).
    function pushAndCheckpoint(int256[] calldata x) external {
        int256[] memory t = state;
        int256[] memory xm = x;
        SigKernel.push(t, xm, D, N);
        uint256 slot = checkpoints % RING;
        for (uint256 i = 0; i < DIM; i++) { state[i] = t[i]; ring[slot][i] = t[i]; }
        checkpoints++;
    }

    function getState() external view returns (int256[] memory) { return state; }

    /// Exact signature of the increments between checkpoints a < b (antipode(P_a) * P_b), as a view.
    function intervalSignature(uint256 a, uint256 b) external view returns (int256[] memory) {
        int256[] memory pa = ring[a % RING]; int256[] memory pb = ring[b % RING];
        return SigKernel.concat(SigKernel.antipode(pa, D, N), pb, D, N);
    }
}

/// Packed variant for d = 2, N = 3 (14 coordinates): two int128 lanes per storage word (Z/2^128, exact when
/// the true value is below 2^127, which the i128 guard certified for every window of the real-data study).
contract SigAccumulatorPacked23 {
    uint256[7] internal w;

    function _load() internal view returns (int256[] memory t) {
        t = new int256[](14);
        for (uint256 i = 0; i < 7; i++) { uint256 v = w[i]; t[2 * i] = int256(int128(uint128(v))); t[2 * i + 1] = int256(int128(uint128(v >> 128))); }
    }
    function _store(int256[] memory t) internal {
        for (uint256 i = 0; i < 7; i++) {
            uint256 lo = uint256(uint128(int128(t[2 * i])));
            uint256 hi = uint256(uint128(int128(t[2 * i + 1])));
            w[i] = lo | (hi << 128);
        }
    }
    function push(int256 dp, int256 dt) external {
        int256[] memory t = _load();
        int256[] memory x = new int256[](2); x[0] = dp; x[1] = dt;
        SigKernel.push(t, x, 2, 3);
        unchecked { for (uint256 i = 0; i < 14; i++) t[i] = int256(int128(t[i])); }
        _store(t);
    }
    function getState() external view returns (int256[] memory) { return _load(); }
}

/// Volatility-oriented variant: lead-lag path of the price, d = 2, N = 2 (6 coordinates, 3 packed words).
/// Each observation dp pushes (dp, 0) then (0, dp); the antisymmetric level-2 part (Levy area) accumulates
/// the realised quadratic variation sum(dp^2) / 2 exactly, and level 2 as a whole stays a group element.
contract LeadLagVolAccumulator {
    uint256[3] internal w;
    function push(int256 dp) external {
        int256[] memory t = new int256[](6);
        for (uint256 i = 0; i < 3; i++) { uint256 v = w[i]; t[2 * i] = int256(int128(uint128(v))); t[2 * i + 1] = int256(int128(uint128(v >> 128))); }
        int256[] memory x = new int256[](2);
        x[0] = dp; x[1] = 0; SigKernel.push(t, x, 2, 2);
        x[0] = 0; x[1] = dp; SigKernel.push(t, x, 2, 2);
        for (uint256 i = 0; i < 3; i++) {
            uint256 lo = uint256(uint128(int128(t[2 * i]))); uint256 hi = uint256(uint128(int128(t[2 * i + 1])));
            w[i] = lo | (hi << 128);
        }
    }
    function getState() external view returns (int256[] memory t) {
        t = new int256[](6);
        for (uint256 i = 0; i < 3; i++) { uint256 v = w[i]; t[2 * i] = int256(int128(uint128(v))); t[2 * i + 1] = int256(int128(uint128(v >> 128))); }
    }
}

/// Baseline: Uniswap v2-style cumulative price accumulator (one packed word: cumulative price + timestamp).
contract TwapAccumulator {
    uint256 internal word; // low 224 bits: cumulative price * dt, high 32 bits: last timestamp
    function update(uint256 price, uint32 nowTs) external {
        unchecked {
            uint256 cum = word & ((1 << 224) - 1); uint32 last = uint32(word >> 224);
            cum += price * uint256(nowTs - last);
            word = (cum & ((1 << 224) - 1)) | (uint256(nowTs) << 224);
        }
    }
}
