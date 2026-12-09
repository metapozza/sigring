//! Every claim reproduced here is a published theorem; the computation must agree with all of them.
use sigring_binomial::*;

fn row(name: &str, n: usize, kmax: usize) -> Row { exact(&by_name(name), n, kmax, &[], 0).0 }

/// Lejeune, Leroy, Rigo (JCTA 2020): for n >= 2^k the k-binomial complexity of Thue-Morse is
/// 3*2^k - 3 if n = 0 mod 2^k and 3*2^k - 4 otherwise; for n < 2^k it equals the factor complexity.
#[test]
fn thue_morse_k_binomial_theorem() {
    for n in 1..=300 {
        let r = row("thue-morse", n, 5);
        for k in 1..=5usize {
            let pk = 1usize << k;
            let want = if n < pk { r.p } else if n % pk == 0 { 3 * pk - 3 } else { 3 * pk - 4 };
            assert_eq!(r.b[k - 1], want, "thue-morse n={n} k={k}");
        }
    }
}
/// Rigo, Salimov (TCS 2015): for k >= 2 the k-binomial complexity of a Sturmian word is n+1.
#[test]
fn fibonacci_sturmian() {
    for n in 1..=400 { let r = row("fibonacci", n, 5); assert_eq!(r.p, n + 1); for k in 2..=5 { assert_eq!(r.b[k - 1], n + 1, "n={n} k={k}"); } }
}
/// Lejeune, Rigo, Rosenfeld (2020): for k >= 2 the k-binomial complexity of Tribonacci is 2n+1.
#[test]
fn tribonacci() {
    for n in 1..=200 { let r = row("tribonacci", n, 4); assert_eq!(r.p, 2 * n + 1); for k in 2..=4 { assert_eq!(r.b[k - 1], 2 * n + 1, "n={n} k={k}"); } }
}
/// Factor complexity of Rudin-Shapiro: p(n) = 8n - 8 for n >= 8 (Allouche).
#[test]
fn rudin_shapiro_factor_complexity() {
    for n in 8..=400 { assert_eq!(row("rudin-shapiro", n, 1).p, 8 * n - 8, "n={n}"); }
}
/// Factor complexity of the regular paperfolding word: p(n) = 4n for n >= 7 (Allouche 1992).
#[test]
fn paperfolding_factor_complexity() {
    for n in 7..=400 { assert_eq!(row("paperfolding", n, 1).p, 4 * n, "n={n}"); }
}
