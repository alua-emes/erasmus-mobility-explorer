# Erasmus+ Mobility Explorer

**Which countries send and receive the most Erasmus+ mobility participants, how have flows changed over time, and how efficiently can a PostgreSQL pipeline process 588,109 records?**

Individual project for *Computational Infrastructures for Data Science* (CIDS), LUISS.

## Team

**Individual project** by Alua Ilyassova, completed as part of the CIDS course (non-attending student). Expected workload: approximately 30 hours.

## Interactive Dashboard

Explore the analytical findings, architecture overview, and benchmark measurements in the interactive dashboard:
- **Live URL (GitHub Pages):** https://alua-emes.github.io/erasmus-mobility-explorer/dashboard.html
- **Local file:** `docs/dashboard.html` (open directly in any browser without a server)

## How to run

Requirements: Docker Desktop (or Docker Engine with Compose) and Git. Nothing else needs to be installed.

```bash
git clone https://github.com/alua-emes/erasmus-mobility-explorer.git
cd erasmus-mobility-explorer
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
docker compose up --build
```

If PostgreSQL already runs on your machine and port 5432 is taken, set another port in `.env` (for example `POSTGRES_HOST_PORT=5433`). The port is only used by the local notebook; the pipeline reaches the database inside the Docker network.

The pipeline checks the local dataset and downloads it from Zenodo if missing or invalid (about 18 MB, MD5-verified), creates the table, loads the data, validates it, runs the SQL analysis and writes the results to `data/processed/sql/`. Success is indicated by `PIPELINE COMPLETED SUCCESSFULLY`. The `pipeline` container then exits with code 0 while PostgreSQL keeps running.

To stop: `docker compose down` (the database volume is kept). To reset the PostgreSQL volume: `docker compose down -v` (destructive: deletes the stored database, not the host CSV files).

## Data

| Attribute | Description |
|---|---|
| Dataset | Erasmus+ student mobility flows between NUTS regions, 2014–2023 |
| File | `Erasmus_2014-2023_aggregate_NUTS.csv` (semicolon-separated, 588,109 rows, 5 used columns) |
| Source | [Zenodo, version 1.1](https://doi.org/10.5281/zenodo.16737523), derived from the European Commission's Erasmus+ raw data |
| Licence | CC BY 4.0 |
| Privacy | Aggregated regional flows only, no personal data |
| Integrity check | MD5 `048259d0c7fad5e792e13d0642aee0d8`; existing local file verified on 19 November 2026 |

More details: `docs/data_sources.md`.

## Design decisions (the six questions)

1. **Question.** Which countries send and receive the most Erasmus+ mobility participants, how did flows change over time, and how does pipeline resource usage change with data size?
2. **Data.** The Zenodo file above, downloaded by script, no login needed.
3. **Database: PostgreSQL (SQL), and why.** The dataset has a consistent tabular structure and requires filtering, grouping, aggregation and integrity validation. PostgreSQL supports these operations efficiently through SQL.
The database enforces data integrity through a primary key, NOT NULL constraints, valid year ranges, positive mobility counts and a unique constraint on the origin–destination–year combination at the regional level.
Four stored generated columns derive country codes and geographical indicators directly from the original regional codes. This reduces repetitive transformations and simplifies analytical queries.
4. **Processing.** In SQL: annual international mobility, incoming and outgoing mobility per country (net balance), a normalised balance index, and bilateral country-to-country flows. Domestic flows are excluded from the international analysis.
5. **Output.** Four CSV files in `data/processed/sql/`, a static interactive HTML dashboard (`docs/dashboard.html`), and a report notebook (`notebooks/02_cids_report.ipynb`) with the reference analysis, the SQL cross-check, and the measurement tables.
6. **Measurements.** Time and disk at 25%, 50% and 100% of the data, three runs each; container peak memory on the full data, three runs; and an index experiment (see below).

## Architecture

```mermaid
flowchart LR
    Z[("Zenodo<br/>CSV file")] -- "HTTPS download" --> P
    subgraph compose["docker compose"]
        P["pipeline<br/>Python 3.12"] -- "COPY rows" --> D[("db<br/>PostgreSQL 16")]
        D -- "SQL results" --> P
    end
    P -- "4 CSV files" --> O["data/processed/sql/"]
    O --> N["Local Jupyter notebook<br/>(report)"]
    O --> W["Interactive dashboard<br/>(docs/dashboard.html)"]
```

- `db`: official `postgres:16` image, data stored in the named volume `postgres_data`, with a healthcheck (`pg_isready -h localhost`).
- `pipeline`: built from the `Dockerfile`, starts only when the database is healthy, reaches it by the service name `db`.
- Settings (database name, user, password) come from `.env`, which is never committed. `.env.example` is the template.

## Measurements

Laptop: Intel Core i5-1240P (12 cores, 16 threads), about 16 GB RAM (7.57 GiB available to Docker), Windows with WSL 2, PostgreSQL 16.16. The scalability table reports the original benchmark results (three runs per data size); peak memory was measured separately with `scripts/measure_memory.py` (three runs on the full data). Raw results are in `docs/benchmarks/`.

| Measurement | 25% | 50% | 100% |
|---|---:|---:|---:|
| Records | 147,027 | 294,054 | 588,109 |
| CSV size (MiB) | 4.50 | 9.00 | 17.44 |
| Loading time (s) | 0.656 | 1.197 | 2.838 |
| Annual query (ms) | 17.66 | 27.78 | 40.38 |
| Country balance (ms) | 49.45 | 63.13 | 87.44 |
| Relative imbalance (ms) | 50.82 | 61.34 | 88.65 |
| Bilateral query (ms) | 30.73 | 38.78 | 58.76 |
| Benchmark pipeline time (s) | 0.949 | 1.551 | 3.303 |
| Database size on disk (MiB) | 27.33 | 46.43 | 85.58 |
| Table and indexes (MiB) | 19.80 | 38.89 | 78.04 |

**Peak container memory** (full dataset, three runs of `src/pipeline.py` with `scripts/measure_memory.py`; raw values in `docs/benchmarks/memory_results_runs.csv`):

| Run | Pipeline: cgroup peak (MiB) | PostgreSQL: cgroup peak (MiB) | PostgreSQL: `docker stats` max (MiB) | `docker stats` samples |
|---:|---:|---:|---:|---:|
| 1 | 110.21 | 287.03 | 115.80 | 4 |
| 2 | 34.57 | 266.97 | 108.20 | 4 |
| 3 | 34.68 | 165.79 | 105.50 | 3 |
| Mean | 59.82 | 239.93 | 109.83 | |

Two different measures are reported and should not be mixed:

- **cgroup peak** is the Linux cgroup memory high-water mark of each container (`memory.peak`). It **includes page cache**: file data the container read or wrote, such as the CSV and the PostgreSQL data files. It is therefore an upper bound on process memory, not the memory of the Python or PostgreSQL processes alone. Each run uses freshly created containers, so each value covers exactly one run.
- **`docker stats` max** is the largest of the `docker stats` readings taken for the database container while the pipeline ran. Docker subtracts inactive page cache, so this is closer to the memory of the PostgreSQL processes. It was sampled only about once per second (3–4 samples per run), so short peaks can be missed. It is **not available for the pipeline container**, whose run is too short to sample; those cells are left empty rather than estimated.

The cgroup peaks vary much more between runs (pipeline 34.57–110.21 MiB, PostgreSQL 165.79–287.03 MiB) than the `docker stats` values (105.50–115.80 MiB). This is consistent with page cache: Linux charges a cached file page to the container that first reads it, and later runs can reuse pages that are already cached. The first pipeline run is kept in the table and in the mean. The pipeline and database peaks were not necessarily simultaneous, so their sum is not a measured system-wide peak. Memory was measured only on the full dataset.

**Index experiment** (query filtering by origin country and year, full data):

| Measurement | Without additional index | With additional index |
|---|---:|---:|
| Server-side execution time (ms, EXPLAIN ANALYZE, average of 3 runs) | 23.689 | 0.073 |
| Scan type | Sequential Scan | Index Scan |
| Additional index size (MiB) | - | 3.98 |
| Index creation time (s) | - | 0.339 |

The experiment evaluates a selective query filtering
international mobility by origin country (Albania)
and year (2022).

The additional partial composite index is created on
`(origin_country, year)` with the condition
`same_country = FALSE`.

The server-side execution time reported by EXPLAIN ANALYZE
decreased by approximately 323 times. This figure excludes
planning time and the client round trip, so the speedup seen
by a client is smaller. Query results were verified to be
identical before and after index creation.

The test query is not one of the four analytical workloads.
Those queries aggregate almost the whole table, so they would
still use a sequential scan and would not benefit from this
index; it was therefore not added to the schema.

### What the numbers mean

- **Loading grows roughly in proportion to the data over the tested range.** 4× more data took about 4.3× longer to load (0.66 s → 2.84 s). Per record this is 4.46, 4.07 and 4.82 µs; the second doubling (50% → 100%) took 2.37× longer. Three sizes cannot distinguish linear from mildly super-linear growth. Loading is the slowest step of the pipeline.
- **Query times grew less than proportionally, mainly because of fixed costs.** The annual query became 2.3× slower with 4× the data; the other three took 1.7–1.9×. Each timing includes the client fetch, result transfer and CSV export, which do not grow with the table at this scale. This does not mean the queries scale sub-linearly: a full-table aggregation reads every row.
- **The database is about 5× larger than the CSV** (85.6 MiB vs 17.4 MiB). Storage includes tables, indexes and database overhead. The whole database grew 3.1× for 4× the records because about 7.5 MiB is fixed catalogue overhead; the table and its indexes alone grew 3.94×.
- **Container memory was modest.** Across three full-data runs, the PostgreSQL container's cgroup peak (including page cache) was 165.79–287.03 MiB and its `docker stats` maximum 105.50–115.80 MiB, far below the 7.57 GiB available to Docker. The pipeline container's cgroup peak was 34.57–110.21 MiB. Memory at other data sizes was not measured.
- **An index helps a lot on selective queries.** The filtered query's server-side execution became about 320× faster for 4 MiB of extra disk. This applies to that selective query only; the four analytical queries do not benefit from it.
- **Sample files.** The 25% and 50% samples are written by Python's `csv.writer` with `\r\n` line endings, while the 100% run uses the original file (`\n`). The sample CSV sizes are therefore about 1 byte per row larger than an exact fraction of the original (4.50 MiB instead of 4.36 MiB at 25%).

### Production image

Jupyter and ipykernel are development dependencies installed locally with `uv sync`. The production image is built with `uv sync --locked --no-dev --no-install-project`. On 19 November 2026, a no-cache build of the final `main` branch used 405 MB of disk (97.3 MB content size, Docker CLI) and did not contain Jupyter or ipykernel. No pre-optimization image size was recorded for comparison. Single-run pipeline timings are listed under *Reproducibility Verification*; they are separate from the benchmark averages above.

## Main results

- International mobility fell by 47.6% in 2020 (299,401 → 156,916 movements) and by 2023 recovered to 92.8% of its 2019 level (277,771).
- Spain is the leading destination (397,720 movements). France is the largest net sender (−130,007), and the United Kingdom has the largest positive balance (+73,466).
- 639 of the 666 possible country pairs among 37 countries have at least one recorded flow (96% connection density).
- Domestic flows account for about 0.15% of records (884 of 588,109) and 0.10% of the mobility count.

## Database validation

| Metric | Result |
|---|---:|
| Total records | 588,109 |
| Total mobility count | 2,554,116 |
| International records | 587,225 |
| International mobility count | 2,551,560 |
| Years | 10 |
| Directional country connections | 1,217 |

The notebook contains the pandas reference analysis for comparison with SQL results.

## How to reproduce the benchmarks

First, complete the pipeline execution described
in the How to run section.

### Scalability benchmark

```bash
docker compose run --rm pipeline uv run --no-sync python -u src/benchmark.py
```

The benchmark uses three dataset fractions
(25%, 50%, 100%), three repetitions and a fixed
random seed of 42.

Measurements include loading time, PostgreSQL ANALYZE,
validation, analytical queries and storage usage.

Dataset downloading, sample preparation and Docker
startup are excluded from benchmark execution time.

### Memory measurement

Run on the host (Python standard library only), after `docker compose build`:

```bash
python scripts/measure_memory.py            # 3 runs of the full pipeline
```

Each run recreates the database container (the data volume is kept) and runs the pipeline in a fresh container, so both cgroup peak counters cover only that run. The database container is also sampled with `docker stats`, which excludes inactive page cache. Results: `data/processed/sql/memory_results_runs.csv`. The three recorded runs reported above are copied to `docs/benchmarks/memory_results_runs.csv`. `docs/benchmarks/memory_results.csv` holds an earlier single manual reading of `memory.peak` (pipeline 98.84 MiB, PostgreSQL 289.13 MiB), which this measurement replaces.

### Index benchmark

```bash
docker compose run --rm pipeline uv run --no-sync python -u src/benchmark_indexes.py
```

The index experiment requires the full dataset.

It compares a selective query before and after creating
an additional partial composite index on
(origin_country, year).

Query execution is measured with EXPLAIN ANALYZE BUFFERS
(server-side execution time; planning time and the client
round trip are not included).
The experimental index is removed through transaction
rollback.

Benchmark outputs are saved in `data/processed/sql/`.

Recorded experimental results are available in
`docs/benchmarks/`.

## Project structure

```text
erasmus-mobility-explorer/
├── data/                          # local inputs and generated outputs
├── docs/
│   ├── benchmarks/                 # recorded measurement CSV files
│   ├── dashboard.html              # interactive HTML results dashboard
│   └── data_sources.md
├── notebooks/02_cids_report.ipynb  # analysis and performance report
├── sql/                            # schema.sql, analysis.sql;
│                                   # validation.sql = ad-hoc checks for psql
├── src/
│   ├── download_data.py            # download + checksum
│   ├── pipeline.py                 # runs all steps
│   ├── load_database.py, run_analysis.py, database.py
│   ├── validation.py               # reference totals + database check
│   └── benchmark.py, benchmark_indexes.py
├── scripts/measure_memory.py       # host-side memory measurement
├── legacy/                         # early pandas exploration, not used
├── Dockerfile, docker-compose.yml, .env.example
└── pyproject.toml, uv.lock
```

## Notebook

To open the report locally, install uv if needed, run `uv sync`, run the pipeline once (`docker compose up --build`), keep the database running (`docker compose up -d db`), and select the project environment as the Jupyter kernel. The notebook connects to `127.0.0.1` on `POSTGRES_HOST_PORT` (default 5432). To re-execute every cell and save the outputs:

```bash
uv run jupyter nbconvert --to notebook --execute --inplace notebooks/02_cids_report.ipynb
```

## Who did what

All project components (data exploration, PostgreSQL schema and queries, Docker, benchmarks, notebook, README and report) were completed individually. Actual hours were not tracked; the expected workload is approximately 30 hours.

## Reproducibility Verification

On November 19, 2026, the project was tested using a fresh
GitHub clone in a separate directory with a newly created
PostgreSQL volume.

The documented setup instructions were sufficient to:

- Build the Docker image.
- Initialize a new PostgreSQL database.
- Automatically download and verify the dataset.
- Load all 588,109 records.
- Pass database validation.
- Generate all four analytical CSV outputs.

The pipeline completed successfully with exit code 0.

| Single run (19 November 2026, same laptop) | Loading | Pipeline | Exit code |
|---|---:|---:|---:|
| Fresh clone, new volume, dataset downloaded | 3.756 s | 10.409 s (includes download) | 0 |
| No-cache build of final `main`, existing checksum-verified CSV | 3.998 s | 4.922 s | 0 |

Docker build caching was available during the fresh-clone test, which preceded the final dependency-optimization merge. Both runs used the same computer; reproducibility on other hardware was not tested. Console logs of these runs were not kept.

## Limitations

- All measurements come from one laptop and three data sizes; caches were not cleared between runs.
- Memory was measured in three runs on the full dataset only; the cgroup peak includes page cache, and `docker stats` was sampled about once per second for the database only.
- The index experiment covers one selective query and reports server-side execution time only.
- The pipeline's reference totals (`src/validation.py`) belong to the MD5-pinned dataset version; the benchmark derives its expected totals from each sample file instead.
- NMBI is scale-free, so countries with very small volumes reach extreme values (Switzerland: 2,011 incoming, 1 outgoing, NMBI 0.999). Rankings by NMBI should be read together with total volume.
