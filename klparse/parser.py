"""Validate KL-3 files in the order specified in FORMAT-SPEC.md."""
from __future__ import annotations

import csv
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from .checksum import kl3_checksum, split_body_and_checksum
from .models import FileResult, Record, Reject

NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)?")
TOKEN = re.compile(r"[0-9]{4}")
CODE = re.compile(r"[Gg][0-9]{4}")
TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]")
LEAVES = {"C": ("clonal", 40, 95), "S": ("seedling", 30, 90)}
HALF = Decimal("0.50")
KG_PER_LB = Decimal("0.4536")
CENT = Decimal("0.01")


def load_growers(path: str | Path) -> dict[str, str]:
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"grower_code", "status"}.issubset(reader.fieldnames or ()):
            raise ValueError("Grower register needs grower_code and status columns")
        return {row["grower_code"].strip().upper(): row["status"].strip() for row in reader}


def parse_date(text: str) -> str:
    for fmt in ("%d-%m-%Y", "%Y/%m/%d"):
        try:
            day = datetime.strptime(text, fmt).date()
        except ValueError:
            continue
        if len(text) == 10:
            return day.isoformat()
    raise ValueError(f"Invalid KL-3 date {text!r}")


def to_decimal(text: str) -> Decimal:
    if not NUMBER.fullmatch(text):
        raise ValueError(f"Invalid KL-3 number {text!r}")
    return Decimal(text.replace(",", "."))


def _validate(raw, line_no, info, growers, seen):
    """Return the accepted record or the first applicable reason code."""
    fields = raw.split("|")
    if len(fields) != 9:
        return "malformed"
    body, checksum = split_body_and_checksum(raw)
    if kl3_checksum(body) != checksum.upper():
        return "bad_checksum"

    _, token, code, time, qty, flc, moisture, leaf, _ = fields
    if not (TOKEN.fullmatch(token) and CODE.fullmatch(code)
            and TIME.fullmatch(time) and leaf in LEAVES):
        return "malformed"
    try:
        kg, fine, wet = map(to_decimal, (qty, flc, moisture))
    except ValueError:
        return "malformed"

    # Even an unknown grower or a later cancellation reserves the token.
    if token in seen:
        return "duplicate_token"
    seen.add(token)
    code = code.upper()
    if code not in growers:
        return "unknown_grower"
    if growers[code] == "left":
        return "inactive_grower"
    if info.unit == "LB":
        kg = (kg * KG_PER_LB).quantize(CENT, rounding=ROUND_HALF_UP)
    if not HALF <= kg <= 120:
        return "qty_out_of_range"
    name, minimum, maximum = LEAVES[leaf]
    if not minimum <= fine <= maximum:
        return "flc_out_of_range"
    if not HALF <= wet <= 20:
        return "moisture_out_of_range"
    return Record(info.centre_id, info.date, info.shift, token, code, time,
                  kg, fine, wet, name, info.source_file, line_no)


def parse_file(path: str | Path, growers: dict[str, str]) -> FileResult:
    path = Path(path)
    result = FileResult(source_file=path.name)
    accepted = {}
    seen = set()
    count = 0
    expected = None
    started = False
    with path.open(encoding="utf-8-sig") as stream:
        for n, line in enumerate(stream, 1):
            raw = line.strip()
            if not raw:
                continue
            if not started:
                if raw != "#KL3 2.1":
                    raise ValueError(f"{path.name} line {n} must start the file with #KL3 2.1")
                started = True
                continue
            if raw.startswith("#"):
                key, *args = raw.split()
                value = args[0] if args else ""
                if key == "#CENTRE":
                    result.centre_id = value
                elif key == "#DATE":
                    result.date = parse_date(value)
                elif key == "#SHIFT":
                    result.shift = value
                elif key == "#UNIT":
                    result.unit = value
                elif key == "#END":
                    expected = int(value)
                continue

            tag, bar, rest = raw.partition("|")
            if tag == "R":
                count += 1
                item = _validate(raw, n, result, growers, seen)
                if isinstance(item, Record):
                    accepted[item.token] = (item, raw)
                else:
                    result.rejects.append(Reject(path.name, n, item, raw))
            elif tag == "X":
                token = rest.partition("|")[0]
                original = accepted.pop(token, None)
                if original:
                    record, text = original
                    result.rejects.append(Reject(path.name, record.line_no, "cancelled", text))
            elif bar:
                result.ignored_lines += 1

    if not started or not result.centre_id or not result.date or result.shift not in ("M", "E") or result.unit not in ("KG", "LB"):
        raise ValueError(f"{path.name} has an incomplete or invalid KL-3 header")
    result.records = [record for record, _ in accepted.values()]
    result.rejects.sort(key=lambda item: item.line_no)
    result.truncated = expected is None
    result.count_mismatch = expected is not None and count != expected
    return result
