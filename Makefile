# sigring: build, test and evaluate. `make help` lists the targets.
PY ?= python3

.PHONY: help test det wheel eval eval-demo bench-data-quick bench-data-all clean

help:
	@echo "make test              Rust tests (exactness, guard, interval stores, rings) + determinism hash check"
	@echo "make wheel             build the Python wheel from this checkout into dist/"
	@echo "make eval-demo         run python -m sigring.eval --demo (needs the wheel installed)"
	@echo "make eval CSV=f.csv COLS='--col price:0.01 --col ts:time'   evaluate on your own data"
	@echo "make bench-data-quick  download + convert one day of BTC perp quotes (bench/realdata)"
	@echo "make bench-data-all    download + convert all 10 series of the published study (~6 GB)"

test:
	cargo test --release
	cargo run -q --release --example det_hash -- 2 4 64 200000 50000 64 > build_det.txt
	@if grep -v -F -x -f det/ref.txt build_det.txt; then echo "determinism hash: MISMATCH" && rm -f build_det.txt && exit 1; fi
	@rm -f build_det.txt && echo "determinism hash: OK (every line matches det/ref.txt)"

det: test

wheel:
	rm -rf build/py && mkdir -p build dist && cp -r python build/py
	sed -i.bak 's#^sigring = "0.2"#sigring = { path = "../.." }#' build/py/Cargo.toml
	cd build/py && maturin build --release -o ../../dist
	@echo "install with: pip install dist/sigring-*.whl"

eval-demo:
	$(PY) -m sigring.eval --demo

eval:
	$(PY) -m sigring.eval --csv $(CSV) $(COLS) --report sigring_report.md --json sigring_report.json

bench-data-quick:
	cd bench/realdata && cargo build --release && $(PY) fetch_data.py --quick

bench-data-all:
	cd bench/realdata && cargo build --release && $(PY) fetch_data.py --all

clean:
	rm -rf build dist target
