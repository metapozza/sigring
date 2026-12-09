//! bcx: binomial complexity experiments.
//!
//!   bcx table    words=a,b n=1..2048 kmax=5 witk=3,4 maxwit=3 out=data/table.csv wit=data/witnesses.csv
//!   bcx classes  word=rudin-shapiro k=3,4 n=2049..4096,16384 pformula=rs out=data/extended_rs.csv
//!   bcx validate                      (exhaustive check of Lemma 1 on all short words)
use sigring_binomial::*;
use std::collections::HashMap;
use std::io::Write;

fn kv(args: &[String]) -> HashMap<String, String> {
    args.iter().filter_map(|a| a.split_once('=').map(|(k, v)| (k.to_string(), v.to_string()))).collect()
}
fn parse_ns(s: &str) -> Vec<usize> {
    let mut v = Vec::new();
    for part in s.split(',') {
        if let Some((a, b)) = part.split_once("..") { let (a, b): (usize, usize) = (a.parse().unwrap(), b.parse().unwrap()); v.extend(a..=b); }
        else { v.push(part.parse().unwrap()); }
    }
    v
}
fn parse_list(s: &str) -> Vec<usize> { if s.is_empty() { vec![] } else { s.split(',').map(|x| x.parse().unwrap()).collect() } }

/// Factor complexities known by theorem (used only in `classes` mode, for n beyond the exact table).
fn p_theorem(f: &str, n: usize) -> Option<usize> {
    match f {
        "rs" if n >= 8 => Some(8 * n - 8), // Rudin-Shapiro, Allouche (see METHOD.md)
        "pf" if n >= 7 => Some(4 * n),     // regular paperfolding, Allouche 1992
        _ => None,
    }
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let cmd = args.get(1).map(|s| s.as_str()).unwrap_or("");
    let o = kv(&args[2.min(args.len())..]);
    match cmd {
        "table" => {
            let words: Vec<String> = o.get("words").map(|s| s.split(',').map(String::from).collect()).unwrap_or_else(|| catalog().iter().map(|m| m.name.to_string()).collect());
            let ns = parse_ns(o.get("n").map(|s| s.as_str()).unwrap_or("1..256"));
            let kmax: usize = o.get("kmax").map(|s| s.parse().unwrap()).unwrap_or(5);
            let witk = parse_list(o.get("witk").map(|s| s.as_str()).unwrap_or("3,4"));
            let maxwit: usize = o.get("maxwit").map(|s| s.parse().unwrap()).unwrap_or(3);
            let maxdef: usize = o.get("maxdef").map(|s| s.parse().unwrap()).unwrap_or(usize::MAX);
            let handles: Vec<_> = words.into_iter().map(|w| {
                let (ns, witk) = (ns.clone(), witk.clone()); let maxdef = maxdef;
                std::thread::spawn(move || {
                    let m = by_name(&w); let mut rows = vec![]; let mut wits = vec![];
                    for &n in &ns { let (r, ws) = exact_with(&m, n, kmax, &witk, maxwit, maxdef); rows.push(r); wits.extend(ws); if n % 256 == 0 { eprintln!("{w} n={n}"); } }
                    (rows, wits)
                })
            }).collect();
            let mut rows = vec![]; let mut wits = vec![];
            for h in handles { let (r, w) = h.join().unwrap(); rows.extend(r); wits.extend(w); }
            let out = o.get("out").cloned().unwrap_or("table.csv".into());
            let mut f = std::fs::File::create(&out).unwrap();
            write!(f, "word,n,level_j,windows,p,guard_ok").unwrap(); for k in 1..=kmax { write!(f, ",b{k}").unwrap(); } writeln!(f).unwrap();
            for r in &rows { write!(f, "{},{},{},{},{},{}", r.word, r.n, r.level_j, r.windows, r.p, r.guard_ok).unwrap(); for b in &r.b { write!(f, ",{b}").unwrap(); } writeln!(f).unwrap(); }
            if let Some(wp) = o.get("wit") {
                let mut f = std::fs::File::create(wp).unwrap(); writeln!(f, "word,n,k,u,v").unwrap();
                for w in &wits { writeln!(f, "{},{},{},{},{}", w.word, w.n, w.k, word_string(&w.u), word_string(&w.v)).unwrap(); }
            }
            assert!(rows.iter().all(|r| r.guard_ok), "a window was not certified by the guard");
            eprintln!("wrote {out} ({} rows, {} witnesses)", rows.len(), wits.len());
        }
        "classes" => {
            let m = by_name(o.get("word").expect("word="));
            let ks = parse_list(o.get("k").map(|s| s.as_str()).unwrap_or("3,4"));
            let ns = parse_ns(o.get("n").expect("n="));
            let pf = o.get("pformula").cloned().unwrap_or_default();
            let out = o.get("out").cloned().unwrap_or("classes.csv".into());
            let mut f = std::fs::File::create(&out).unwrap();
            write!(f, "word,n,p_theorem,guard_ok").unwrap(); for k in &ks { write!(f, ",b{k}").unwrap(); } writeln!(f).unwrap();
            for &n in &ns {
                let (b, ok) = classes_only(&m, n, &ks);
                assert!(ok, "guard failed at n={n}");
                let p = p_theorem(&pf, n).map(|x| x.to_string()).unwrap_or_default();
                write!(f, "{},{},{},{}", m.name, n, p, ok).unwrap(); for x in &b { write!(f, ",{x}").unwrap(); } writeln!(f).unwrap();
                if n % 256 == 0 { eprintln!("{} n={n}", m.name); }
            }
            eprintln!("wrote {out}");
        }
        "validate" => {
            for &(d, n, k) in &[(2usize, 12usize, 2usize), (2, 12, 3), (2, 14, 4), (2, 14, 5), (3, 8, 2), (3, 8, 3), (3, 8, 4)] {
                let total = d.pow(n as u32);
                let (mut by_sig, mut by_bin): (HashMap<Vec<i128>, usize>, HashMap<Vec<u128>, usize>) = (HashMap::new(), HashMap::new());
                let mut mism = 0;
                for code in 0..total {
                    let mut u = vec![0usize; n]; let mut c = code; for j in (0..n).rev() { u[j] = c % d; c /= d; }
                    let a = *by_sig.entry(word_state(&u, d, k)).or_insert(code);
                    let b = *by_bin.entry(binomial_vector(&u, d, k)).or_insert(code);
                    if a != b { mism += 1; }
                }
                println!("d={d} n={n} k={k}: words={total} signature-classes={} binomial-classes={} mismatches={mism}", by_sig.len(), by_bin.len());
                assert_eq!(mism, 0);
            }
        }
        _ => { eprintln!("usage: bcx table|classes|validate key=value ..."); std::process::exit(2); }
    }
}
