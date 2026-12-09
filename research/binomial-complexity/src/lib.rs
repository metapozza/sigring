//! Exact, certified computation of k-binomial complexities of morphic words.
//!
//! Pipeline (see METHOD.md for the proofs):
//! 1. **Words.** Each word is `tau(sigma^omega(b0))` for an explicit morphism `sigma` and coding `tau`.
//! 2. **Coverage (Lemma 3).** If `min_c |sigma^j(c)| >= n`, the factors of length `n` of the word are exactly the
//!    length-`n` factors of the finite words `tau(sigma^j(cd))`, `cd` ranging over the 2-factors of the fixed point.
//!    Nothing is sampled: the factor set is generated, not searched for.
//! 3. **Classes (Lemma 1 + Lemma 2).** Each factor is pushed through a `sigring` sliding window over one-hot
//!    increments. Its level-`<=k` scaled signature is an exact integer vector that determines and is determined by
//!    its k-binomial vector; the overflow guard (`n^K < 2^127`) certifies that the `i128` state is the true vector,
//!    so equal states <=> equal classes (no hashing probability anywhere).
//! 4. **Factors** are deduplicated exactly (bit-packed), so `p(n)` and every witness pair are exact.

use sigring::SigRing;
use std::collections::{HashMap, HashSet};
use std::hash::{BuildHasherDefault, Hasher};

// ------------------------------------------------------------------------------------------------
// Fast deterministic hasher (FxHash). Only used for hash tables; correctness never depends on it.
// ------------------------------------------------------------------------------------------------
#[derive(Default)]
pub struct Fx(u64);
impl Hasher for Fx {
    #[inline]
    fn write(&mut self, bytes: &[u8]) {
        for chunk in bytes.chunks(8) {
            let mut b = [0u8; 8];
            b[..chunk.len()].copy_from_slice(chunk);
            self.write_u64(u64::from_le_bytes(b));
        }
    }
    #[inline]
    fn write_u64(&mut self, i: u64) { self.0 = (self.0.rotate_left(5) ^ i).wrapping_mul(0x51_7c_c1_b7_27_22_0a_95); }
    #[inline]
    fn finish(&self) -> u64 { self.0 }
}
pub type FxMap<K, V> = HashMap<K, V, BuildHasherDefault<Fx>>;
pub type FxSet<K> = HashSet<K, BuildHasherDefault<Fx>>;

// ------------------------------------------------------------------------------------------------
// Morphic words
// ------------------------------------------------------------------------------------------------
#[derive(Clone, Debug)]
pub struct Morphic {
    pub name: &'static str,
    /// images of the internal letters 0..B
    pub images: Vec<Vec<usize>>,
    /// coding internal letter -> output letter 0..d
    pub coding: Vec<usize>,
    /// output alphabet size
    pub d: usize,
    /// starting letter; sigma(b0) must start with b0
    pub b0: usize,
}

/// The words studied. Each morphism/coding is checked against an independent direct definition in the tests.
pub fn catalog() -> Vec<Morphic> {
    vec![
        // Thue-Morse: 0->01, 1->10
        Morphic { name: "thue-morse", images: vec![vec![0, 1], vec![1, 0]], coding: vec![0, 1], d: 2, b0: 0 },
        // period-doubling: 0->01, 1->00
        Morphic { name: "period-doubling", images: vec![vec![0, 1], vec![0, 0]], coding: vec![0, 1], d: 2, b0: 0 },
        // Rudin-Shapiro: a->ab, b->ac, c->db, d->dc ; a,b->0  c,d->1
        Morphic { name: "rudin-shapiro", images: vec![vec![0, 1], vec![0, 2], vec![3, 1], vec![3, 2]], coding: vec![0, 0, 1, 1], d: 2, b0: 0 },
        // regular paperfolding: a->ab, b->cb, c->ad, d->cd ; a,b->0  c,d->1
        Morphic { name: "paperfolding", images: vec![vec![0, 1], vec![2, 1], vec![0, 3], vec![2, 3]], coding: vec![0, 0, 1, 1], d: 2, b0: 0 },
        // Fibonacci: 0->01, 1->0
        Morphic { name: "fibonacci", images: vec![vec![0, 1], vec![0]], coding: vec![0, 1], d: 2, b0: 0 },
        // Tribonacci: 0->01, 1->02, 2->0
        Morphic { name: "tribonacci", images: vec![vec![0, 1], vec![0, 2], vec![0]], coding: vec![0, 1, 2], d: 3, b0: 0 },
    ]
}
pub fn by_name(name: &str) -> Morphic {
    catalog().into_iter().find(|m| m.name == name).unwrap_or_else(|| panic!("unknown word {name}"))
}

impl Morphic {
    pub fn apply(&self, w: &[usize]) -> Vec<usize> { w.iter().flat_map(|&c| self.images[c].iter().copied()).collect() }
    pub fn iterate(&self, w: &[usize], j: usize) -> Vec<usize> { let mut v = w.to_vec(); for _ in 0..j { v = self.apply(&v); } v }
    pub fn code(&self, w: &[usize]) -> Vec<usize> { w.iter().map(|&c| self.coding[c]).collect() }
    /// Coded prefix of length `len` of the fixed point.
    pub fn prefix(&self, len: usize) -> Vec<usize> {
        let mut w = vec![self.b0];
        while w.len() < len { w = self.apply(&w); }
        w.truncate(len);
        self.code(&w)
    }
    /// 2-factors of the fixed point (internal alphabet), computed as a closure (Lemma 4 in METHOD.md):
    /// the smallest set containing the 2-factors of sigma(b0) and closed under "2-factors of sigma(cd)".
    pub fn two_factors(&self) -> Vec<(usize, usize)> {
        assert_eq!(self.images[self.b0][0], self.b0, "sigma(b0) must start with b0");
        let mut seed = vec![self.b0];
        while seed.len() < 2 { seed = self.apply(&seed); }
        let mut set: Vec<(usize, usize)> = Vec::new();
        let mut stack: Vec<(usize, usize)> = seed.windows(2).map(|p| (p[0], p[1])).collect();
        while let Some(p) = stack.pop() {
            if set.contains(&p) { continue; }
            set.push(p);
            for q in self.apply(&[p.0, p.1]).windows(2) { stack.push((q[0], q[1])); }
        }
        set.sort();
        set
    }
    /// Smallest j with min_c |sigma^j(c)| >= n.
    pub fn level_for(&self, n: usize) -> usize {
        let b = self.images.len();
        let mut lens = vec![1usize; b];
        let mut j = 0;
        while *lens.iter().min().unwrap() < n {
            lens = (0..b).map(|c| self.images[c].iter().map(|&x| lens[x]).sum()).collect();
            j += 1;
        }
        j
    }
    /// The finite coded words whose length-n factors are exactly the length-n factors of the word (Lemma 3).
    pub fn cover_words(&self, n: usize) -> Vec<Vec<usize>> {
        let j = self.level_for(n);
        self.two_factors().into_iter().map(|(c, d)| self.code(&self.iterate(&[c, d], j))).collect()
    }
}

// ------------------------------------------------------------------------------------------------
// Signature machinery
// ------------------------------------------------------------------------------------------------
/// Number of entries of levels 1..=k of the tensor algebra over d letters.
pub fn trunc_len(d: usize, k: usize) -> usize { (1..=k).map(|m| d.pow(m as u32)).sum() }

fn onehot(a: usize, _d: usize, buf: &mut [i64]) { for x in buf.iter_mut() { *x = 0; } buf[a] = 1; }

/// Scaled level-<=k signature state of a finite word (one-hot increments), computed from scratch.
pub fn word_state(w: &[usize], d: usize, k: usize) -> Vec<i128> {
    let mut e: SigRing<i128> = SigRing::new(d, k);
    let mut inc = vec![0i64; d]; let z = vec![0i64; d];
    for &a in w { onehot(a, d, &mut inc); e.ingest(&inc, &z); }
    assert!(e.guard_ok());
    e.t
}

/// Binomial coefficients binom(u, x) for all words x of length 1..=k (lexicographic within each length), by DP.
/// Independent of sigring; used to validate Lemma 1 and every witness.
pub fn binomial_vector(u: &[usize], d: usize, k: usize) -> Vec<u128> {
    let mut out = Vec::new();
    for len in 1..=k {
        for code in 0..d.pow(len as u32) {
            let mut x = vec![0usize; len]; let mut c = code;
            for j in (0..len).rev() { x[j] = c % d; c /= d; }
            let mut dp = vec![0u128; len + 1]; dp[0] = 1;
            for &a in u { for j in (0..len).rev() { if x[j] == a { dp[j + 1] += dp[j]; } } }
            out.push(dp[len]);
        }
    }
    out
}

fn pack(w: &[usize], bits: usize) -> Vec<u64> {
    let per = 64 / bits;
    let mut v = vec![0u64; (w.len() + per - 1) / per];
    for (i, &a) in w.iter().enumerate() { v[i / per] |= (a as u64) << ((i % per) * bits); }
    v
}
fn bits_for(d: usize) -> usize { let mut b = 1; while (1usize << b) < d { b += 1; } b }

#[derive(Clone, Debug)]
pub struct Row {
    pub word: String,
    pub n: usize,
    pub level_j: usize,
    pub windows: usize,
    pub p: usize,
    /// b[k-1] = k-binomial complexity, k = 1..=kmax
    pub b: Vec<usize>,
    pub guard_ok: bool,
}
#[derive(Clone, Debug)]
pub struct Witness { pub word: String, pub n: usize, pub k: usize, pub u: Vec<usize>, pub v: Vec<usize> }

/// Exact computation for one length n: p(n), b_1..b_kmax, and up to `max_wit` witness pairs for each k in `wit_ks`.
pub fn exact(m: &Morphic, n: usize, kmax: usize, wit_ks: &[usize], max_wit: usize) -> (Row, Vec<Witness>) {
    exact_with(m, n, kmax, wit_ks, max_wit, usize::MAX)
}
/// As `exact`, emitting witnesses only when the deficit p(n) - b_k(n) is at most `max_deficit`.
pub fn exact_with(m: &Morphic, n: usize, kmax: usize, wit_ks: &[usize], max_wit: usize, max_deficit: usize) -> (Row, Vec<Witness>) {
    let d = m.d; let bits = bits_for(d);
    let mut factors: FxMap<Vec<u64>, (Vec<i128>, Vec<usize>)> = FxMap::default();
    let mut windows = 0usize; let mut guard_ok = true;
    let mut inc = vec![0i64; d]; let mut out = vec![0i64; d]; let z = vec![0i64; d];
    let cover = m.cover_words(n);
    for w in &cover {
        if w.len() < n { continue; }
        let mut e: SigRing<i128> = SigRing::new(d, kmax);
        for i in 0..w.len() {
            onehot(w[i], d, &mut inc);
            if i >= n { onehot(w[i - n], d, &mut out); e.ingest(&inc, &out); } else { e.ingest(&inc, &z); }
            if i + 1 >= n {
                windows += 1;
                guard_ok &= e.guard_ok();
                let f = &w[i + 1 - n..=i];
                let key = pack(f, bits);
                factors.entry(key).or_insert_with(|| (e.t.clone(), f.to_vec()));
            }
        }
    }
    let p = factors.len();
    let mut b = Vec::with_capacity(kmax);
    let mut wits = Vec::new();
    for k in 1..=kmax {
        let len = trunc_len(d, k);
        let mut classes: FxMap<&[i128], Vec<&Vec<usize>>> = FxMap::default();
        for (st, f) in factors.values() { classes.entry(&st[..len]).or_default().push(f); }
        b.push(classes.len());
        if wit_ks.contains(&k) && p - classes.len() <= max_deficit {
            let mut cls: Vec<Vec<&Vec<usize>>> = classes.into_values().filter(|v| v.len() > 1).collect();
            for c in cls.iter_mut() { c.sort(); }
            cls.sort();
            for c in cls.iter().take(max_wit) {
                wits.push(Witness { word: m.name.to_string(), n, k, u: c[0].clone(), v: c[1].clone() });
            }
        }
    }
    (Row { word: m.name.to_string(), n, level_j: m.level_for(n), windows, p, b, guard_ok }, wits)
}

/// State-only computation for large n (no factor deduplication): b_k for the requested ks.
/// Exact by Lemma 1-3; p(n) must then come from a theorem (e.g. 8n-8 for Rudin-Shapiro).
pub fn classes_only(m: &Morphic, n: usize, ks: &[usize]) -> (Vec<usize>, bool) {
    let d = m.d; let kmax = *ks.iter().max().unwrap();
    let mut sets: Vec<FxSet<Vec<i128>>> = ks.iter().map(|_| FxSet::default()).collect();
    let mut guard_ok = true;
    let mut inc = vec![0i64; d]; let mut out = vec![0i64; d]; let z = vec![0i64; d];
    for w in m.cover_words(n) {
        if w.len() < n { continue; }
        let mut e: SigRing<i128> = SigRing::new(d, kmax);
        for i in 0..w.len() {
            onehot(w[i], d, &mut inc);
            if i >= n { onehot(w[i - n], d, &mut out); e.ingest(&inc, &out); } else { e.ingest(&inc, &z); }
            if i + 1 >= n {
                guard_ok &= e.guard_ok();
                for (s, &k) in sets.iter_mut().zip(ks) { let len = trunc_len(d, k); if !s.contains(&e.t[..len]) { s.insert(e.t[..len].to_vec()); } }
            }
        }
    }
    (sets.iter().map(|s| s.len()).collect(), guard_ok)
}

pub fn word_string(w: &[usize]) -> String { w.iter().map(|&c| char::from(b'0' + c as u8)).collect() }

// ------------------------------------------------------------------------------------------------
// Direct (non-morphic) definitions, used only to cross-check the morphisms.
// ------------------------------------------------------------------------------------------------
pub fn direct(name: &str, len: usize) -> Vec<usize> {
    match name {
        "thue-morse" => (0..len).map(|i| (i.count_ones() % 2) as usize).collect(),
        "period-doubling" => (0..len).map(|i| ((i + 1).trailing_zeros() % 2) as usize).collect(),
        "rudin-shapiro" => (0..len).map(|i| { let (mut c, mut x) = (0, i); while x > 0 { if x & 3 == 3 { c += 1 } x >>= 1 } c % 2 }).collect(),
        "paperfolding" => (0..len).map(|i| { let n = i + 1; let m = n >> n.trailing_zeros(); (m % 4 == 3) as usize }).collect(),
        "fibonacci" => { let (mut a, mut b) = (vec![0usize], vec![0usize, 1]); while b.len() < len { let c = [b.clone(), a.clone()].concat(); a = b; b = c; } b.truncate(len); b }
        "tribonacci" => { let (mut a, mut b, mut c) = (vec![0usize], vec![0usize, 1], vec![0usize, 1, 0, 2]); while c.len() < len { let nx = [c.clone(), b.clone(), a.clone()].concat(); a = b; b = c; c = nx; } c.truncate(len); c }
        _ => panic!("no direct definition for {name}"),
    }
}
