//! Checks of the ingredients the method relies on (METHOD.md, Lemmas 1-4).
use sigring_binomial::*;
use std::collections::{HashMap, HashSet};

/// Lemma 1 on every word of a few lengths: signature classes == k-binomial classes (same partition).
#[test]
fn lemma1_exhaustive() {
    for &(d, n, k) in &[(2usize, 11usize, 2usize), (2, 11, 3), (2, 12, 4), (3, 7, 2), (3, 7, 3)] {
        let (mut a, mut b): (HashMap<Vec<i128>, usize>, HashMap<Vec<u128>, usize>) = (HashMap::new(), HashMap::new());
        for code in 0..d.pow(n as u32) {
            let mut u = vec![0usize; n]; let mut c = code; for j in (0..n).rev() { u[j] = c % d; c /= d; }
            let x = *a.entry(word_state(&u, d, k)).or_insert(code);
            let y = *b.entry(binomial_vector(&u, d, k)).or_insert(code);
            assert_eq!(x, y, "d={d} n={n} k={k} word#{code}");
        }
    }
}
/// The morphisms/codings generate the same sequences as the direct arithmetic definitions.
#[test]
fn morphisms_match_direct_definitions() {
    for m in catalog() { assert_eq!(m.prefix(1 << 16), direct(m.name, 1 << 16), "{}", m.name); }
}
/// Lemma 4: the closure-computed 2-factors equal those observed in a long prefix (internal alphabet).
#[test]
fn two_factor_closure() {
    for m in catalog() {
        let mut w = vec![m.b0]; while w.len() < 1 << 16 { w = m.apply(&w); }
        let seen: HashSet<(usize, usize)> = w.windows(2).map(|p| (p[0], p[1])).collect();
        let cl: HashSet<(usize, usize)> = m.two_factors().into_iter().collect();
        assert_eq!(seen, cl, "{}", m.name);
    }
}
/// Lemma 3 cross-check: the generated factor set equals the factor set of a long prefix.
#[test]
fn coverage_matches_long_prefix() {
    for m in catalog() {
        let pre = m.prefix(1 << 16);
        for n in [1usize, 2, 5, 13, 40, 100, 257] {
            let gen: HashSet<Vec<usize>> = m.cover_words(n).iter().flat_map(|w| w.windows(n).map(|f| f.to_vec()).collect::<Vec<_>>()).collect();
            let obs: HashSet<Vec<usize>> = pre.windows(n).map(|f| f.to_vec()).collect();
            assert_eq!(gen, obs, "{} n={n}", m.name);
        }
    }
}
/// Every witness is two distinct factors with equal binomial vectors up to k (checked by DP, not by sigring).
#[test]
fn witnesses_are_genuine() {
    for (name, n, k) in [("rudin-shapiro", 12usize, 3usize), ("rudin-shapiro", 64, 3), ("paperfolding", 40, 3), ("period-doubling", 100, 3)] {
        let m = by_name(name);
        let (r, wits) = exact(&m, n, k + 1, &[k], 10);
        assert!(!wits.is_empty(), "{name} n={n}: expected a deficit at k={k} (b={:?}, p={})", r.b, r.p);
        let pre = m.prefix(1 << 18);
        for w in wits {
            assert_ne!(w.u, w.v);
            assert_eq!(binomial_vector(&w.u, m.d, k), binomial_vector(&w.v, m.d, k));
            for f in [&w.u, &w.v] { assert!(pre.windows(n).any(|x| x == &f[..]), "witness is not a factor"); }
        }
    }
}
