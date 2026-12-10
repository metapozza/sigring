use sigring::*;

fn lcg(s: &mut u64, span: i64) -> i64 {
    *s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
    ((*s >> 33) % (2 * span as u64 + 1)) as i64 - span
}

#[test]
fn exact_log_kills_diagonal_artifacts() {
    // Lie elements have zero coefficient on a^m (m >= 2): the exact log must return exactly 0 there.
    for &m in &[100_000i64, 1_000_000, 10_000_003] {
        let path = [[m, m], [m + 1, m - 1], [m, m], [m - 1, m + 1]];
        let mut r: SigRing<i128> = SigRing::new(2, 4);
        for p in &path { r.ingest(p, &[0, 0]); }
        assert!(r.log_guard_ok(), "log guard should certify M={m}");
        let lg = r.log_signature_expanded_exact(1.0);
        assert_eq!(lg[6], 0.0); assert_eq!(lg[13], 0.0); assert_eq!(lg[14], 0.0); assert_eq!(lg[29], 0.0);
        let old = r.log_signature_expanded(1.0);
        assert!(old[14] != 0.0 || old[6] != 0.0, "old float log shows the artifact");
    }
}

#[test]
fn exact_log_matches_float_log_when_well_scaled() {
    let (d, n, w) = (3usize, 4usize, 40usize);
    let mut s = 11u64;
    let mut e: SigRing<i128> = SigRing::new(d, n);
    let mut incs: Vec<Vec<i64>> = vec![];
    for t in 0..2000 {
        let v: Vec<i64> = (0..d).map(|_| lcg(&mut s, 5)).collect();
        let old = if t >= w { incs[t - w].clone() } else { vec![0; d] };
        e.ingest(&v, &old); incs.push(v);
        if t > w && t % 97 == 0 {
            let a = e.log_signature_expanded_exact(1.0); let b = e.log_signature_expanded(1.0);
            let sc = b.iter().fold(0.0f64, |m, &x| m.max(x.abs())).max(1.0);
            for (x, y) in a.iter().zip(b.iter()) { assert!((x - y).abs() <= 1e-9 * sc, "{x} vs {y}"); }
        }
    }
}

#[test]
fn log_guard_factor_bound_holds() {
    // |lcm * m! * log_m| <= F_N * L1^m on random and monotone paths
    for &(d, n) in &[(1usize, 4usize), (2, 4), (3, 3), (2, 5)] {
        let f = log_guard_factor(n) as f64;
        let mut s = 5u64;
        for trial in 0..200 {
            let mut e: SigRing<i128> = SigRing::new(d, n);
            let len = 1 + trial % 9;
            for _ in 0..len { let v: Vec<i64> = (0..d).map(|_| if trial % 3 == 0 { lcg(&mut s, 7).abs() } else { lcg(&mut s, 7) }).collect(); e.ingest(&v, &vec![0; d]); }
            let u = log_scaled_exact(d, n, &e.t);
            let mut off = 0usize; let mut sz = 1usize;
            for m in 1..=n { sz *= d; for i in off..off + sz { assert!((u[i] as f64).abs() <= f * (e.l1 as f64).powi(m as i32) + 0.5); } off += sz; }
        }
    }
}

#[test]
fn checkpoint_store_equals_dense_store() {
    let (d, n) = (3usize, 4usize);
    let mut s = 3u64;
    let mut dense: PrefixStore<i64> = PrefixStore::new(d, n);
    let mut cks: Vec<CheckpointPrefixStore<i64>> = [1usize, 7, 64, 1000].iter().map(|&k| CheckpointPrefixStore::new(d, n, k)).collect();
    for _ in 0..5000 {
        let v: Vec<i64> = (0..d).map(|_| lcg(&mut s, 300) + 40).collect(); // drift: prefixes overflow i64
        dense.push(&v); for c in cks.iter_mut() { c.push(&v); }
    }
    for q in 0..300 {
        let i = (lcg(&mut s, 2400) + 2400) as usize; let len = 1 + (lcg(&mut s, 1200) + 1200) as usize; let j = (i + len).min(5000);
        let a = dense.interval_state(i, j);
        for c in &cks { assert_eq!(c.interval_state(i, j), a, "q={q} k={}", c.k); assert_eq!(c.interval_guard_ok(i, j), dense.interval_guard_ok(i, j)); }
    }
}

#[test]
fn goldilocks_sliding_and_intervals_match_i128() {
    let (d, n, w) = (3usize, 4usize, 50usize);
    let mut s = 7u64;
    let mut g: SigRing<Goldilocks> = SigRing::new(d, n);
    let mut e: SigRing<i128> = SigRing::new(d, n);
    let mut incs: Vec<Vec<i64>> = vec![];
    let mut pg: PrefixStore<Goldilocks> = PrefixStore::new(d, n);
    for t in 0..20000 {
        let v: Vec<i64> = (0..d).map(|_| lcg(&mut s, 100)).collect();
        let old = if t >= w { incs[t - w].clone() } else { vec![0; d] };
        g.ingest(&v, &old); e.ingest(&v, &old); pg.push(&v); incs.push(v);
        assert!(g.guard_ok());
        for (a, b) in g.t.iter().zip(e.t.iter()) { assert_eq!(a.lift(), *b); }
    }
    let mut pe: PrefixStore<i128> = PrefixStore::new(d, n);
    for v in &incs { pe.push(v); }
    for &(i, j) in &[(0usize, 40usize), (19000, 19050), (5000, 5030)] {
        for (a, b) in pg.interval_state(i, j).iter().zip(pe.interval_state(i, j).iter()) { assert_eq!(a.lift(), *b); }
    }
    // exact log also works in the field
    let u = log_scaled_exact(d, n, &g.t); let v = log_scaled_exact(d, n, &e.t);
    for (a, b) in u.iter().zip(v.iter()) { assert_eq!(a.lift(), *b); }
}

#[test]
fn exact_guard_agrees_with_legacy_float_guard() {
    let mut s = 9u64;
    for &n in &[2usize, 3, 4, 5] {
        for _ in 0..2000 {
            let mut e: SigRing<i64> = SigRing::new(1, n);
            let mag = 10i64.pow(1 + (lcg(&mut s, 4) + 4) as u32);
            e.ingest(&[lcg(&mut s, mag)], &[0]);
            assert_eq!(e.guard_ok(), legacy_f64_guard(e.l1, n, 64));
        }
    }
}

/// The 0.1.2 floating-point guard, kept here only to check that the exact integer guard agrees with it.
fn legacy_f64_guard(l1: i128, n: usize, bits: u32) -> bool {
    let l = l1 as f64; let lim = 2f64.powi(bits as i32 - 1);
    let mut p = 1.0f64; for _ in 0..n { p *= l; if p >= lim { return false; } } true
}

#[test]
fn fast_goldilocks_reduction_matches_modulo() {
    let mut s = 1u64;
    let p = GOLDILOCKS_P as u128;
    for _ in 0..200_000 {
        s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let a = Goldilocks((s >> 1) % GOLDILOCKS_P);
        s = s.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let b = Goldilocks(s % GOLDILOCKS_P);
        assert_eq!(a.mul(b).0 as u128, (a.0 as u128 * b.0 as u128) % p);
    }
    for &(a, b) in &[(GOLDILOCKS_P - 1, GOLDILOCKS_P - 1), (GOLDILOCKS_P - 1, 1), (0xFFFF_FFFF, 0xFFFF_FFFF_0000_0000)] {
        assert_eq!(Goldilocks(a).mul(Goldilocks(b)).0 as u128, (a as u128 * b as u128) % p);
    }
}


#[test]
fn checkpoint_store_is_send_and_sync() {
    fn assert_send_sync<T: Send + Sync>() {}
    assert_send_sync::<CheckpointPrefixStore<i64>>();
    assert_send_sync::<CheckpointPrefixStore<i128>>();
    assert_send_sync::<PrefixStore<i128>>();
}

#[test]
fn compact_store_matches_prefix_store() {
    let (d, n) = (2usize, 4usize);
    let mut s = 77u64;
    let mut dense: PrefixStore<i128> = PrefixStore::new(d, n);
    let mut c = CompactIntervalStore::new(d, n, 64, 1024);
    for t in 0..30000 {
        let v: Vec<i64> = vec![lcg(&mut s, 3), if t % 5000 == 4999 { 50_000_000 } else { 40 + lcg(&mut s, 30) }];
        dense.push(&v); c.push(&v);
    }
    let (mut n64, mut n128) = (0, 0);
    for _ in 0..2000 {
        let i = (lcg(&mut s, 14999) + 14999) as usize; let len = 1 + (lcg(&mut s, 7000) + 7000) as usize; let j = (i + len).min(30000);
        let ex = dense.interval_state(i, j);
        match c.interval_state(i, j) {
            IntervalState::I64(v) => { n64 += 1; assert!(dense.interval_guard_ok(i, j)); for (a, b) in v.iter().zip(ex.iter()) { assert_eq!(*a as i128, *b); } }
            IntervalState::I128(v) => { n128 += 1; assert_eq!(v, ex); }
            IntervalState::Uncertified => assert!(!dense.interval_guard_ok(i, j)),
        }
    }
    assert!(n64 > 100 && n128 > 100, "both paths exercised: {n64} {n128}");
}
