"""Generate a temporary large file, compare regex strategies and profile parsing."""
import cProfile
import pstats
import re
import statistics
import tempfile
import timeit
import tracemalloc
from pathlib import Path
from unittest.mock import patch

from klparse import kl3_checksum, load_growers, parse_file, parser


def generate(path, growers):
    source = max(Path("exports").glob("*.kl3"), key=lambda p: p.stat().st_size)
    data = source.read_text(encoding="utf-8-sig").splitlines()
    valid = parse_file(source, growers).records
    headers = [line for line in data if line.startswith("#") and not line.startswith("#END")]
    size = source.stat().st_size
    with path.open("w", encoding="ascii", newline="\n") as stream:
        stream.write("\n".join(headers) + "\n")
        for token in range(1, 10000):
            record = valid[(token - 1) % len(valid)]
            fields = data[record.line_no - 1].strip().split("|")[:-1]
            fields[1] = f"{token:04d}"
            body = "|".join(fields)
            stream.write(f"{body}|{kl3_checksum(body)}\n")
            if stream.tell() >= size * 100:
                break
        stream.write(f"#END {token:04d}\n")
    print(f"Source {source.name} ({size} bytes), generated {path.stat().st_size} bytes, {token} bags")
    return token


class ModuleRegex:
    """Baseline using re.fullmatch with a pattern string on each call."""
    def __init__(self, pattern):
        self.pattern = pattern.pattern

    def fullmatch(self, text):
        return re.fullmatch(self.pattern, text)


def measure(label, parse):
    result = parse()
    times = timeit.repeat(parse, number=1, repeat=7)
    tracemalloc.start()
    parse()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"{label}: median {statistics.median(times)*1000:.2f} ms, peak {peak/1048576:.2f} MiB")
    return result


def main():
    growers = load_growers("growers.csv")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "large.kl3"
        count = generate(path, growers)

        def parse():
            return parse_file(path, growers)

        baseline = {k: ModuleRegex(getattr(parser, k)) for k in ("CODE", "NUMBER", "TIME", "TOKEN")}
        with patch.multiple(parser, **baseline):
            before = measure("Before", parse)
            profile = cProfile.Profile()
            profile.runcall(parse)
        after = measure("After", parse)
        assert before == after and len(after.records) == count and not after.rejects
        pstats.Stats(profile).strip_dirs().sort_stats("tottime").print_stats(8)


if __name__ == "__main__":
    main()
