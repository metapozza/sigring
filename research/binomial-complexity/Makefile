# Reproduce every number in data/ and CONJECTURES.md.
#   make test        unit tests: lemmas, published theorems, witnesses   (~10 s)
#   make small       quick end-to-end check used by CI                    (~20 s)
#   make reproduce   full data set (exact table n <= 2048 + extended)     (~15 min on 2 cores)
#   make verify      independent Python re-derivation + checksums
BCX = target/release/bcx

.PHONY: build test small reproduce verify summary checksums

build:
	cargo build --release

test:
	cargo test --release

small: build
	$(BCX) validate
	$(BCX) table n=1..128 kmax=5 witk=3,4 maxwit=3 maxdef=2 out=/tmp/bcx_small.csv wit=/tmp/bcx_small_wit.csv
	python3 reference/verify.py --table /tmp/bcx_small.csv --witnesses /tmp/bcx_small_wit.csv --nmax 32 --kmax 4

reproduce: build
	$(BCX) validate
	$(BCX) table n=1..2048 kmax=5 witk=3,4 maxwit=3 maxdef=2 out=data/table.csv wit=data/witnesses.csv
	$(BCX) classes word=rudin-shapiro k=3,4 n=2049..4096,16383,16384,16385,65535,65536,65537 pformula=rs out=data/extended_rudin-shapiro.csv
	$(BCX) classes word=paperfolding k=4 n=2049..4096,16383,16384,16385,65535,65536,65537 pformula=pf out=data/extended_paperfolding.csv
	$(MAKE) summary checksums

summary:
	python3 scripts/summarize.py data/table.csv data/extended_*.csv > data/summary.md

checksums:
	cd data && sha256sum table.csv witnesses.csv extended_*.csv summary.md > SHA256SUMS

verify:
	python3 reference/verify.py --nmax 40 --kmax 4
	cd data && sha256sum -c SHA256SUMS
