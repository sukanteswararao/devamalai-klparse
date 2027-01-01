# Task 2: Data File Parser Package and CLI

[Accepted deliveries (CSV)](out/collections.csv) · [Rejected and cancelled deliveries (CSV)](out/rejects.csv) · [Summary](out/summary.json) · [JSON Lines](out/collections.jsonl)

From the project folder, run `python -m klparse exports --growers growers.csv --out out` with Python 3.9 or newer.
The program loops over all 32 machine exports and reads the centre, date, shift and unit from each header.
It checks the field count, checksum and field formats before checking for repeated tokens and verifying each grower against the register.
It converts pounds to kilograms and checks the weight, fine leaf count and moisture against the [format rules](FORMAT-SPEC.md).
Of 1,799 bag lines, 1,738 passed and totalled **39,541.94 kg**.
The remaining **61 lines** include 50 validation failures and 11 bags cancelled by an operator.
Each row in the reject file gives the original file name, line number, reason and text.

## Run the parser

Only the Python standard library is required. The sample exports, register, starter models, checksum function, sample tests and checker come from Torodo's fictional Devamalai data set.

```text
python -m klparse exports --growers growers.csv --out out
32 files | 1738 accepted | 39541.94 kg | 61 rejected (including 11 cancelled) | 15 ignored | 1 truncated | count mismatches: 1
```

For a line-by-line view of one file, run `python -m tools.inspect_export`. The first bag in `C01_2026-11-14_E.kl3` is on line 9.

| Tag | Token | Grower | Time | Weight | Fine leaf count | Moisture | Leaf | Checksum |
|---|---|---|---|---|---|---|---|---|
| R | 0001 | G0026 | 16:04 | 10.26 kg | 76.4% | 3.0% | C (clonal) | 0B |

Add `--verbose` to the main command to print the physical line count for each file and every rejected line. To run from another directory, put the project root on `PYTHONPATH` and supply the paths to the exports, register and output directory.

### Differences between centres

C02 writes dates like `2026/11/14`. C03 sometimes uses lower-case grower codes and C04 adds a UTF-8 byte order mark. C05 uses decimal commas, C06 weighs in pounds and C08 includes extra `H` lines. The parser verifies the checksum on the stripped original text before normalizing any field. It multiplies pounds by 0.4536 and rounds half up to two decimal places before applying the 0.50–120.00 kg range.

## Problems I found in the files

Each example points to the original physical line. Rows that fail several rules receive the first applicable reason.

| Reason | Rows | Example | Observation |
|---|---:|---|---|
| `malformed` | 6 | [C01_2026-11-15_M.kl3, line 56](exports/C01_2026-11-15_M.kl3#L56) | The fine leaf count is `--`. |
| `bad_checksum` | 12 | [C02_2026-11-14_E.kl3, line 32](exports/C02_2026-11-14_E.kl3#L32) | The supplied checksum `09` differs from the computed value. |
| `duplicate_token` | 8 | [C01_2026-11-14_E.kl3, line 30](exports/C01_2026-11-14_E.kl3#L30) | Token `0018` was already used. |
| `unknown_grower` | 6 | [C03_2026-11-14_M.kl3, line 33](exports/C03_2026-11-14_M.kl3#L33) | G0614 is absent from the register. |
| `inactive_grower` | 4 | [C02_2026-11-15_M.kl3, line 11](exports/C02_2026-11-15_M.kl3#L11) | G0105 has status `left`. |
| `qty_out_of_range` | 5 | [C01_2026-11-15_E.kl3, line 48](exports/C01_2026-11-15_E.kl3#L48) | The scale recorded 199.99 kg. |
| `flc_out_of_range` | 5 | [C01_2026-11-15_E.kl3, line 26](exports/C01_2026-11-15_E.kl3#L26) | Clonal fine leaf count was 96.5%, above 95%. |
| `moisture_out_of_range` | 4 | [C02_2026-11-14_M.kl3, line 22](exports/C02_2026-11-14_M.kl3#L22) | The probe read 0.3%, below 0.5%. |
| `cancelled` | 11 | [C01_2026-11-14_E.kl3, line 21](exports/C01_2026-11-14_E.kl3#L21) | Line 23 cancels token `0013` for re-weighing. |

### File warnings and ignored lines

- [C07_2026-11-15_E.kl3, line 57](exports/C07_2026-11-15_E.kl3#L57) ends mid-record, with no `#END`. Earlier valid records were retained.
- [C03_2026-11-14_E.kl3, line 62](exports/C03_2026-11-14_E.kl3#L62) reports 55 records. The file contains 54 `R` lines, counting rejects too.
- [C08_2026-11-14_E.kl3, line 34](exports/C08_2026-11-14_E.kl3#L34) contains `H|16:35|95`, one of 15 ignored messages. These messages do not count as deliveries.

## Large files

Run `python -m tools.benchmark` from the repository root. It repeats accepted records from the largest export, assigns unique four-digit tokens and recalculates checksums. The temporary file is removed when the run ends.

On Windows with Python 3.15.2, the 2,899-byte source `C03_2026-11-14_M.kl3` produced a 289,941-byte file with 7,465 bags. Both runs returned identical results with zero rejects.

| Matching strategy | Median of 7 parses | Peak traced Python memory |
|---|---:|---:|
| Before, module-level `re.fullmatch` through a wrapper | 67.22 ms | 6.71 MiB |
| After, precompiled patterns | 53.36 ms | 6.71 MiB |

In the baseline, `cProfile` identified `_validate` as the largest contributor to internal time (0.041 s). The repeated checks made 44,790 calls to `re.fullmatch`. Reusing compiled patterns avoids repeated pattern lookup and the baseline wrapper. Timing, profiling and `tracemalloc` measurements ran separately. Times vary by machine.

## Verification

The test suite checks the worked example, validation order, cancellation, unit conversion, both date formats, error handling and complete coverage of the original bag lines. The supplied checker verifies output structure and totals.

### Unit and integration tests

```text
python -m unittest discover -s tests -v
test_one_changed_digit_changes_checksum (test_checksum.ChecksumTests.test_one_changed_digit_changes_checksum) ... ok
test_real_line_from_sample (test_checksum.ChecksumTests.test_real_line_from_sample) ... ok
test_spec_worked_example (test_checksum.ChecksumTests.test_spec_worked_example) ... ok
test_every_bag_accounted_for_once (test_cli.CommandTests.test_every_bag_accounted_for_once) ... ok
test_missing_paths_print_one_line (test_cli.CommandTests.test_missing_paths_print_one_line) ... ok
test_bad_checksum_does_not_claim_token (test_rules.RuleTests.test_bad_checksum_does_not_claim_token) ... ok
test_bom_crlf_and_spaces (test_rules.RuleTests.test_bom_crlf_and_spaces) ... ok
test_cancel_original_once (test_rules.RuleTests.test_cancel_original_once) ... ok
test_comma_decimals (test_rules.RuleTests.test_comma_decimals) ... ok
test_duplicate_after_unknown_grower (test_rules.RuleTests.test_duplicate_after_unknown_grower) ... ok
test_first_business_rule_wins (test_rules.RuleTests.test_first_business_rule_wins) ... ok
test_inclusive_limits_and_seedling_ceiling (test_rules.RuleTests.test_inclusive_limits_and_seedling_ceiling) ... ok
test_invalid_fields_do_not_claim_token (test_rules.RuleTests.test_invalid_fields_do_not_claim_token) ... ok
test_lb_conversion_precedes_range_check (test_rules.RuleTests.test_lb_conversion_precedes_range_check) ... ok
test_legacy_date (test_rules.RuleTests.test_legacy_date) ... ok
test_lowercase_code_preserves_checksum (test_rules.RuleTests.test_lowercase_code_preserves_checksum) ... ok
test_truncated_keeps_valid_bags (test_rules.RuleTests.test_truncated_keeps_valid_bags) ... ok
test_unknown_lines_and_mismatch (test_rules.RuleTests.test_unknown_lines_and_mismatch) ... ok
test_accepted_records_match_expected (test_sample.SampleFileTests.test_accepted_records_match_expected) ... ok
test_growers_loaded (test_sample.SampleFileTests.test_growers_loaded) ... ok
test_header (test_sample.SampleFileTests.test_header) ... ok
test_no_warnings_on_clean_file (test_sample.SampleFileTests.test_no_warnings_on_clean_file) ... ok
test_rejects_match_expected (test_sample.SampleFileTests.test_rejects_match_expected) ... ok

----------------------------------------------------------------------
Ran 23 tests in 0.210s

OK
```

### Torodo output checker

```text
python tools/check_output.py out
PASS  collections.jsonl exists
PASS  rejects.csv exists
PASS  summary.json exists
PASS  every line of collections.jsonl is valid JSON
PASS  every record has exactly the agreed keys, in order
PASS  dates are YYYY-MM-DD
PASS  shift is M or E
PASS  grower codes are upper case G + 4 digits
PASS  leaf is clonal or seedling
PASS  kg, flc and moisture are JSON numbers, not strings
PASS  all kg values are inside 0.50-120.00
PASS  no two records share centre + date + shift + token
PASS  records are sorted by centre, date, shift (M first), token
PASS  rejects.csv has the agreed header
PASS  every reject has a known reason code
PASS  summary.json has exactly the agreed keys
PASS  summary records_accepted equals lines in collections.jsonl
PASS  summary rejected counts add up to the rows in rejects.csv
PASS  summary kg_accepted equals the sum of kg in collections.jsonl

All shape checks passed.
```

### Missing folder

The command prints one line to standard error and returns exit code 1.

```text
python -m klparse missing --growers growers.csv --out out
Exports folder not found: missing
```
