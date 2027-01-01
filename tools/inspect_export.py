"""Print a sample file, then show the fields of its first bag."""
import sys
from pathlib import Path

path = Path(sys.argv[1]) if len(sys.argv) > 1 else min(Path("exports").glob("*.kl3"))
lines = path.read_text(encoding="utf-8-sig").splitlines()
print(path.name)
for n, line in enumerate(lines, 1):
    print(n, line)
first = next(line.strip() for line in lines if line.strip().startswith("R|"))
print("First bag:", first.split("|"))
