.DEFAULT_GOAL := build
BLOOD := sh tools/blood

.PHONY: build test check bench benchmark deps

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

# Wall time and peak RSS of the native program, excluding compilation. Each
# process generates the same seeded distribution and emits all four reports.
benchmark: build
	@set -e; for n in 10000 100000 1000000; do \
		/usr/bin/time -f "$$n requests: %e s, %M KiB peak RSS" \
			bin/volt --gpus 64 --workload mixed --seed 42 --requests $$n >/dev/null; \
	done
