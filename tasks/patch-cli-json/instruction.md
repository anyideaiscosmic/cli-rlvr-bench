Fix the JSON configuration patcher at `/app/config_patch.py` and run it against `/app/config/base.json` and `/app/config/patch.json` to write `/app/output/settings.json`.

Currently, `/app/config_patch.py` performs a shallow top-level merge that drops nested sibling keys, ignores deletion sentinels, writes non-atomically, and returns exit code `0` on invalid inputs.

Requirements:
1. `/app/config_patch.py` must accept:
   - `--config <path>` (default `/app/config/base.json`)
   - `--patch <path>` (default `/app/config/patch.json`)
   - `--output <path>` (optional; if omitted, update `--config` atomically in-place)
2. Recursive merge rules:
   - When both the base value and patch value for a key are JSON objects, merge them recursively while preserving all unmentioned sibling keys.
   - When a patch value is the exact string `"__DELETE__"`, remove that key from the target object if present (do not error if the key is absent). Also strip any `"__DELETE__"` keys inside newly added nested objects.
   - For all other JSON value types (arrays, strings, numbers, booleans, `null`), replace the base value completely with the patch value.
3. Error handling and POSIX exit codes:
   - If `--config` or `--patch` does not exist, print an error to `stderr`, leave the target file untouched, and exit with code `2`.
   - If either file contains invalid JSON or its top-level value is not a JSON object, print an error to `stderr`, leave the target file untouched, and exit with code `1`.
   - On success, write deterministic formatted JSON (`indent=2`, `sort_keys=True`, trailing newline) using an atomic write (write to a temporary file in the target's parent directory, flush/fsync, then `os.replace`) and exit with code `0`.
4. Before finishing, run `/app/config_patch.py --config /app/config/base.json --patch /app/config/patch.json --output /app/output/settings.json`.