"""Download and convert every dataset used in bench/realdata, from public sources, with checksum checks.

    cargo build --release                      # builds ./target/release/convert and ./target/release/sigring-realdata-bench
    python3 fetch_data.py --all                # about 6 GB of downloads, writes data/*.bin + data/*.json
    python3 fetch_data.py --quick              # one Binance day of BTC perp quotes (~400 MB): enough for most modes

Binance files are verified against Binance's own .CHECKSUM files. Gold and AMZN come from the two public GitHub
repositories named in README.md; they are cloned shallowly. Prices are converted from decimal strings to integers
by `convert` (no floating point).
"""
import argparse
import glob
import hashlib
import os
import subprocess
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
CONVERT = os.path.join(HERE, "target", "release", "convert")
SPOT_DAYS = [f"2026-11-{d:02d}" for d in (30,)] + [f"2026-12-{d:02d}" for d in range(1, 7)]
SPOT = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT", "DOGEUSDT", "BNBUSDT"]
PERP = ["BTCUSDT", "ETHUSDT"]
PERP_DAY = "2024-03-01"


def get(url: str) -> str:
    os.makedirs(RAW, exist_ok=True)
    dst = os.path.join(RAW, url.rsplit("/", 1)[1])
    if not os.path.exists(dst):
        print("download", url, flush=True)
        urllib.request.urlretrieve(url, dst + ".part")
        os.replace(dst + ".part", dst)
    return dst


def binance(url: str) -> str:
    f = get(url)
    want = open(get(url + ".CHECKSUM")).read().split()[0]
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    if h.hexdigest() != want:
        sys.exit(f"checksum mismatch for {f}")
    return f


def convert(*args: str) -> None:
    if not os.path.exists(CONVERT):
        sys.exit("build first: cargo build --release (in bench/realdata)")
    subprocess.run([CONVERT, *args], check=True, cwd=HERE)


def clone(repo: str) -> str:
    dst = os.path.join(RAW, repo.replace("/", "_"))
    if not os.path.exists(dst):
        subprocess.run(["git", "clone", "--depth", "1", f"https://github.com/{repo}", dst], check=True)
    return dst


def perp(sym: str) -> None:
    z = binance(f"https://data.binance.vision/data/futures/um/daily/bookTicker/{sym}/{sym}-bookTicker-{PERP_DAY}.zip")
    convert("bookticker", f"{sym.lower()}_perp_q", z)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--quick", action="store_true")
    g.add_argument("--all", action="store_true")
    a = ap.parse_args()
    perp("BTCUSDT")
    if a.quick:
        return
    perp("ETHUSDT")
    for sym in SPOT:
        files = [binance(f"https://data.binance.vision/data/spot/daily/trades/{sym}/{sym}-trades-{d}.zip") for d in SPOT_DAYS]
        convert("trades", f"{sym.lower()}_spot_t", *files)
    gold = sorted(glob.glob(os.path.join(clone("Touhid-HZ/xauusd-tick-data-2024"), "**", "XAUUSD_2024_w*.csv.gz"), recursive=True))
    convert("gold", "xauusd_2024_q", *gold)
    lob = os.path.join(clone("ryaniamfs/HFT-in-a-Limit-Order-Book"), "data")
    convert("lobster", "amzn_lobster_q", os.path.join(lob, "AMZN_2012-06-21_34200000_57600000_message_5.csv"),
            os.path.join(lob, "AMZN_2012-06-21_34200000_57600000_orderbook_5.csv"))


if __name__ == "__main__":
    main()
