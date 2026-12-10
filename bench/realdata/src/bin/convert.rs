//! Convert raw market data files to exact integer columns (no floating point anywhere).
//! Output: data/<name>.bin = little-endian i64 rows; data/<name>.json = metadata.
use std::io::{BufRead, BufReader, Write};
use std::process::{Command, Stdio};

/// Parse a decimal string into an integer scaled by 10^dec. Panics if digits beyond `dec` are non-zero.
fn fixed(s: &str, dec: u32) -> i64 {
    let s = s.trim();
    let (neg, s) = if let Some(r) = s.strip_prefix('-') { (true, r) } else { (false, s) };
    let (ip, fp) = s.split_once('.').unwrap_or((s, ""));
    let mut v: i64 = if ip.is_empty() { 0 } else { ip.parse().unwrap() };
    let fb = fp.as_bytes();
    for k in 0..dec as usize { v = v * 10 + if k < fb.len() { (fb[k] - b'0') as i64 } else { 0 }; }
    for &c in fb.iter().skip(dec as usize) { assert!(c == b'0', "precision loss in {s}"); }
    if neg { -v } else { v }
}
fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let doy = (153 * (if m > 2 { m - 3 } else { m + 9 }) + 2) / 5 + d - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}
/// "2024-03-04 00:00:00.091" -> epoch ms
fn ts_ms(s: &str) -> i64 {
    let (date, time) = s.split_once(' ').unwrap();
    let dp: Vec<i64> = date.split('-').map(|x| x.parse().unwrap()).collect();
    let (hms, ms) = time.split_once('.').unwrap_or((time, "0"));
    let tp: Vec<i64> = hms.split(':').map(|x| x.parse().unwrap()).collect();
    let mut msv = ms.to_string(); while msv.len() < 3 { msv.push('0'); }
    (days_from_civil(dp[0], dp[1], dp[2]) * 86400 + tp[0] * 3600 + tp[1] * 60 + tp[2]) * 1000 + msv[..3].parse::<i64>().unwrap()
}
fn stream(cmd: &str, arg: &str) -> Box<dyn Iterator<Item = String>> {
    let child = Command::new(cmd).args(if cmd == "unzip" { vec!["-p", arg] } else { vec![arg] }).stdout(Stdio::piped()).spawn().unwrap();
    Box::new(BufReader::with_capacity(1 << 20, child.stdout.unwrap()).lines().map(|l| l.unwrap()))
}
struct Out { f: std::io::BufWriter<std::fs::File>, rows: u64, cols: usize }
impl Out {
    fn new(name: &str, cols: usize) -> Self { Out { f: std::io::BufWriter::with_capacity(1 << 22, std::fs::File::create(format!("data/{name}.bin")).unwrap()), rows: 0, cols } }
    fn row(&mut self, v: &[i64]) { assert_eq!(v.len(), self.cols); for x in v { self.f.write_all(&x.to_le_bytes()).unwrap(); } self.rows += 1; }
}
fn meta(name: &str, kind: &str, cols: &str, units: &str, rows: u64, sources: &[String]) {
    let src: Vec<String> = sources.iter().map(|s| format!("\"{}\"", s.rsplit('/').next().unwrap())).collect();
    std::fs::write(format!("data/{name}.json"), format!("{{\"name\":\"{name}\",\"kind\":\"{kind}\",\"columns\":\"{cols}\",\"units\":\"{units}\",\"rows\":{rows},\"sources\":[{}]}}\n", src.join(","))).unwrap();
    eprintln!("{name}: {rows} rows");
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let what = args[1].as_str();
    match what {
        "trades" => { // binance spot trades: id,price,qty,quoteQty,time(us),isBuyerMaker,isBestMatch
            let name = &args[2]; let files = &args[3..];
            let mut o = Out::new(name, 4);
            for f in files { for l in stream("unzip", f) {
                let c: Vec<&str> = l.split(',').collect();
                if c.len() < 6 || c[0].starts_with('i') { continue; }
                let side = if c[5] == "True" { -1 } else { 1 }; // buyer is maker -> seller aggressor
                o.row(&[c[4].parse().unwrap(), fixed(c[1], 8), fixed(c[2], 8), side]);
            } }
            let r = o.rows; drop(o);
            meta(name, "trades", "t_us,price,qty,side", "price,qty in 1e-8; side +1 buy aggressor", r, files);
        }
        "bookticker" => { // update_id,best_bid_price,best_bid_qty,best_ask_price,best_ask_qty,transaction_time,event_time
            let name = &args[2]; let files = &args[3..];
            let mut o = Out::new(name, 5);
            for f in files { for l in stream("unzip", f) {
                let c: Vec<&str> = l.split(',').collect();
                if c[0].starts_with('u') { continue; }
                o.row(&[c[5].parse::<i64>().unwrap() * 1000, fixed(c[1], 8), fixed(c[3], 8), fixed(c[2], 8), fixed(c[4], 8)]);
            } }
            let r = o.rows; drop(o);
            meta(name, "quotes", "t_us,bid,ask,bid_qty,ask_qty", "prices,qty in 1e-8", r, files);
        }
        "gold" => { // timestamp,ask,bid,ask_volume,bid_volume
            let name = &args[2]; let files = &args[3..];
            let mut o = Out::new(name, 5);
            for f in files { for l in stream("zcat", f) {
                if l.starts_with('t') { continue; }
                let c: Vec<&str> = l.split(',').collect();
                o.row(&[ts_ms(c[0]) * 1000, fixed(c[2], 3), fixed(c[1], 3), fixed(c[4], 6), fixed(c[3], 6)]);
            } }
            let r = o.rows; drop(o);
            meta(name, "quotes", "t_us,bid,ask,bid_qty,ask_qty", "prices in 1e-3 USD; volume in 1e-6 (Dukascopy units)", r, files);
        }
        "lobster" => { // message_5 + orderbook_5
            let name = &args[2]; let msg = &args[3]; let ob = &args[4];
            let mut o = Out::new(name, 5);
            let ms = std::fs::read_to_string(msg).unwrap(); let obs = std::fs::read_to_string(ob).unwrap();
            for (m, b) in ms.lines().zip(obs.lines()) {
                let mf: Vec<&str> = m.split(',').collect(); let bf: Vec<i64> = b.split(',').map(|x| x.trim().parse().unwrap()).collect();
                let t_us = fixed(mf[0], 6); // seconds after midnight -> microseconds (truncate ns)
                o.row(&[t_us, bf[2], bf[0], bf[3], bf[1]]);
            }
            let r = o.rows; drop(o);
            meta(name, "quotes", "t_us,bid,ask,bid_qty,ask_qty", "prices in 1e-4 USD; qty in shares; t from midnight", r, &[msg.clone(), ob.clone()]);
        }
        _ => panic!("unknown"),
    }
}
