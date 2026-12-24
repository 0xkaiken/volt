.DEFAULT_GOAL := build
BLOOD := sh tools/blood

.PHONY: build test check bench benchmark deps study baseline

deps:
	$(BLOOD) pkg fetch

build:
	mkdir -p bin
	$(BLOOD) build -o "$(CURDIR)/bin/volt"

test:
	$(BLOOD) test
	$(BLOOD) test -k 'VRAM, unique' --seeds 0:256

check:
	$(BLOOD) check
	$(BLOOD) lint $(filter-out package.blood,$(wildcard *.blood))

bench:
	$(BLOOD) bench --samples 5

# Digest of the original 90 JSON lines from 654e52f. Do not regenerate the
# expected value when changing the experiment protocol.
baseline: build
	@mkdir -p .data
	@set -e; for mix in normal burst mixed; do \
		for seed in $$(seq 0 29); do \
			bin/volt --workload $$mix --seed $$seed --requests 10000 --gpus 64 --power scenarios/half.csv; \
		done; \
	done > .data/baseline.jsonl
	@echo '3745ab0336ebb788aa378224cbe970e08ca757649b1ac5d902d12418d97b1d88  .data/baseline.jsonl' | sha256sum -c -

study: build
	mkdir -p .data
	bin/volt --study > .data/study.csv

# Wall time and peak RSS of the native program, excluding compilation. Each
# process generates the same seeded distribution and emits all four reports.
benchmark: build
	@set -e; for n in 10000 100000 1000000; do \
		/usr/bin/time -f "$$n requests: %e s, %M KiB peak RSS" \
			bin/volt --gpus 64 --workload mixed --seed 42 --requests $$n >/dev/null; \
	done
