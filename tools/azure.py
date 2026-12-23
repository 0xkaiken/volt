"""Convert Microsoft's Azure 2023 conversation trace to .data/azure.csv for VOLT.

    python tools/azure.py
    python tools/azure.py --input AzureLLMInferenceTrace_conv.csv --max-new-tokens 2048 --slo-us 5000000

Without --input, download the pinned original. Local copies must match its
SHA-256 byte for byte, including CRLF. Keep all requests in source order,
replace timestamps with microseconds since the first arrival, and add the same
output cap and SLO to every request. These are experiment settings, not Azure
measurements. An invalid row or exceeded cap stops conversion before writing.

Source: Microsoft Azure, Azure LLM inference trace 2023 (conversation), cited
by https://github.com/microsoft/vidur#readme. Data license: CC BY 4.0.
https://github.com/Azure/AzurePublicDataset/blob/77ed9f007086c68a9780a2091a1259523fef508d/AzureLLMInferenceDataset2023.md
https://creativecommons.org/licenses/by/4.0/
Cite "Splitwise: Efficient generative LLM inference using phase splitting" (ISCA 2024).
https://www.microsoft.com/en-us/research/publication/splitwise-efficient-generative-llm-inference-using-phase-splitting/
"""

import argparse
import csv
import hashlib
import io
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.request import urlopen

URL = (
    "https://raw.githubusercontent.com/Azure/AzurePublicDataset/"
    "77ed9f007086c68a9780a2091a1259523fef508d/data/AzureLLMInferenceTrace_conv.csv"
)
SHA256 = "2f1e5b666d4e3055fdbba98598ce2ec307767b9064e03e2fa46676dbcc7d0bf8"


def load(path):
    with path.open("rb") if path else urlopen(URL, timeout=30) as source:
        data = source.read()
    digest = hashlib.sha256(data).hexdigest()
    if digest != SHA256:
        raise ValueError(f"SHA-256 mismatch: expected {SHA256}, got {digest}")
    return data


def requests(data, cap):
    reader = csv.reader(io.TextIOWrapper(io.BytesIO(data), encoding="ascii", newline=""))
    if next(reader, None) != ["TIMESTAMP", "ContextTokens", "GeneratedTokens"]:
        raise ValueError("unexpected Azure CSV header")

    rows = []
    errors = Counter()
    origin = None
    unit = timedelta(microseconds=1)
    for row in reader:
        try:
            stamp, prompt, generated = row
            # The source uses seven fractional digits. All its 100 ns digits are zero.
            if len(stamp) != 27 or stamp[-1] != "0":
                raise ValueError
            arrival = datetime.fromisoformat(stamp[:-1])
            prompt, generated = int(prompt), int(generated)
        except ValueError:
            errors["malformed row, timestamp or token count"] += 1
            continue
        if origin is None:
            origin = arrival
        elapsed = (arrival - origin) // unit
        if rows and elapsed < rows[-1][0]:
            errors["out-of-order timestamp"] += 1
        if prompt <= 0 or generated <= 0:
            errors["nonpositive token count"] += 1
        if generated > cap:
            errors[f"output exceeds max_new_tokens={cap}"] += 1
        rows.append((elapsed, prompt, generated))

    if errors:
        raise ValueError("no output written: " + "; ".join(f"{n} {why}" for why, n in errors.items()))
    if not rows:
        raise ValueError("empty Azure trace")
    return rows


def positive(value):
    n = int(value)
    if not 0 < n < 2**64:
        raise argparse.ArgumentTypeError("expected a positive unsigned 64-bit integer")
    return n


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, help="use an original Azure CSV instead of downloading")
    parser.add_argument("--output", type=Path, default=Path(".data/azure.csv"))
    parser.add_argument("--max-new-tokens", type=positive, default=8192, help="per-request output cap (default: 8192)")
    parser.add_argument("--slo-us", type=positive, default=10_000_000, help="per-request SLO in microseconds (default: 10000000)")
    args = parser.parse_args()
    try:
        if args.input and args.input.resolve() == args.output.resolve():
            raise ValueError("input and output must differ")
        rows = requests(load(args.input), args.max_new_tokens)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="ascii", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            writer.writerow(("arrival_us", "input_tokens", "output_tokens", "max_new_tokens", "slo_us"))
            writer.writerows((*row, args.max_new_tokens, args.slo_us) for row in rows)
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(f"{args.output}: {len(rows)} requests, {rows[-1][0]} us, 0 skipped, 0 truncated")


if __name__ == "__main__":
    main()
