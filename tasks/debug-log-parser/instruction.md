Fix the log analyzer at `/app/parse_logs.py` and run it against `/app/logs` to write `/app/output/summary.json`.

Currently, `/app/parse_logs.py` crashes on invalid UTF-8 bytes, skips gzipped or nested log files, and miscounts malformed entries.

Requirements:
1. `/app/parse_logs.py` must accept `--input-dir <dir>` (default `/app/logs`) and `--output <path>` (default `/app/output/summary.json`), and must work on any input directory matching this format.
2. Recursively process all files under `--input-dir` ending with `.log` or `.log.gz`. Ignore all other file extensions (e.g., `.txt`, `.md`).
3. Decode file bytes as UTF-8 using replacement characters (`errors="replace"`) so invalid byte sequences never crash the parser.
4. Ignore blank or whitespace-only lines completely. Every non-empty line is valid if and only if it matches:
   `YYYY-MM-DDTHH:MM:SSZ | <LEVEL> | <SERVICE> | status=<INT> | <MESSAGE>`
   where:
   - Timestamp is a valid calendar UTC timestamp (`YYYY-MM-DDTHH:MM:SSZ`).
   - `<LEVEL>` is one of `INFO`, `WARN`, `ERROR`, `CRITICAL`.
   - `<SERVICE>` is a non-empty token with no whitespace.
   - `status=<INT>` has an integer status code in `[100, 599]`.
   - `<MESSAGE>` is non-empty text (and may itself contain `|` characters).
   Any non-empty line failing these checks increments `malformed_lines`.
5. Write a JSON object to `--output` with exact keys:
   - `files_processed` (`int`): count of `.log` and `.log.gz` files processed.
   - `total_valid_lines` (`int`)
   - `malformed_lines` (`int`)
   - `level_counts` (`object`): exact keys `"INFO"`, `"WARN"`, `"ERROR"`, `"CRITICAL"` with integer counts.
   - `service_errors` (`object`): count of `ERROR` + `CRITICAL` lines per service (include only services with count >= 1, sorted alphabetically by key).
   - `http_5xx_count` (`int`): count of valid lines with `500 <= status <= 599`.
6. Before finishing, run `/app/parse_logs.py` with its default paths so `/app/output/summary.json` is generated.