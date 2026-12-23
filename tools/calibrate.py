#!/usr/bin/env python3
"""Convert one unflagged bench_win.py run into a single-sequence VOLT profile."""

import argparse
import json
import math
from pathlib import Path


def select_run(path, name):
    match = None
    with path.open(encoding="utf-8") as ledger:
        for line_no, line in enumerate(ledger, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"ledger line {line_no}: {exc.msg}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"ledger line {line_no}: expected an object")
            if row.get("name") != name or row.get("ok") is not True or row.get("flags") != []:
                continue
            if match is not None:
                raise ValueError("multiple successful unflagged runs with this name")
            match = row
    if match is None:
        raise ValueError("no successful unflagged run with this name")
    return match


def number(row, key, *, integer=False, allow_zero=False):
    value = row.get(key) if isinstance(row, dict) else None
    types = (int,) if integer else (int, float)
    if type(value) not in types or not math.isfinite(value) or value < 0 or (not allow_zero and value == 0):
        raise ValueError(f"missing or invalid {key}")
    return value


def calibrate(row, args):
    start, end = row.get("gpu_start"), row.get("gpu_end")
    vram = number(start, "vram_total_mib", integer=True)
    peak = number(row, "vram_peak_mib", integer=True)
    if vram != number(end, "vram_total_mib", integer=True) or peak > vram:
        raise ValueError("inconsistent GPU memory measurements")
    if args.context < 1 or args.kv_bytes < 1:
        raise ValueError("context and kv-bytes must be positive")
    # The sampled device peak includes the full preallocated KV cache. Round
    # the remaining reservation up to whole MiB, including non-model GPU use.
    model = peak - (args.context * args.kv_bytes // (1 << 20))
    if not 0 < model < vram:
        raise ValueError("KV reservation is inconsistent with peak VRAM")

    if args.snapshot_power:
        idle = round(1000 * number(start, "power_w"))
        active = round(1000 * number(end, "power_w"))
    else:
        idle, active = args.power_mw
    if not 0 < idle < active:
        raise ValueError("power must satisfy 0 < idle_mw < active_mw")

    prefill = round(1_000_000 / number(row, "prefill_2048_srv"))
    decode = round(1_000_000 / number(row, "c1_srv_decode"))
    if not prefill or not decode:
        raise ValueError("token time rounds to zero microseconds")
    return {
        "vram_mib": vram,
        "model_mib": model,
        "kv_bytes": args.kv_bytes,
        "context": args.context,
        "batch": 1,
        "load_us": round(1_000_000 * number(row, "startup_s", allow_zero=True)),
        "prefill_us": prefill,
        "decode_us": decode,
        "batch_permille": 0,  # Unused: no concurrent sequences in the c1 panel.
        "idle_mw": idle,
        "active_mw": active,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, help="bench_win.py ledger.jsonl")
    parser.add_argument("--name", required=True, help="exact run name")
    parser.add_argument("--context", required=True, type=int, help="tokens in the single slot")
    parser.add_argument("--kv-bytes", required=True, type=int, help="full KV allocation divided by context")
    power = parser.add_mutually_exclusive_group(required=True)
    power.add_argument("--snapshot-power", action="store_true",
                       help="use start/end power samples as idle/active proxies, not averages")
    power.add_argument("--power-mw", nargs=2, type=int, metavar=("IDLE", "ACTIVE"),
                       help="supply assumed power levels instead of GPU snapshots")
    parser.add_argument("-o", "--output", type=Path, help="UTF-8 JSON file (default: stdout)")
    args = parser.parse_args()
    try:
        profile = calibrate(select_run(args.ledger, args.name), args)
        text = json.dumps(profile, indent=2)
        if args.output is None:
            print(text)
        else:
            args.output.write_bytes((text + "\n").encode("utf-8"))
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
