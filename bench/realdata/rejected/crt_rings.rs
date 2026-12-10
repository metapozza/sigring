//! REJECTED experiment (kept for reproducibility): Mersenne 2^61-1 ring and a two-prime CRT ring
//! (Goldilocks x Mersenne61, ~2^124 headroom). Both are exact (tested against i128), but on a scalar CPU
//! they are slower than i128: on BTC spot (price, flow), d=3, N=4, W=256, mean ns/tick was
//! i64 451, i128 845, Goldilocks (fast reduction) 1179, Mersenne61 1557, CRT2 2178 (results/m2_rings.jsonl).
//! The hypothesis "126 bits at i64 speed" is therefore false here. To rerun, paste this into src/ext.rs
//! and add "mersenne61"/"crt2" arms to m2 in bench/realdata/src/main.rs.

/// Mersenne prime field p = 2^61 - 1 (fast reduction by shifts). Values in [0, p).
#[derive(Copy, Clone, Default, PartialEq, Debug)]
pub struct Mersenne61(pub u64);
pub const MERSENNE61_P: u64 = (1u64 << 61) - 1;
#[inline(always)]
fn m61_reduce(x: u128) -> u64 {
    // x < 2^122: fold twice
    let lo = (x as u64) & MERSENNE61_P; let hi = (x >> 61) as u64;
    let mut r = lo + (hi & MERSENNE61_P) + (hi >> 61);
    r = (r & MERSENNE61_P) + (r >> 61);
    if r >= MERSENNE61_P { r - MERSENNE61_P } else { r }
}
impl Ring for Mersenne61 {
    #[inline(always)] fn add(self, o: Self) -> Self { let s = self.0 + o.0; Mersenne61(if s >= MERSENNE61_P { s - MERSENNE61_P } else { s }) }
    #[inline(always)] fn mul(self, o: Self) -> Self { Mersenne61(m61_reduce(self.0 as u128 * o.0 as u128)) }
    #[inline(always)] fn neg(self) -> Self { if self.0 == 0 { self } else { Mersenne61(MERSENNE61_P - self.0) } }
    fn from_i64(v: i64) -> Self { Mersenne61((v as i128).rem_euclid(MERSENNE61_P as i128) as u64) }
    fn to_f64(self) -> f64 { if self.0 > MERSENNE61_P / 2 { -((MERSENNE61_P - self.0) as f64) } else { self.0 as f64 } }
    #[inline(always)] fn is_zero(self) -> bool { self.0 == 0 }
    const BITS: u32 = 61;
    fn guard_limit() -> u128 { (MERSENNE61_P as u128 + 1) / 2 }
}
impl Mersenne61 {
    /// Centred lift to a signed integer.
    pub fn lift(self) -> i128 { if self.0 > MERSENNE61_P / 2 { self.0 as i128 - MERSENNE61_P as i128 } else { self.0 as i128 } }
}

/// Two-prime residue ring Z/(p1 p2) with p1 = Goldilocks, p2 = 2^61 - 1 (CRT, about 125 bits of modulus).
/// Exact whenever the true value is below (p1 p2 + 1) / 2 in absolute value (about 2^124).
#[derive(Copy, Clone, Default, PartialEq, Debug)]
pub struct Crt2(pub Goldilocks, pub Mersenne61);
impl Ring for Crt2 {
    #[inline(always)] fn add(self, o: Self) -> Self { Crt2(self.0.add(o.0), self.1.add(o.1)) }
    #[inline(always)] fn mul(self, o: Self) -> Self { Crt2(self.0.mul(o.0), self.1.mul(o.1)) }
    #[inline(always)] fn neg(self) -> Self { Crt2(self.0.neg(), self.1.neg()) }
    fn from_i64(v: i64) -> Self { Crt2(Goldilocks::from_i64(v), Mersenne61::from_i64(v)) }
    fn to_f64(self) -> f64 { self.lift() as f64 }
    #[inline(always)] fn is_zero(self) -> bool { self.0.is_zero() && self.1.is_zero() }
    const BITS: u32 = 125;
    fn guard_limit() -> u128 { (GOLDILOCKS_P as u128 * MERSENNE61_P as u128 + 1) / 2 }
}
impl Crt2 {
    /// Centred lift to a signed integer by the Chinese remainder theorem (Garner).
    pub fn lift(self) -> i128 {
        let (p1, p2) = (GOLDILOCKS_P as u128, MERSENNE61_P as u128);
        let (a1, a2) = (self.0 .0 as u128, self.1 .0 as u128);
        // x = a1 + p1 * k, k = (a2 - a1) * inv(p1 mod p2) mod p2
        let inv = crt_inv_p1_mod_p2() as u128;
        let diff = (a2 + p2 - (a1 % p2)) % p2;
        let k = m61_reduce(diff * inv) as u128;
        let x = a1 + p1 * k; // < p1 p2 < 2^125
        let m = p1 * p2;
        if x > m / 2 { x as i128 - m as i128 } else { x as i128 }
    }
}
fn crt_inv_p1_mod_p2() -> u64 {
    // p1^(p2-2) mod p2 by square-and-multiply
    let p2 = MERSENNE61_P; let mut b = GOLDILOCKS_P % p2; let mut e = p2 - 2; let mut r = 1u64;
    while e > 0 { if e & 1 == 1 { r = m61_reduce(r as u128 * b as u128); } b = m61_reduce(b as u128 * b as u128); e >>= 1; }
    r
}
