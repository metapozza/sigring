// SPDX-License-Identifier: LicenseRef-PolyForm-Noncommercial-1.0.0
pragma solidity ^0.8.28;

import "forge-std/Test.sol";
import "../src/SigAccumulator.sol";
import "./Vectors.sol";

contract SigAccumulatorTest is Test {
    function _x(int256 a, int256 b) internal pure returns (int256[] memory x) { x = new int256[](2); x[0] = a; x[1] = b; }

    /// The on-chain state equals sigring's exact i128 state on 64 real BTC perp increments.
    function test_matches_sigring_full() public {
        SigAccumulator acc = new SigAccumulator(2, 3, 8);
        int256[2][64] memory xs = Vectors.incs();
        for (uint256 i = 0; i < 64; i++) acc.push(_x(xs[i][0], xs[i][1]));
        int256[] memory s = acc.getState(); int256[14] memory e = Vectors.expected23();
        for (uint256 i = 0; i < 14; i++) assertEq(s[i], e[i]);
    }
    function test_matches_sigring_packed() public {
        SigAccumulatorPacked23 acc = new SigAccumulatorPacked23();
        int256[2][64] memory xs = Vectors.incs();
        for (uint256 i = 0; i < 64; i++) acc.push(xs[i][0], xs[i][1]);
        int256[] memory s = acc.getState(); int256[14] memory e = Vectors.expected23();
        for (uint256 i = 0; i < 14; i++) assertEq(s[i], e[i]);
    }
    function test_matches_sigring_leadlag() public {
        LeadLagVolAccumulator acc = new LeadLagVolAccumulator();
        int256[2][64] memory xs = Vectors.incs();
        int256 qv = 0;
        for (uint256 i = 0; i < 64; i++) { acc.push(xs[i][0]); qv += xs[i][0] * xs[i][0]; }
        int256[] memory s = acc.getState(); int256[6] memory e = Vectors.expectedLeadLag22();
        for (uint256 i = 0; i < 6; i++) assertEq(s[i], e[i]);
        // lead-lag: S^{01} - S^{10} = sum(dp^2) (twice the Levy area); scaled state t_2 = 2! S_2
        assertEq(s[3] - s[4], 2 * qv);
    }
    /// Interval query from two checkpoints equals the signature of that stretch computed from scratch.
    function test_interval_exact() public {
        SigAccumulator acc = new SigAccumulator(2, 3, 128);
        SigAccumulator fresh = new SigAccumulator(2, 3, 1);
        int256[2][64] memory xs = Vectors.incs();
        for (uint256 i = 0; i < 64; i++) { acc.pushAndCheckpoint(_x(xs[i][0], xs[i][1])); if (i > 9 && i <= 40) fresh.push(_x(xs[i][0], xs[i][1])); }
        int256[] memory iv = acc.intervalSignature(9, 40); int256[] memory f = fresh.getState();
        for (uint256 i = 0; i < 14; i++) assertEq(iv[i], f[i]);
    }
    /// Wrap-around: prefixes far beyond 2^256 still give exact intervals.
    function test_interval_exact_after_wraparound() public {
        SigAccumulator acc = new SigAccumulator(2, 3, 16);
        SigAccumulator fresh = new SigAccumulator(2, 3, 1);
        int256 big = int256(1) << 100; // level 3 of the prefix reaches ~2^300 and wraps
        for (uint256 i = 0; i < 6; i++) acc.pushAndCheckpoint(_x(big, big));
        for (uint256 i = 0; i < 5; i++) { acc.pushAndCheckpoint(_x(int256(i) + 1, 7)); fresh.push(_x(int256(i) + 1, 7)); }
        int256[] memory iv = acc.intervalSignature(5, 10); int256[] memory f = fresh.getState();
        for (uint256 i = 0; i < 14; i++) assertEq(iv[i], f[i]);
    }

}

/// Gas in steady state, one call per test: run with `forge test --isolate --gas-report` so that every call is its
/// own transaction with cold storage, as for a live oracle updated once per block.
contract GasTest is Test {
    SigAccumulator a22; SigAccumulator a23; SigAccumulator a24; SigAccumulator a33;
    SigAccumulatorPacked23 p23; LeadLagVolAccumulator ll; TwapAccumulator tw;
    int256[] x2; int256[] x3;
    function setUp() public {
        x2 = new int256[](2); x2[0] = -3; x2[1] = 41;
        x3 = new int256[](3); x3[0] = -3; x3[1] = 12; x3[2] = 41;
        a22 = new SigAccumulator(2, 2, 64); a23 = new SigAccumulator(2, 3, 64); a24 = new SigAccumulator(2, 4, 64); a33 = new SigAccumulator(3, 3, 64);
        a22.pushAndCheckpoint(x2); a23.pushAndCheckpoint(x2); a24.pushAndCheckpoint(x2); a33.pushAndCheckpoint(x3);
        a23.pushAndCheckpoint(x2);
        p23 = new SigAccumulatorPacked23(); p23.push(5, 7);
        ll = new LeadLagVolAccumulator(); ll.push(5);
        tw = new TwapAccumulator(); tw.update(100, 1);
    }
    function test_gas_twap_update() public { tw.update(101, 2); }
    function test_gas_leadlag_vol_push() public { ll.push(-3); }
    function test_gas_packed_d2_N3_push() public { p23.push(-3, 41); }
    function test_gas_full_d2_N2_push() public { a22.push(x2); }
    function test_gas_full_d2_N3_push() public { a23.push(x2); }
    function test_gas_full_d2_N3_push_and_checkpoint() public { a23.pushAndCheckpoint(x2); }
    function test_gas_full_d2_N4_push() public { a24.push(x2); }
    function test_gas_full_d3_N3_push() public { a33.push(x3); }
    function test_gas_full_d2_N3_interval_view() public view { a23.intervalSignature(0, 1); }
}
