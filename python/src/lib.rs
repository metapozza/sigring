use numpy::{PyArray1, PyArray2, PyReadonlyArray1, PyReadonlyArray2, IntoPyArray};
use pyo3::prelude::*;
use pyo3::exceptions::PyValueError;
use sigring::{SigRing, LogSigPrep, CompactIntervalStore, IntervalState, PrefixStore};

/// FNV-1a 64-bit, used for cross-machine fingerprints of the window states.
fn fnv(mut h: u64, bytes: &[u8]) -> u64 { for b in bytes { h ^= *b as u64; h = h.wrapping_mul(0x100000001b3); } h }
const FNV0: u64 = 0xcbf29ce484222325;

enum Eng { I64(SigRing<i64>), I128(SigRing<i128>) }

#[pyclass(module = "sigring")]
struct WindowSig {
    eng: Eng, prep: LogSigPrep, d: usize, w: usize, scale: f64,
    ring: Vec<i64>, head: usize, filled: usize,
}
impl WindowSig {
    fn step(&mut self, inc: &[i64]) {
        let d = self.d; let h = self.head;
        let old: Vec<i64> = self.ring[h * d..(h + 1) * d].to_vec();
        self.ring[h * d..(h + 1) * d].copy_from_slice(inc);
        self.head = (h + 1) % self.w; if self.filled < self.w { self.filled += 1; }
        match &mut self.eng { Eng::I64(e) => e.ingest(inc, &old), Eng::I128(e) => e.ingest(inc, &old) }
    }
    fn sig_vec(&self) -> Vec<f64> { match &self.eng { Eng::I64(e) => e.signature(self.scale), Eng::I128(e) => e.signature(self.scale) } }
    fn readout(&self, kind: u8) -> Vec<f64> {
        let s = self.sig_vec();
        if kind == 0 { return s; }
        let ex = if kind >= 4 { match &self.eng { Eng::I64(e) => e.log_signature_expanded_exact(self.scale), Eng::I128(e) => e.log_signature_expanded_exact(self.scale) } }
                 else { sigring::tensor_log(self.d, self.n(), &s) };
        match kind { 1 | 4 => ex, 2 | 5 => self.prep.lyndon_word_coefs(&ex), _ => self.prep.bracket_coords(&ex) }
    }
    fn n(&self) -> usize { match &self.eng { Eng::I64(e) => e.n, Eng::I128(e) => e.n } }
    fn out_len(&self, kind: u8) -> usize { let (d, n) = (self.d, self.n()); match kind { 0 | 1 | 4 => { let mut s = 0; let mut p = 1; for _ in 0..n { p *= d; s += p; } s } _ => self.prep.len() } }
}
fn kind_of(s: &str) -> PyResult<u8> { Ok(match s { "sig" => 0, "logsig_expanded" => 1, "logsig_words" => 2, "logsig_brackets" => 3,
    "logsig_expanded_exact" => 4, "logsig_words_exact" => 5, "logsig_brackets_exact" => 6,
    _ => return Err(PyValueError::new_err("readout must be sig|logsig_expanded|logsig_words|logsig_brackets (append _exact to a logsig readout for the exact integer-first log)")) }) }

#[pymethods]
impl WindowSig {
    /// d: dimension, n: depth, window: number of increments in the window, scale: increment integer units per 1.0 real unit, bits: 64 or 128
    #[new]
    #[pyo3(signature=(d, n, window, scale=1.0, bits=64))]
    fn new(d: usize, n: usize, window: usize, scale: f64, bits: u32) -> PyResult<Self> {
        let eng = match bits { 64 => Eng::I64(SigRing::new(d, n)), 128 => Eng::I128(SigRing::new(d, n)), _ => return Err(PyValueError::new_err("bits must be 64 or 128")) };
        Ok(Self { eng, prep: LogSigPrep::new(d, n), d, w: window, scale, ring: vec![0; d * window], head: 0, filled: 0 })
    }
    /// Push one integer increment (length d).
    fn push(&mut self, inc: PyReadonlyArray1<i64>) -> PyResult<()> {
        let s = inc.as_slice()?; if s.len() != self.d { return Err(PyValueError::new_err("bad length")); }
        self.step(s); Ok(())
    }
    /// Push a (T,d) int64 array; returns an array of readouts, one every `stride` ticks once the window is full.
    #[pyo3(signature=(incs, readout="sig", stride=1))]
    fn push_batch<'py>(&mut self, py: Python<'py>, incs: PyReadonlyArray2<i64>, readout: &str, stride: usize) -> PyResult<Bound<'py, PyArray2<f64>>> {
        let kind = kind_of(readout)?; let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let stride = stride.max(1); let l = self.out_len(kind);
        let mut out: Vec<f64> = Vec::new(); let mut rows = 0usize; let mut cnt = 0usize;
        let mut tmp = vec![0i64; self.d];
        py.allow_threads(|| {});
        for r in a.rows() {
            for (i, v) in r.iter().enumerate() { tmp[i] = *v; }
            self.step(&tmp);
            if self.filled == self.w { if cnt % stride == 0 { out.extend(self.readout(kind)); rows += 1; } cnt += 1; }
        }
        let arr = numpy::ndarray::Array2::from_shape_vec((rows, l), out).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(arr.into_pyarray(py))
    }
    /// Push only (no readout) a (T,d) int64 array: pure-ingest throughput path.
    fn ingest_batch(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<()> {
        let a = incs.as_array(); let mut tmp = vec![0i64; self.d];
        for r in a.rows() { for (i, v) in r.iter().enumerate() { tmp[i] = *v; } self.step(&tmp); } Ok(())
    }
    #[pyo3(signature=(readout="sig"))]
    fn read<'py>(&self, py: Python<'py>, readout: &str) -> PyResult<Bound<'py, PyArray1<f64>>> { Ok(self.readout(kind_of(readout)?).into_pyarray(py)) }
    fn guard_ok(&self) -> bool { match &self.eng { Eng::I64(e) => e.guard_ok(), Eng::I128(e) => e.guard_ok() } }
    /// Certificate for the *_exact log readouts (stricter than guard_ok).
    fn log_guard_ok(&self) -> bool { match &self.eng { Eng::I64(e) => e.log_guard_ok(), Eng::I128(e) => e.log_guard_ok() } }
    fn full(&self) -> bool { self.filled == self.w }
    /// Like push_batch, but also returns, per emitted row, the exactness certificates `guard_ok` and `log_guard_ok`.
    #[pyo3(signature=(incs, readout="sig", stride=1))]
    fn push_batch_checked<'py>(&mut self, py: Python<'py>, incs: PyReadonlyArray2<i64>, readout: &str, stride: usize)
        -> PyResult<(Bound<'py, PyArray2<f64>>, Bound<'py, PyArray1<bool>>, Bound<'py, PyArray1<bool>>)> {
        let kind = kind_of(readout)?; let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let stride = stride.max(1); let l = self.out_len(kind);
        let (mut out, mut g, mut lg) = (Vec::new(), Vec::new(), Vec::new()); let (mut rows, mut cnt) = (0usize, 0usize);
        let mut tmp = vec![0i64; self.d];
        for r in a.rows() {
            for (i, v) in r.iter().enumerate() { tmp[i] = *v; }
            self.step(&tmp);
            if self.filled == self.w { if cnt % stride == 0 { out.extend(self.readout(kind)); g.push(self.guard_ok()); lg.push(self.log_guard_ok()); rows += 1; } cnt += 1; }
        }
        let arr = numpy::ndarray::Array2::from_shape_vec((rows, l), out).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok((arr.into_pyarray(py), g.into_pyarray(py), lg.into_pyarray(py)))
    }
    /// Ingest a (T,d) int64 array and return a 64-bit FNV-1a fingerprint (hex) of every full-window integer state.
    /// The same data and parameters give the same fingerprint on every machine, compiler and OS, and the same
    /// fingerprint at bits=64 and bits=128 whenever every window is certified at 64 bits.
    fn fingerprint(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<String> {
        let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let mut tmp = vec![0i64; self.d]; let mut h = FNV0;
        for r in a.rows() {
            for (i, v) in r.iter().enumerate() { tmp[i] = *v; }
            self.step(&tmp);
            if self.filled == self.w { match &self.eng { Eng::I64(e) => for x in &e.t { h = fnv(h, &(*x as i128).to_le_bytes()) }, Eng::I128(e) => for x in &e.t { h = fnv(h, &x.to_le_bytes()) } } }
        }
        Ok(format!("{:016x}", h))
    }
    /// Raw integer state as Python ints (for bit-exactness checks)
    fn state(&self) -> Vec<i128> { match &self.eng { Eng::I64(e) => e.t.iter().map(|&x| x as i128).collect(), Eng::I128(e) => e.t.clone() } }
}
/// Exact signatures of arbitrary intervals [i, j) of a stored stream (antipode of prefix i times prefix j).
/// Backed by `CompactIntervalStore`: 128-bit checkpoints every `checkpoint` increments, varint-coded increments;
/// intervals certified at 64 bits are answered in 64-bit arithmetic.
#[pyclass(module = "sigring")]
struct IntervalStore { st: CompactIntervalStore, d: usize, n: usize, scale: f64 }
#[pymethods]
impl IntervalStore {
    #[new]
    #[pyo3(signature=(d, n, checkpoint=64, scale=1.0))]
    fn new(d: usize, n: usize, checkpoint: usize, scale: f64) -> PyResult<Self> {
        if checkpoint == 0 { return Err(PyValueError::new_err("checkpoint must be >= 1")); }
        Ok(Self { st: CompactIntervalStore::new(d, n, checkpoint, checkpoint), d, n, scale })
    }
    /// Append a (T,d) int64 array of increments.
    fn push_batch(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<()> {
        let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let mut tmp = vec![0i64; self.d];
        for r in a.rows() { for (i, v) in r.iter().enumerate() { tmp[i] = *v; } self.st.push(&tmp); }
        Ok(())
    }
    fn __len__(&self) -> usize { self.st.len() }
    /// Signature levels 1..n (real units) of increments i..j. Raises if the interval is not certified exact.
    fn interval<'py>(&self, py: Python<'py>, i: usize, j: usize) -> PyResult<Bound<'py, PyArray1<f64>>> {
        if !(i <= j && j <= self.st.len()) { return Err(PyValueError::new_err("need 0 <= i <= j <= len")); }
        let mut t: Vec<f64> = match self.st.interval_state(i, j) {
            IntervalState::I64(v) => v.iter().map(|&x| x as f64).collect(),
            IntervalState::I128(v) => v.iter().map(|&x| x as f64).collect(),
            IntervalState::Uncertified => return Err(PyValueError::new_err("interval not certified exact even at 128 bits (L1^n >= 2^127); split it or coarsen units")),
        };
        let mut off = 0usize; let mut sz = 1usize;
        for m in 1..=self.n { sz *= self.d; let f: f64 = (1..=m).map(|i| i as f64).product(); let sc = 1.0 / (f * self.scale.powi(m as i32)); for v in t[off..off + sz].iter_mut() { *v *= sc; } off += sz; }
        Ok(t.into_pyarray(py))
    }
    /// Rigorous certificate that interval(i, j) is exact (128-bit bound).
    fn interval_guard_ok(&self, i: usize, j: usize) -> bool { !matches!(self.st.interval_state(i, j), IntervalState::Uncertified) }
    fn memory_bytes(&self) -> usize { self.st.memory_bytes() }
}

/// BASELINE FOR COMPARISON ONLY: the same fused sliding update (push new, pop old through an inverse) in IEEE double.
/// `kernel="horner"` is the same division-free kernel sigring uses; `kernel="naive"` is the textbook power/outer-product form.
/// Both are mathematically identical; in floating point they are not, which is what the evaluation measures.
#[pyclass(module = "sigring")]
struct FusedF64 { e: SigRing<f64>, d: usize, w: usize, scale: f64, ring: Vec<i64>, head: usize, filled: usize, naive: bool }
impl FusedF64 {
    fn step(&mut self, inc: &[i64]) {
        let d = self.d; let h = self.head;
        let old: Vec<i64> = self.ring[h * d..(h + 1) * d].to_vec();
        self.ring[h * d..(h + 1) * d].copy_from_slice(inc);
        self.head = (h + 1) % self.w; if self.filled < self.w { self.filled += 1; }
        if self.naive { self.e.ingest_naive(inc, &old) } else { self.e.ingest(inc, &old) }
    }
}
#[pymethods]
impl FusedF64 {
    #[new]
    #[pyo3(signature=(d, n, window, scale=1.0, kernel="horner"))]
    fn new(d: usize, n: usize, window: usize, scale: f64, kernel: &str) -> PyResult<Self> {
        let naive = match kernel { "horner" => false, "naive" => true, _ => return Err(PyValueError::new_err("kernel must be horner or naive")) };
        Ok(Self { e: SigRing::new(d, n), d, w: window, scale, ring: vec![0; d * window], head: 0, filled: 0, naive })
    }
    /// Push a (T,d) int64 array; returns one row per `stride` full windows. readout: "sig" or "logsig_expanded".
    #[pyo3(signature=(incs, readout="sig", stride=1))]
    fn push_batch<'py>(&mut self, py: Python<'py>, incs: PyReadonlyArray2<i64>, readout: &str, stride: usize) -> PyResult<Bound<'py, PyArray2<f64>>> {
        let log = match readout { "sig" => false, "logsig_expanded" => true, _ => return Err(PyValueError::new_err("readout must be sig or logsig_expanded")) };
        let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let stride = stride.max(1); let l = self.e.t.len();
        let (mut out, mut rows, mut cnt) = (Vec::new(), 0usize, 0usize); let mut tmp = vec![0i64; self.d];
        for r in a.rows() {
            for (i, v) in r.iter().enumerate() { tmp[i] = *v; }
            self.step(&tmp);
            if self.filled == self.w { if cnt % stride == 0 { let s = self.e.signature(self.scale); out.extend(if log { sigring::tensor_log(self.d, self.e.n, &s) } else { s }); rows += 1; } cnt += 1; }
        }
        let arr = numpy::ndarray::Array2::from_shape_vec((rows, l), out).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(arr.into_pyarray(py))
    }
    fn ingest_batch(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<()> {
        let a = incs.as_array(); let mut tmp = vec![0i64; self.d];
        for r in a.rows() { for (i, v) in r.iter().enumerate() { tmp[i] = *v; } self.step(&tmp); } Ok(())
    }
    /// FNV-1a 64-bit fingerprint (hex) of the bit patterns of every full-window f64 state.
    fn fingerprint(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<String> {
        let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let mut tmp = vec![0i64; self.d]; let mut h = FNV0;
        for r in a.rows() {
            for (i, v) in r.iter().enumerate() { tmp[i] = *v; }
            self.step(&tmp);
            if self.filled == self.w { for x in &self.e.t { h = fnv(h, &x.to_bits().to_le_bytes()) } }
        }
        Ok(format!("{:016x}", h))
    }
}

/// BASELINE FOR COMPARISON ONLY: interval queries from stored f64 prefix signatures and a float inverse
/// (the approach of float prefix stores such as pySigLib's SigStream).
#[pyclass(module = "sigring")]
struct PrefixInverseF64 { st: PrefixStore<f64>, d: usize, scale: f64 }
#[pymethods]
impl PrefixInverseF64 {
    #[new]
    #[pyo3(signature=(d, n, scale=1.0))]
    fn new(d: usize, n: usize, scale: f64) -> Self { Self { st: PrefixStore::new(d, n), d, scale } }
    fn push_batch(&mut self, incs: PyReadonlyArray2<i64>) -> PyResult<()> {
        let a = incs.as_array(); if a.shape()[1] != self.d { return Err(PyValueError::new_err("bad width")); }
        let mut tmp = vec![0i64; self.d];
        for r in a.rows() { for (i, v) in r.iter().enumerate() { tmp[i] = *v; } self.st.push(&tmp); } Ok(())
    }
    fn __len__(&self) -> usize { self.st.len() }
    fn interval<'py>(&self, py: Python<'py>, i: usize, j: usize) -> PyResult<Bound<'py, PyArray1<f64>>> {
        if !(i <= j && j <= self.st.len()) { return Err(PyValueError::new_err("need 0 <= i <= j <= len")); }
        Ok(self.st.interval_signature(i, j, self.scale).into_pyarray(py))
    }
    fn memory_bytes(&self) -> usize { (self.st.len() + 1) * (self.st.interval_state(0, 0).len() * 8 + 16) }
}

#[pymodule]
fn _sigring(m: &Bound<'_, PyModule>) -> PyResult<()> { m.add_class::<WindowSig>()?; m.add_class::<IntervalStore>()?; m.add_class::<FusedF64>()?; m.add_class::<PrefixInverseF64>()?; Ok(()) }
