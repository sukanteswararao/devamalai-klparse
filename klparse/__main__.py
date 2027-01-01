"""Run with python -m klparse exports --growers growers.csv --out out."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import fields
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .models import REJECT_REASONS, Record
from .parser import load_growers, parse_file


def write_outputs(out, records, rejects, summary):
    out.mkdir(parents=True, exist_ok=True)
    with (out / "collections.jsonl").open("w", encoding="utf-8", newline="\n") as lines, \
            (out / "collections.csv").open("w", encoding="utf-8", newline="") as table:
        writer = csv.DictWriter(table, fieldnames=[field.name for field in fields(Record)])
        writer.writeheader()
        for record in records:
            row = record.to_json_dict()
            lines.write(json.dumps(row) + "\n")
            writer.writerow(row)

    with (out / "rejects.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source_file", "line_no", "reason", "raw_line"])
        writer.writerows(item.to_row() for item in rejects)
    with (out / "summary.json").open("w", encoding="utf-8", newline="\n") as stream:
        json.dump(summary, stream, indent=2)
        stream.write("\n")


def run(exports_dir: Path, growers_path: Path, out_dir: Path, *, verbose=False) -> int:
    if not exports_dir.is_dir():
        print(f"Exports folder not found: {exports_dir}", file=sys.stderr)
        return 1
    if not growers_path.is_file():
        print(f"Growers file not found: {growers_path}", file=sys.stderr)
        return 1

    records, rejects = [], []
    counts = dict.fromkeys(REJECT_REASONS, 0)
    truncated, mismatches = [], []
    ignored = 0
    try:
        growers = load_growers(growers_path)
        files = sorted(exports_dir.glob("*.kl3"))
        for path in files:
            result = parse_file(path, growers)
            records.extend(result.records)
            rejects.extend(result.rejects)
            ignored += result.ignored_lines
            if result.truncated:
                truncated.append(path.name)
            if result.count_mismatch:
                mismatches.append(path.name)
            if verbose:
                with path.open(encoding="utf-8-sig") as stream:
                    print(f"{path.name}: {sum(1 for _ in stream)} lines")
            for item in result.rejects:
                counts[item.reason] += 1
                if verbose:
                    print(f"{path.name}:{item.line_no} {item.reason} {item.raw_line}")

        records.sort(key=lambda r: (r.centre_id, r.date, r.shift != "M", r.token))
        kg = sum((r.kg for r in records), Decimal(0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        summary = dict(files_read=len(files), records_accepted=len(records), kg_accepted=float(kg),
                       rejected=counts, ignored_lines=ignored, truncated_files=truncated,
                       count_mismatch_files=mismatches)
        write_outputs(out_dir, records, rejects, summary)
    except (OSError, ValueError, csv.Error, ArithmeticError) as exc:
        print(f"Cannot process exports: {exc}", file=sys.stderr)
        return 1

    print(f"{len(files)} files | {len(records)} accepted | {kg} kg | "
          f"{len(rejects)} rejected (including {counts['cancelled']} cancelled) | "
          f"{ignored} ignored | {len(truncated)} truncated | count mismatches: {len(mismatches)}")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Validate tea deliveries from KL-3 scales.")
    parser.add_argument("exports_dir", type=Path)
    parser.add_argument("--growers", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("out"))
    parser.add_argument("--verbose", action="store_true", help="Print line counts and rejected rows")
    args = parser.parse_args(argv)
    return run(args.exports_dir, args.growers, args.out, verbose=args.verbose)


if __name__ == "__main__":
    sys.exit(main())
