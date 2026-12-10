//! Extensions (lab, not yet released):
//! * exact integer-first log-signature (no f64 cancellation),
//! * a checkpointed prefix store (memory / query-time trade-off),
//! * prime-field rings (Goldilocks) so the same kernel runs where ZK / FHE need a field.
use crate::{state_antipode, state_concat, pow_below, Ring, SigRing};

fn offsets(d: usize, n: usize) -> Vec<usize> {
    let mut off = vec![0usize; n + 1];
    let mut sz = 1usize;
    for k in 1..=n { sz *= d; off[k] = off[k - 1] + sz; }
    off
}
fn binom_i64(n: usize, k: usize) -> i64 { let mut r: i128 = 1; for i in 0..k { r = r * (n - i) as i128 / (i + 1) as i128; } r as i64 }
fn gcd(a: u64, b: u64) -> u64 { if b == 0 { a } else { gcd(b, a % b) } }
/// lcm(1..=n)
pub fn lcm_upto(n: usize) -> u64 { (1..=n as u64).fold(1, |a, b| a / gcd(a, b) * b) }

/// Scaled product with zero scalar parts: (A*B)_m = sum_{j=1}^{m-1} C(m,j) A_j (x) B_{m-j}.
fn scaled_mul_noscalar<T: Ring>(d: usize, n: usize, a: &[T], b: &[T]) -> Vec<T> {
    let off = offsets(d, n);
    let mut c = vec![T::default(); a.len()];
    for m in 2..=n {
        for j in 1..m {
            let coef = T::from_i64(binom_i64(m, j));
            let (ra, rb) = (off[j - 1]..off[j], off[m - j - 1]..off[m - j]);
            let lb = rb.len();
            let base = off[m - 1];
            for (ia, &x) in a[ra].iter().enumerate() {
                if x.is_zero() { continue; }
                let cx = coef.mul(x);
                for (ib, &y) in b[rb.clone()].iter().enumerate() { let o = base + ia * lb + ib; c[o] = c[o].add(cx.mul(y)); }
            }
        }
    }
    c
}

/// Integer-first log-signature in the ring: returns `u` with u_m = lcm(1..N) * m! * log(S)_m (times K^m),
/// computed only with ring operations (division-free). Exact whenever `log_guard_ok` holds.
pub fn log_scaled_exact<T: Ring>(d: usize, n: usize, t: &[T]) -> Vec<T> {
    let lcm = lcm_upto(n) as i64;
    let mut res: Vec<T> = t.iter().map(|&x| x.mul(T::from_i64(lcm))).collect();
    let mut p = t.to_vec();
    for k in 2..=n {
        p = scaled_mul_noscalar(d, n, &p, t);
        let c = T::from_i64(if k % 2 == 0 { -(lcm / k as i64) } else { lcm / k as i64 });
        for (r, &v) in res.iter_mut().zip(p.iter()) { *r = r.add(c.mul(v)); }
    }
    res
}

/// Factor F_N such that every entry of lcm*m!*log_m is bounded by F_N * L1^m:
/// F_N = lcm(1..N) * max_m sum_k (k-1)! S(m,k)  (S = Stirling numbers of the 2nd kind).
pub fn log_guard_factor(n: usize) -> u128 {
    let mut s = vec![vec![0u128; n + 1]; n + 1];
    s[0][0] = 1;
    for m in 1..=n { for k in 1..=m { s[m][k] = k as u128 * s[m - 1][k] + s[m - 1][k - 1]; } }
    let mut best = 0u128;
    for m in 1..=n {
        let mut acc = 0u128; let mut fact = 1u128;
        for k in 1..=m { if k > 1 { fact *= (k - 1) as u128; } acc += fact * s[m][k]; }
        best = best.max(acc);
    }
    lcm_upto(n) as u128 * best
}

impl<T: Ring> SigRing<T> {
    /// Rigorous certificate for `log_signature_expanded_exact`: F_N * L1^N < guard_limit.
    pub fn log_guard_ok(&self) -> bool {
        let f = log_guard_factor(self.n);
        let lim = T::guard_limit() / f; // F*L^N < lim*F <= limit
        pow_below(self.l1, self.n, lim)
    }
    /// Expanded log-signature with the cancellations done exactly in the ring; one rounding per output entry.
    pub fn log_signature_expanded_exact(&self, k_scale: f64) -> Vec<f64> {
        let (d, n) = (self.d, self.n);
        let u = log_scaled_exact(d, n, &self.t);
        let off = offsets(d, n);
        let lcm = lcm_upto(n) as f64;
        let mut out = vec![0.0; u.len()];
        for m in 1..=n {
            let f: f64 = (1..=m).map(|i| i as f64).product();
            let sc = 1.0 / (lcm * f * k_scale.powi(m as i32));
            for i in off[m - 1]..off[m] { out[i] = u[i].to_f64() * sc; }
        }
        out
    }
}

/// Prefix store that keeps a full prefix state only every `k` increments plus the raw increments.
/// Memory ~ (T/k)*dim + T*d words instead of T*dim; a query replays at most 2(k-1) increments.
pub struct CheckpointPrefixStore<T: Ring = i128> {
    pub d: usize, pub n: usize, pub k: usize,
    eng: SigRing<T>,
    ckpts: Vec<Vec<T>>,  // ckpts[c] = state of increments 0..c*k
    incs: Vec<i64>,      // flat raw increments
    l1cum: Vec<i128>,
}
impl<T: Ring> CheckpointPrefixStore<T> {
    pub fn new(d: usize, n: usize, k: usize) -> Self {
        let eng = SigRing::new(d, n);
        Self { d, n, k: k.max(1), ckpts: vec![eng.t.clone()], incs: Vec::new(), l1cum: vec![0], eng }
    }
    pub fn len(&self) -> usize { self.l1cum.len() - 1 }
    pub fn push(&mut self, inc: &[i64]) {
        let zero = vec![0i64; self.d];
        self.eng.ingest(inc, &zero);
        self.incs.extend_from_slice(inc);
        let l: i128 = inc.iter().map(|&x| (x as i128).abs()).sum();
        self.l1cum.push(self.l1cum.last().unwrap() + l);
        if self.len() % self.k == 0 { self.ckpts.push(self.eng.t.clone()); }
    }
    /// Exact prefix state of increments 0..i.
    pub fn prefix(&self, i: usize) -> Vec<T> {
        let c = i / self.k;
        let mut e: SigRing<T> = SigRing::new(self.d, self.n);
        e.t.copy_from_slice(&self.ckpts[c]);
        let zero = vec![0i64; self.d];
        for s in c * self.k..i { e.ingest(&self.incs[s * self.d..(s + 1) * self.d], &zero); }
        e.t.clone()
    }
    pub fn interval_state(&self, i: usize, j: usize) -> Vec<T> {
        // short interval: recompute directly from the raw increments (cheaper than two replays)
        if j - i <= self.k {
            let mut e: SigRing<T> = SigRing::new(self.d, self.n);
            let zero = vec![0i64; self.d];
            for s in i..j { e.ingest(&self.incs[s * self.d..(s + 1) * self.d], &zero); }
            return e.t.clone();
        }
        let pi = self.prefix(i); let pj = self.prefix(j);
        state_concat(self.d, self.n, &state_antipode(self.d, self.n, &pi), &pj)
    }
    pub fn interval_guard_ok(&self, i: usize, j: usize) -> bool { pow_below(self.l1cum[j] - self.l1cum[i], self.n, T::guard_limit()) }
    /// Words of memory held (ring words for checkpoints + i64 increments + i128 L1 counters).
    pub fn memory_bytes(&self) -> usize {
        self.ckpts.len() * self.ckpts[0].len() * std::mem::size_of::<T>() + self.incs.len() * 8 + self.l1cum.len() * 16
    }
}

/// Goldilocks prime field p = 2^64 - 2^32 + 1 (used by Plonky2/3 and several zkVMs). Values in [0, p).
#[derive(Copy, Clone, Default, PartialEq, Debug)]
pub struct Goldilocks(pub u64);
pub const GOLDILOCKS_P: u64 = 0xFFFF_FFFF_0000_0001;
impl Ring for Goldilocks {
    #[inline(always)] fn add(self, o: Self) -> Self { let s = self.0 as u128 + o.0 as u128; Goldilocks(if s >= GOLDILOCKS_P as u128 { (s - GOLDILOCKS_P as u128) as u64 } else { s as u64 }) }
    #[inline(always)] fn mul(self, o: Self) -> Self { Goldilocks(gl_reduce(self.0 as u128 * o.0 as u128)) }
    #[inline(always)] fn neg(self) -> Self { if self.0 == 0 { self } else { Goldilocks(GOLDILOCKS_P - self.0) } }
    fn from_i64(v: i64) -> Self { let r = (v as i128).rem_euclid(GOLDILOCKS_P as i128); Goldilocks(r as u64) }
    fn to_f64(self) -> f64 { if self.0 > GOLDILOCKS_P / 2 { -((GOLDILOCKS_P - self.0) as f64) } else { self.0 as f64 } }
    #[inline(always)] fn is_zero(self) -> bool { self.0 == 0 }
    const BITS: u32 = 64;
    fn guard_limit() -> u128 { (GOLDILOCKS_P as u128 + 1) / 2 }
}
/// Reduce x < 2^128 modulo p = 2^64 - 2^32 + 1 using 2^64 = 2^32 - 1 and 2^96 = -1 (mod p); no division.
#[inline(always)]
fn gl_reduce(x: u128) -> u64 {
    const EPS: u64 = 0xFFFF_FFFF; // 2^32 - 1 = 2^64 mod p
    let lo = x as u64; let hi = (x >> 64) as u64;
    let hi_hi = hi >> 32; let hi_lo = hi & EPS;
    // t0 = lo - hi_hi (mod p)
    let (mut t0, borrow) = lo.overflowing_sub(hi_hi);
    if borrow { t0 = t0.wrapping_sub(EPS); }
    // t1 = hi_lo * (2^32 - 1)
    let t1 = hi_lo * EPS;
    let (mut r, carry) = t0.overflowing_add(t1);
    if carry { r = r.wrapping_add(EPS); }
    if r >= GOLDILOCKS_P { r - GOLDILOCKS_P } else { r }
}

impl Goldilocks {
    /// Centred lift to a signed integer.
    pub fn lift(self) -> i128 { if self.0 > GOLDILOCKS_P / 2 { self.0 as i128 - GOLDILOCKS_P as i128 } else { self.0 as i128 } }
}


// ---------------------------------------------------------------------------------------------
// Compact interval store: dense 64-bit checkpoints, sparse 128-bit checkpoints, varint increments.
// One i128 engine runs; its state truncated to i64 IS the state in Z/2^64 (truncation is a ring
// homomorphism), so the dense checkpoints cost 8 bytes per word. An interval is answered in i64 when its
// own guard certifies 64 bits, otherwise from the sparse i128 checkpoints.
// ---------------------------------------------------------------------------------------------
#[inline] fn zz(v: i64) -> u64 { ((v << 1) ^ (v >> 63)) as u64 }
#[inline] fn unzz(u: u64) -> i64 { ((u >> 1) as i64) ^ -((u & 1) as i64) }
fn put_varint(buf: &mut Vec<u8>, mut u: u64) { while u >= 0x80 { buf.push((u as u8) | 0x80); u >>= 7; } buf.push(u as u8); }
#[inline] fn get_varint(buf: &[u8], pos: &mut usize) -> u64 { let mut u = 0u64; let mut s = 0; loop { let b = buf[*pos]; *pos += 1; u |= ((b & 0x7f) as u64) << s; if b < 0x80 { return u; } s += 7; } }

/// Result of a compact interval query.
#[derive(Debug, Clone, PartialEq)]
pub enum IntervalState { I64(Vec<i64>), I128(Vec<i128>), Uncertified }

pub struct CompactIntervalStore {
    pub d: usize, pub n: usize, pub k64: usize, pub k128: usize,
    eng: SigRing<i128>,
    ck64: Vec<i64>, ck128: Vec<i128>,
    l1ck: Vec<i128>, offs: Vec<u64>, bytes: Vec<u8>,
    len: usize, l1: i128,
}
impl CompactIntervalStore {
    /// `k64` must divide `k128`.
    pub fn new(d: usize, n: usize, k64: usize, k128: usize) -> Self {
        assert!(k64 >= 1 && k128 % k64 == 0);
        let eng: SigRing<i128> = SigRing::new(d, n); let dim = eng.t.len();
        Self { d, n, k64, k128, ck64: vec![0; dim], ck128: vec![0; dim], l1ck: vec![0], offs: vec![0], bytes: Vec::new(), len: 0, l1: 0, eng }
    }
    pub fn len(&self) -> usize { self.len }
    pub fn push(&mut self, inc: &[i64]) {
        let zero = vec![0i64; self.d];
        self.eng.ingest(inc, &zero);
        for &v in inc { put_varint(&mut self.bytes, zz(v)); self.l1 += (v as i128).abs(); }
        self.len += 1;
        if self.len % self.k64 == 0 {
            self.ck64.extend(self.eng.t.iter().map(|&x| x as i64));
            self.l1ck.push(self.l1); self.offs.push(self.bytes.len() as u64);
        }
        if self.len % self.k128 == 0 { self.ck128.extend_from_slice(&self.eng.t); }
    }
    /// Decode increments [a, b) (a must be a multiple of k64 or handled by caller) into `out`.
    fn decode(&self, a: usize, b: usize, out: &mut Vec<i64>) {
        out.clear(); let c = a / self.k64; let mut pos = self.offs[c] as usize;
        for _ in c * self.k64..a { for _ in 0..self.d { get_varint(&self.bytes, &mut pos); } }
        for _ in a..b { for _ in 0..self.d { out.push(unzz(get_varint(&self.bytes, &mut pos))); } }
    }
    fn l1_at(&self, i: usize) -> i128 {
        let c = i / self.k64; let mut tmp = Vec::new(); self.decode(c * self.k64, i, &mut tmp);
        self.l1ck[c] + tmp.iter().map(|&v| (v as i128).abs()).sum::<i128>()
    }
    fn prefix<T: Ring>(&self, i: usize, ck: &[T], k: usize, tmp: &mut Vec<i64>) -> Vec<T> {
        let dim = self.eng.t.len(); let c = i / k;
        let mut e: SigRing<T> = SigRing::new(self.d, self.n);
        e.t.copy_from_slice(&ck[c * dim..(c + 1) * dim]);
        self.decode(c * k, i, tmp); let zero = vec![0i64; self.d];
        for x in tmp.chunks(self.d) { e.ingest(x, &zero); }
        e.t
    }
    /// Exact state of increments [i, j), in the narrowest ring its certificate allows.
    pub fn interval_state(&self, i: usize, j: usize) -> IntervalState {
        assert!(i <= j && j <= self.len);
        let l1 = self.l1_at(j) - self.l1_at(i);
        let (d, n) = (self.d, self.n); let mut tmp = Vec::new();
        if pow_below(l1, n, 1u128 << 63) {
            if j - i <= self.k64 { let mut e: SigRing<i64> = SigRing::new(d, n); let z = vec![0i64; d]; self.decode(i, j, &mut tmp); for x in tmp.chunks(d) { e.ingest(x, &z); } return IntervalState::I64(e.t); }
            let pi = self.prefix::<i64>(i, &self.ck64, self.k64, &mut tmp); let pj = self.prefix::<i64>(j, &self.ck64, self.k64, &mut tmp);
            IntervalState::I64(state_concat(d, n, &state_antipode(d, n, &pi), &pj))
        } else if pow_below(l1, n, 1u128 << 127) {
            if j - i <= self.k128 { let mut e: SigRing<i128> = SigRing::new(d, n); let z = vec![0i64; d]; self.decode(i, j, &mut tmp); for x in tmp.chunks(d) { e.ingest(x, &z); } return IntervalState::I128(e.t); }
            let pi = self.prefix::<i128>(i, &self.ck128, self.k128, &mut tmp); let pj = self.prefix::<i128>(j, &self.ck128, self.k128, &mut tmp);
            IntervalState::I128(state_concat(d, n, &state_antipode(d, n, &pi), &pj))
        } else { IntervalState::Uncertified }
    }
    pub fn memory_bytes(&self) -> usize { self.ck64.len() * 8 + self.ck128.len() * 16 + self.l1ck.len() * 16 + self.offs.len() * 8 + self.bytes.len() }
}
