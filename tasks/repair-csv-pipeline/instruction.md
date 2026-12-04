Fix the CSV cleaning script at `/app/clean_pipeline.py` and run it against `/app/data/sensor_readings.csv` to produce `/app/output/cleaned_sensors.csv`.

Currently, `/app/clean_pipeline.py` sorts timestamps as raw strings without UTC normalization, lets `NaN` values corrupt rolling means, ignores duplicate timestamps, and leaks rolling windows across different sensors.

Requirements:
1. `/app/clean_pipeline.py` must accept `--input <path>` (default `/app/data/sensor_readings.csv`) and `--output <path>` (default `/app/output/cleaned_sensors.csv`), and must generalize to any CSV with header `sensor_id,timestamp,temp_c`.
2. Cleaning and normalization rules:
   - Drop any row with an empty `sensor_id`, an unparseable or timezone-naive `timestamp`, or a non-numeric / non-finite `temp_c` (such as `""`, `"N/A"`, `"NaN"`, `"inf"`, `"-inf"`).
   - Parse every valid ISO-8601 `timestamp` (supporting `Z` and explicit UTC offsets like `+07:00` or `-04:00`), convert it to UTC, and format it as `YYYY-MM-DDTHH:MM:SSZ` (`timestamp_utc`).
   - Deduplicate valid rows by `(sensor_id, timestamp_utc)`: if multiple valid rows share the same key, keep the **last** valid row appearing in input file order.
   - Sort all surviving rows by `(sensor_id ASC, timestamp_utc ASC)`.
3. For each `sensor_id` independently, compute `rolling_mean_3`: the trailing rolling mean of `temp_c` over the current reading and up to the 2 immediately preceding readings for that same sensor (window size 3, `min_periods=1`).
4. Write `/app/output/cleaned_sensors.csv` with exact header:
   `sensor_id,timestamp_utc,temp_c,rolling_mean_3`
   Format both `temp_c` and `rolling_mean_3` to 2 decimal places (e.g., `21.33`).
5. Before finishing, run `/app/clean_pipeline.py` with its default paths so `/app/output/cleaned_sensors.csv` is updated.