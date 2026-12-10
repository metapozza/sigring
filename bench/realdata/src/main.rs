//! Large-scale moat benchmarks for sigring on real market data.
//! Every series is read from data/<name>.bin (exact integers produced by `convert`).
use sigring::*;
use std::io::Write;
use std::time::Instant;

// ------------------------------------------------------------------ data
struct Series { name: String, kind: String, cols: usize, raw: Vec<i64> }
fn load_rows(name: &str, max_rows: usize) -> Series {
    use std::io::Read;
    let meta = std::fs::read_to_string(format!("data/{name}.json")).unwrap();
    let kind = if meta.contains("\"kind\":\"trades\"") { "trades" } else { "quotes" }.to_string();
    let cols = if kind == "trades" { 4 } else { 5 };
    let mut f = std::fs::File::open(format!("data/{name}.bin")).unwrap();
    let total = f.metadata().unwrap().len() as usize / 8 / cols;
    let rows = total.min(max_rows);
    let mut raw = vec![0i64; rows * cols];
    let mut chunk = vec![0u8; 1 << 22]; let mut filled = 0usize;
    while filled < raw.len() {
        let want = ((raw.len() - filled) * 8).min(chunk.len());
        f.read_exact(&mut chunk[..want]).unwrap();
        for (k, c) in chunk[..want].chunks_exact(8).enumerate() { raw[filled + k] = i64::from_le_bytes(c.try_into().unwrap()); }
        filled += want / 8;
    }
    Series { name: name.into(), kind, cols, raw }
}
fn gcd(a: i64, b: i64) -> i64 { let (mut a, mut b) = (a.abs(), b.abs()); while b != 0 { let t = a % b; a = b; b = t; } a }
/// Integer increments for a path. Units: price in ticks (gcd of all prices), qty in lots (gcd), time in ms (or us).
fn increments(s: &Series, path: &str, max: usize) -> (usize, Vec<i64>, String) {
    let c = s.cols; let n = (s.raw.len() / c).min(max + 1);
    let r = |i: usize, j: usize| s.raw[i * c + j];
    let (mut gp, mut gq) = (0i64, 0i64);
    for i in 0..n { if s.kind == "trades" { gp = gcd(gp, r(i, 1)); gq = gcd(gq, r(i, 2)); } else { gp = gcd(gp, r(i, 1)); gp = gcd(gp, r(i, 2)); gq = gcd(gq, r(i, 3)); gq = gcd(gq, r(i, 4)); } }
    let gp = gp.max(1); let gq = gq.max(1);
    let tdiv = if path.ends_with("_us") { 1 } else { 1000 };
    let base = path.trim_end_matches("_us");
    let d = match base { "mt" => 2, "fl" => 3, "flt" => 4, "c2" => 2, "c3" => 3, "c4" => 4, "c5" => 5, "c6" => 6, _ => panic!("path") };
    let mut v = Vec::with_capacity((n - 1) * d);
    for i in 1..n {
        let dt = r(i, 0) / tdiv - r(i - 1, 0) / tdiv;
        if s.kind == "trades" {
            let dp = (r(i, 1) - r(i - 1, 1)) / gp; let fq = r(i, 3) * r(i, 2) / gq;
            let all = [dp, fq, r(i, 2) / gq, dt, 1, (r(i, 1) - r(i - 1, 1)).signum()];
            match base { "mt" => v.extend_from_slice(&[dp, dt]), "fl" => v.extend_from_slice(&[dp, fq, dt]), "flt" => v.extend_from_slice(&[dp, fq, r(i, 2) / gq, dt]), _ => v.extend_from_slice(&all[..d]) }
        } else {
            let dm = ((r(i, 1) + r(i, 2)) - (r(i - 1, 1) + r(i - 1, 2))) / gp; // half-ticks
            let (db, da) = ((r(i, 3) - r(i - 1, 3)) / gq, (r(i, 4) - r(i - 1, 4)) / gq);
            match base { "mt" => v.extend_from_slice(&[dm, dt]), "fl" => v.extend_from_slice(&[dm, db, da]), _ => v.extend_from_slice(&[dm, db, da, dt]) }
        }
    }
    let units = format!("price tick={gp}e-8-scale-units, qty lot={gq}, time={}", if tdiv == 1 { "us" } else { "ms" });
    (d, v, units)
}

// ------------------------------------------------------------------ helpers
fn q(v: &mut Vec<f64>, p: f64) -> f64 { if v.is_empty() { return f64::NAN; } v.sort_by(|a, b| a.partial_cmp(b).unwrap()); v[((v.len() - 1) as f64 * p).round() as usize] }
fn level_off(d: usize, n: usize) -> Vec<usize> { let mut o = vec![0; n + 1]; let mut s = 1; for k in 1..=n { s *= d; o[k] = o[k - 1] + s; } o }
fn scale_rel_err(f: &[f64], e: &[i128], lo: usize, hi: usize) -> f64 {
    let sc = e[lo..hi].iter().fold(0.0f64, |m, &x| m.max((x as f64).abs()));
    if sc == 0.0 { return 0.0; }
    f[lo..hi].iter().zip(e[lo..hi].iter()).fold(0.0f64, |m, (&a, &b)| m.max((a - b as f64).abs())) / sc
}
fn args() -> Vec<String> { std::env::args().collect() }

/// Float two-stack sliding window (SWAG, Tangwongsan et al.): the standard exact-ish float alternative.
struct TwoStack { d: usize, n: usize, back: SigRing<f64>, back_items: Vec<Vec<i64>>, front: Vec<Vec<f64>>, tmp: SigRing<f64> }
impl TwoStack {
    fn new(d: usize, n: usize) -> Self { Self { d, n, back: SigRing::new(d, n), back_items: vec![], front: vec![], tmp: SigRing::new(d, n) } }
    fn push(&mut self, x: &[i64]) { let z = vec![0i64; self.d]; self.back.ingest(x, &z); self.back_items.push(x.to_vec()); }
    fn pop(&mut self) {
        if self.front.is_empty() {
            // flip: suffix aggregates of the back items, oldest on top
            let z = vec![0i64; self.d];
            for v in self.tmp.t.iter_mut() { *v = 0.0; }
            for x in self.back_items.iter().rev() { let neg: Vec<i64> = x.iter().map(|&a| -a).collect(); self.tmp.ingest(&z, &neg); self.front.push(self.tmp.t.clone()); }
            self.back_items.clear(); for v in self.back.t.iter_mut() { *v = 0.0; }
        }
        self.front.pop();
    }
    fn query(&self) -> Vec<f64> { match self.front.last() { Some(f) => state_concat(self.d, self.n, f, &self.back.t), None => self.back.t.clone() } }
    fn mem_bytes(&self) -> usize { (self.front.capacity() * self.back.t.len() + self.back.t.len() * 2) * 8 + self.back_items.capacity() * self.d * 8 }
}

// ------------------------------------------------------------------ M1 + M4: exactness, certificate coverage
fn m1(name: &str, path: &str, n: usize, w: usize, max: usize) {
    let s = load_rows(name, max + 1); let (d, inc, units) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut e: SigRing<i128> = SigRing::new(d, n); let mut f: SigRing<f64> = SigRing::new(d, n);
    let off = level_off(d, n); let z = vec![0i64; d];
    let (mut wins, mut c128, mut c64, mut cgl, mut c68) = (0u64, 0u64, 0u64, 0u64, 0u64);
    let mut errs: Vec<f64> = Vec::with_capacity(t); let mut err2: Vec<f64> = vec![]; let mut errtop: Vec<f64> = vec![];
    let thr = [1e-15, 1e-12, 1e-9, 1e-6, 1e-3, 1.0]; let mut above = [0u64; 6];
    let mut hist = [0u64; 40]; // log10 bins from -20 to +20
    let mut first_bad = -1i64; let mut maxerr = 0.0f64; let mut argmax = 0usize;
    let stride = (t / 3000).max(1);
    let mut trace = std::fs::File::create(format!("results/m1trace_{name}_{path}_N{n}_W{w}.csv")).unwrap();
    writeln!(trace, "tick,err,l1_bits").unwrap();
    let lim68: u128 = 1u128 << 67;
    for k in 0..t {
        let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] };
        e.ingest(x, o); f.ingest(x, o);
        if k + 1 < w { continue; }
        wins += 1;
        let g128 = e.guard_ok(); if pow_below(e.l1, n, 1u128 << 63) { c64 += 1; } if pow_below(e.l1, n, (GOLDILOCKS_P as u128 + 1) / 2) { cgl += 1; } if pow_below(e.l1, n, lim68) { c68 += 1; }
        if !g128 { continue; } c128 += 1;
        let er = scale_rel_err(&f.t, &e.t, 0, off[n]);
        if er > maxerr { maxerr = er; argmax = k; }
        for (i, &th) in thr.iter().enumerate() { if er > th { above[i] += 1; } }
        if er > 1e-6 && first_bad < 0 { first_bad = k as i64; }
        let b = if er <= 0.0 { 0 } else { ((er.log10() + 20.0).floor().clamp(0.0, 39.0)) as usize }; hist[b] += 1;
        errs.push(er);
        if k % 7 == 0 { err2.push(scale_rel_err(&f.t, &e.t, off[1], off[2])); errtop.push(scale_rel_err(&f.t, &e.t, off[n - 1], off[n])); }
        if k % stride == 0 { writeln!(trace, "{k},{er:e},{:.2}", if e.l1 > 1 { n as f64 * (e.l1 as f64).log2() } else { 0.0 }).unwrap(); }
    }
    let zero = errs.iter().filter(|&&x| x == 0.0).count();
    let mut ec = errs.clone();
    println!("{{\"exp\":\"m1\",\"series\":\"{name}\",\"path\":\"{path}\",\"units\":\"{units}\",\"d\":{d},\"N\":{n},\"W\":{w},\"ticks\":{t},\"windows\":{wins},\"cert_i128\":{c128},\"cert_i64\":{c64},\"cert_goldilocks\":{cgl},\"cert_68bit\":{c68},\"exact_zero_err\":{zero},\"err_p50\":{:e},\"err_p90\":{:e},\"err_p99\":{:e},\"err_p999\":{:e},\"err_max\":{maxerr:e},\"argmax_tick\":{argmax},\"first_bad_1e-6\":{first_bad},\"above\":{:?},\"thresholds\":{:?},\"lvl2_err_p99\":{:e},\"lvl2_err_max\":{:e},\"top_err_p99\":{:e},\"top_err_max\":{:e},\"hist_log10_from_-20\":{:?}}}",
        q(&mut ec, 0.5), q(&mut ec, 0.9), q(&mut ec, 0.99), q(&mut ec, 0.999), above, thr, q(&mut err2.clone(), 0.99), err2.iter().cloned().fold(0.0, f64::max), q(&mut errtop.clone(), 0.99), errtop.iter().cloned().fold(0.0, f64::max), hist);
}

// ------------------------------------------------------------------ M2: throughput, tail latency, memory
fn m2(name: &str, path: &str, n: usize, w: usize, max: usize, method: &str) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d; let z = vec![0i64; d];
    let mut lat: Vec<f64> = Vec::with_capacity(t);
    let mut mem = 0usize; let mut sink = 0.0f64;
    let t_all = Instant::now();
    macro_rules! run_ring { ($T:ty) => {{
        let mut e: SigRing<$T> = SigRing::new(d, n);
        for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] };
            let t0 = Instant::now(); e.ingest(x, o); lat.push(t0.elapsed().as_nanos() as f64); }
        sink += e.t[0].to_f64(); mem = e.t.len() * std::mem::size_of::<$T>() * 3 + w * d * 8; // state + 2 scratch + window buffer
    }}}
    match method {
        "i64" => run_ring!(i64), "i128" => run_ring!(i128), "f64fused" => run_ring!(f64), "goldilocks" => run_ring!(Goldilocks),
        "twostack" => { let mut ts = TwoStack::new(d, n); let mut peak = 0;
            for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let t0 = Instant::now(); ts.push(x); if k >= w { ts.pop(); } let qv = ts.query(); lat.push(t0.elapsed().as_nanos() as f64); sink += qv[0]; peak = peak.max(ts.mem_bytes()); }
            mem = peak; }
        "recompute" => { let mut e: SigRing<f64> = SigRing::new(d, n);
            for k in 0..t { let t0 = Instant::now(); for v in e.t.iter_mut() { *v = 0.0; } let st = (k + 1).saturating_sub(w); for j in st..=k { e.ingest(&inc[j * d..(j + 1) * d], &z); } lat.push(t0.elapsed().as_nanos() as f64); sink += e.t[0]; }
            mem = e.t.len() * 8 * 3 + w * d * 8; }
        _ => panic!() }
    let total = t_all.elapsed().as_secs_f64();
    let mean = lat.iter().sum::<f64>() / lat.len() as f64;
    let mut l = lat;
    println!("{{\"exp\":\"m2\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"W\":{w},\"method\":\"{method}\",\"ticks\":{t},\"ns_mean\":{mean:.1},\"ns_p50\":{:.0},\"ns_p99\":{:.0},\"ns_p999\":{:.0},\"ns_p9999\":{:.0},\"ns_max\":{:.0},\"wall_s\":{total:.2},\"mem_bytes\":{mem},\"sink\":{}}}",
        q(&mut l, 0.5), q(&mut l, 0.99), q(&mut l, 0.999), q(&mut l, 0.9999), l.last().unwrap(), if sink.is_finite() { 0 } else { 1 });
}

// ------------------------------------------------------------------ M3 export increments for the C/wasm determinism harness
fn export(name: &str, path: &str, max: usize, out: &str) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s);
    let mut f = std::io::BufWriter::new(std::fs::File::create(out).unwrap());
    for x in &inc { f.write_all(&x.to_le_bytes()).unwrap(); }
    eprintln!("exported {} increments of d={d}", inc.len() / d);
}
/// M3 in Rust: hash every window state from several exact computations; must all agree.
fn m3rust(name: &str, path: &str, n: usize, w: usize, max: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d; let z = vec![0i64; d];
    let fnv = |h: &mut u64, v: &[i64]| { for x in v { for b in x.to_le_bytes() { *h ^= b as u64; *h = h.wrapping_mul(1099511628211); } } };
    let mut a: SigRing<i64> = SigRing::new(d, n); let mut b: SigRing<i64> = SigRing::new(d, n); let mut g: SigRing<Goldilocks> = SigRing::new(d, n);
    let mut fz: SigRing<f64> = SigRing::new(d, n); let mut fn_: SigRing<f64> = SigRing::new(d, n);
    let (mut ha, mut hb, mut hg) = (1469598103934665603u64, 1469598103934665603u64, 1469598103934665603u64);
    let (mut float_diff, mut maxd, mut certified) = (0u64, 0.0f64, 0u64);
    for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] };
        a.ingest(x, o); b.ingest_naive(x, o); g.ingest(x, o); fz.ingest(x, o); fn_.ingest_naive(x, o);
        fnv(&mut ha, &a.t); fnv(&mut hb, &b.t);
        if a.guard_ok() { certified += 1; let gl: Vec<i64> = g.t.iter().map(|v| v.lift() as i64).collect(); fnv(&mut hg, &gl); } else { fnv(&mut hg, &a.t); }
        if fz.t.iter().zip(fn_.t.iter()).any(|(p, q)| p.to_bits() != q.to_bits()) { float_diff += 1; let sc = fz.t.iter().fold(0.0f64, |m, &v| m.max(v.abs())).max(1.0); maxd = maxd.max(fz.t.iter().zip(fn_.t.iter()).fold(0.0f64, |m, (p, q)| m.max((p - q).abs())) / sc); }
    }
    println!("{{\"exp\":\"m3rust\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"W\":{w},\"ticks\":{t},\"hash_horner_i64\":\"{ha:016x}\",\"hash_naive_i64\":\"{hb:016x}\",\"hash_goldilocks_lift\":\"{hg:016x}\",\"i64_certified\":{certified},\"float_horner_vs_naive_windows_bitdiff\":{float_diff},\"float_horner_vs_naive_max_scale_rel_diff\":{maxd:e}}}");
}

// ------------------------------------------------------------------ M5: interval queries over long histories
fn m5(name: &str, path: &str, n: usize, max: usize, nq: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut ck: CheckpointPrefixStore<i128> = CheckpointPrefixStore::new(d, n, 64);
    let mut fpre: Vec<f64> = Vec::with_capacity((t + 1) * level_off(d, n)[n]); let mut fr: SigRing<f64> = SigRing::new(d, n); let z = vec![0i64; d];
    let dim = level_off(d, n)[n]; fpre.extend_from_slice(&fr.t);
    for k in 0..t { let x = &inc[k * d..(k + 1) * d]; ck.push(x); fr.ingest(x, &z); fpre.extend_from_slice(&fr.t); }
    let mut seed = 99u64; let mut rnd = || { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); (seed >> 11) as f64 / (1u64 << 53) as f64 };
    let mut out = std::fs::File::create(format!("results/m5_{name}_{path}_N{n}.csv")).unwrap();
    writeln!(out, "len,start,certified,err_float_inverse,err_float_recompute,us_exact,us_float_inverse,us_float_recompute").unwrap();
    for _ in 0..nq {
        let len = (10f64.powf(1.0 + rnd() * ((t as f64).log10() - 1.0))) as usize; let len = len.clamp(10, t - 1);
        let i = ((t - len) as f64 * rnd()) as usize; let j = i + len;
        let t0 = Instant::now(); let ex = ck.interval_state(i, j); let us_e = t0.elapsed().as_nanos() as f64 / 1e3;
        let cert = ck.interval_guard_ok(i, j);
        let t1 = Instant::now(); let fi = state_concat(d, n, &state_antipode(d, n, &fpre[i * dim..(i + 1) * dim]), &fpre[j * dim..(j + 1) * dim]); let us_i = t1.elapsed().as_nanos() as f64 / 1e3;
        let (err_r, us_r) = if len <= 200_000 { let t2 = Instant::now(); let mut r: SigRing<f64> = SigRing::new(d, n); for k in i..j { r.ingest(&inc[k * d..(k + 1) * d], &z); } let us = t2.elapsed().as_nanos() as f64 / 1e3; (if cert { scale_rel_err(&r.t, &ex, 0, dim) } else { f64::NAN }, us) } else { (f64::NAN, f64::NAN) };
        let err_i = if cert { scale_rel_err(&fi, &ex, 0, dim) } else { f64::NAN };
        writeln!(out, "{len},{i},{},{err_i:e},{err_r:e},{us_e:.2},{us_i:.2},{us_r:.2}", cert as u8).unwrap();
    }
    println!("{{\"exp\":\"m5\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"ticks\":{t},\"queries\":{nq},\"ckpt_bytes\":{},\"float_prefix_bytes\":{}}}", ck.memory_bytes(), fpre.len() * 8);
}

// ------------------------------------------------------------------ M6: export windows for log-signature comparison
fn m6(name: &str, path: &str, n: usize, w: usize, max: usize, nwin: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut e: SigRing<i128> = SigRing::new(d, n); let z = vec![0i64; d];
    let stride = ((t - w) / nwin).max(1);
    let mut fi = std::io::BufWriter::new(std::fs::File::create(format!("results/m6_{name}_{path}_N{n}_W{w}.incs")).unwrap());
    let mut fl = std::io::BufWriter::new(std::fs::File::create(format!("results/m6_{name}_{path}_N{n}_W{w}.logs")).unwrap());
    let mut cnt = 0;
    for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] }; e.ingest(x, o);
        if k + 1 >= w && (k + 1 - w) % stride == 0 && cnt < nwin && e.log_guard_ok() {
            for v in &inc[(k + 1 - w) * d..(k + 1) * d] { fi.write_all(&v.to_le_bytes()).unwrap(); }
            for v in e.log_signature_expanded_exact(1.0).iter().chain(e.log_signature_expanded(1.0).iter()) { fl.write_all(&v.to_le_bytes()).unwrap(); }
            cnt += 1; } }
    println!("{{\"exp\":\"m6\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"W\":{w},\"windows\":{cnt}}}");
}


// ------------------------------------------------------------------ M7: export exact vs float features for the signal-impact study
fn m7(name: &str, path: &str, n: usize, w: usize, max: usize, stride: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut e: SigRing<i128> = SigRing::new(d, n); let mut f: SigRing<f64> = SigRing::new(d, n); let z = vec![0i64; d];
    let dim = level_off(d, n)[n];
    let mut out = std::io::BufWriter::new(std::fs::File::create(format!("results/m7_{name}_{path}_N{n}_W{w}.bin")).unwrap());
    let mut level: i64 = 0; let mut rows = 0u64; let mut cert = 0u64;
    for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] };
        e.ingest(x, o); f.ingest(x, o); level += x[0];
        if k + 1 >= w && k % stride == 0 {
            let g = e.guard_ok() as u8 as f64; if g > 0.0 { cert += 1; }
            let ex = e.signature(1.0); let fl = f.signature(1.0);
            for v in [k as f64, level as f64, g].iter().chain(ex.iter()).chain(fl.iter()) { out.write_all(&v.to_le_bytes()).unwrap(); }
            rows += 1; } }
    println!("{{\"exp\":\"m7\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"W\":{w},\"stride\":{stride},\"rows\":{rows},\"dim\":{dim},\"certified\":{cert}}}");
}

// ------------------------------------------------------------------ coverage of the certificate per ring width (no signature needed)
fn cov(name: &str, path: &str, n: usize, w: usize, max: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let lims: [(&str, u128); 4] = [("i64", 1u128 << 63), ("goldilocks", (GOLDILOCKS_P as u128 + 1) / 2), ("bits68", 1u128 << 67), ("i128", 1u128 << 127)];
    let mut cnt = [0u64; 4]; let mut wins = 0u64; let mut l1: i128 = 0;
    for k in 0..t { for c in 0..d { l1 += (inc[k * d + c] as i128).abs(); if k >= w { l1 -= (inc[(k - w) * d + c] as i128).abs(); } }
        if k + 1 < w { continue; } wins += 1;
        for (i, (_, lim)) in lims.iter().enumerate() { if pow_below(l1, n, *lim) { cnt[i] += 1; } } }
    let parts: Vec<String> = lims.iter().zip(cnt.iter()).map(|((nm, _), c)| format!("\"{nm}\":{c}")).collect();
    println!("{{\"exp\":\"cov\",\"series\":\"{name}\",\"path\":\"{path}\",\"N\":{n},\"W\":{w},\"windows\":{wins},{}}}", parts.join(","));
}

// ------------------------------------------------------------------ M7b: features for normalisation / log-signature study
// row = [k, price level, i128 certified, log certified, L1 of window, exact sig, f64-fused sig, exact log (integer-first), f64 log of f64-fused sig]
fn m7b(name: &str, path: &str, n: usize, w: usize, max: usize, stride: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut e: SigRing<i128> = SigRing::new(d, n); let mut f: SigRing<f64> = SigRing::new(d, n); let z = vec![0i64; d];
    let dim = level_off(d, n)[n];
    let mut out = std::io::BufWriter::new(std::fs::File::create(format!("results/m7b_{name}_{path}_N{n}_W{w}.bin")).unwrap());
    let mut level: i64 = 0; let mut rows = 0u64; let mut lcert = 0u64;
    for k in 0..t { let x = &inc[k * d..(k + 1) * d]; let o = if k >= w { &inc[(k - w) * d..(k - w + 1) * d] } else { &z[..] };
        e.ingest(x, o); f.ingest(x, o); level += x[0];
        if k + 1 >= w && k % stride == 0 {
            let g = e.guard_ok() as u8 as f64; let lg = e.log_guard_ok(); if lg { lcert += 1; }
            let ex = e.signature(1.0); let fl = f.signature(1.0);
            let exl = if lg { e.log_signature_expanded_exact(1.0) } else { e.log_signature_expanded(1.0) };
            let fll = tensor_log(d, n, &fl);
            for v in [k as f64, level as f64, g, lg as u8 as f64, e.l1 as f64].iter().chain(ex.iter()).chain(fl.iter()).chain(exl.iter()).chain(fll.iter()) { out.write_all(&v.to_le_bytes()).unwrap(); }
            rows += 1; } }
    println!("{{\"exp\":\"m7b\",\"series\":\"{name}\",\"path\":\"{path}\",\"d\":{d},\"N\":{n},\"W\":{w},\"stride\":{stride},\"rows\":{rows},\"dim\":{dim},\"log_certified\":{lcert}}}");
}

// ------------------------------------------------------------------ M9: compact interval store vs CheckpointPrefixStore
fn m9(name: &str, path: &str, n: usize, max: usize, nq: usize) {
    let s = load_rows(name, max + 1); let (d, inc, _) = increments(&s, path, max); drop(s); let t = inc.len() / d;
    let mut seed = 4242u64; let mut rnd = || { seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407); (seed >> 11) as f64 / (1u64 << 53) as f64 };
    let qs: Vec<(usize, usize)> = (0..nq).map(|_| { let len = (10f64.powf(1.0 + rnd() * ((t as f64).log10() - 1.0))) as usize; let len = len.clamp(10, t - 1); let i = ((t - len) as f64 * rnd()) as usize; (i, i + len) }).collect();
    let t0 = Instant::now(); let mut base: CheckpointPrefixStore<i128> = CheckpointPrefixStore::new(d, n, 64); for k in 0..t { base.push(&inc[k * d..(k + 1) * d]); } let b_build = t0.elapsed().as_secs_f64();
    let mut lat_b: Vec<f64> = vec![]; let mut ref_states = Vec::with_capacity(nq);
    for &(i, j) in &qs { let q0 = Instant::now(); let r = base.interval_state(i, j); lat_b.push(q0.elapsed().as_nanos() as f64 / 1e3); ref_states.push((r, base.interval_guard_ok(i, j))); }
    println!("{{\"exp\":\"m9\",\"series\":\"{name}\",\"path\":\"{path}\",\"store\":\"CheckpointPrefixStore<i128> k=64\",\"events\":{t},\"bytes\":{},\"bytes_per_event\":{:.2},\"build_s\":{b_build:.2},\"q_us_p50\":{:.1},\"q_us_p99\":{:.1},\"mismatch\":0}}",
        base.memory_bytes(), base.memory_bytes() as f64 / t as f64, q(&mut lat_b.clone(), 0.5), q(&mut lat_b, 0.99));
    drop(base);
    for &(k64, k128) in &[(64usize, 64usize), (32, 256), (64, 256), (32, 1024), (64, 1024), (64, 4096), (128, 4096), (256, 8192)] {
        let t0 = Instant::now(); let mut c = CompactIntervalStore::new(d, n, k64, k128); for k in 0..t { c.push(&inc[k * d..(k + 1) * d]); } let build = t0.elapsed().as_secs_f64();
        let (mut mism, mut n64, mut n128, mut nunc) = (0, 0, 0, 0); let mut lat: Vec<f64> = vec![];
        for (qi, &(i, j)) in qs.iter().enumerate() {
            let q0 = Instant::now(); let r = c.interval_state(i, j); lat.push(q0.elapsed().as_nanos() as f64 / 1e3);
            let (ex, cert) = &ref_states[qi];
            match r { IntervalState::I64(v) => { n64 += 1; if v.iter().zip(ex.iter()).any(|(a, b)| *a as i128 != *b) { mism += 1; } }
                      IntervalState::I128(v) => { n128 += 1; if &v != ex { mism += 1; } }
                      IntervalState::Uncertified => { nunc += 1; if *cert { mism += 1; } } }
        }
        println!("{{\"exp\":\"m9\",\"series\":\"{name}\",\"path\":\"{path}\",\"store\":\"Compact k64={k64} k128={k128}\",\"events\":{t},\"bytes\":{},\"bytes_per_event\":{:.2},\"build_s\":{build:.2},\"q_us_p50\":{:.1},\"q_us_p99\":{:.1},\"answered_i64\":{n64},\"answered_i128\":{n128},\"uncertified\":{nunc},\"mismatch\":{mism}}}",
            c.memory_bytes(), c.memory_bytes() as f64 / t as f64, q(&mut lat.clone(), 0.5), q(&mut lat, 0.99));
    }
}

fn main() {
    let a = args(); let p = |i: usize| a[i].clone(); let u = |i: usize| a[i].parse::<usize>().unwrap();
    match a[1].as_str() {
        "m1" => m1(&p(2), &p(3), u(4), u(5), u(6)),
        "m2" => m2(&p(2), &p(3), u(4), u(5), u(6), &p(7)),
        "export" => export(&p(2), &p(3), u(4), &p(5)),
        "m3" => m3rust(&p(2), &p(3), u(4), u(5), u(6)),
        "m5" => m5(&p(2), &p(3), u(4), u(5), u(6)),
        "m6" => m6(&p(2), &p(3), u(4), u(5), u(6), u(7)),
        "cov" => cov(&p(2), &p(3), u(4), u(5), u(6)),
        "m7" => m7(&p(2), &p(3), u(4), u(5), u(6), u(7)),
        "m9" => m9(&p(2), &p(3), u(4), u(5), u(6)),
        "m7b" => m7b(&p(2), &p(3), u(4), u(5), u(6), u(7)),
        _ => panic!(),
    }
}
