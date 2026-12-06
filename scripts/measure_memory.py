"""Measure peak memory of the db and pipeline containers.

Run on the HOST (not inside a container), from the repository root,
after `docker compose build`:

    python scripts/measure_memory.py              # 3 runs of the pipeline
    python scripts/measure_memory.py --repeats 5
    python scripts/measure_memory.py --script src/benchmark.py

Only the Python standard library is used, so `uv run python ...` or any
Python 3.10+ works.

For each run:
1. The db container is recreated (`up --force-recreate --wait`). The data
   volume is kept, but the container gets a fresh cgroup, so its
   memory.peak counter starts from zero for this run.
2. The pipeline runs in a fresh container (`compose run --rm`). Its own
   cgroup memory.peak is read at the end of the run, so it covers exactly
   this run.
3. While the pipeline runs, `docker stats` is sampled for the db container.
   docker stats reports usage minus inactive page cache, so it is closer
   to process memory than memory.peak, which includes page cache.

Two different measures are therefore recorded:
- cgroup_peak_bytes: Linux cgroup memory high-water mark (v2 memory.peak,
  or v1 memory.max_usage_in_bytes); includes page cache from reading and
  writing files.
- docker_stats_max_bytes: maximum of the sampled docker stats values for
  the db container (sampled roughly once per second, so short spikes can
  be missed). Not available for the short-lived pipeline container.

Results are written to data/processed/sql/memory_results_runs.csv.
"""

import argparse
import csv
import re
import subprocess
import sys
import threading
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/processed/sql/memory_results_runs.csv"

# cgroup v2 (Docker Desktop / WSL 2, modern Linux) exposes memory.peak;
# cgroup v1 exposes memory.max_usage_in_bytes with the same meaning.
PEAK_CMD = (
    "cat /sys/fs/cgroup/memory.peak 2>/dev/null "
    "|| cat /sys/fs/cgroup/memory/memory.max_usage_in_bytes"
)

UNITS = {
    "b": 1,
    "kb": 1000, "mb": 1000**2, "gb": 1000**3,
    "kib": 1024, "mib": 1024**2, "gib": 1024**3,
}


def compose(*args, capture=True, check=True):
    return subprocess.run(
        ["docker", "compose", *args],
        cwd=ROOT,
        capture_output=capture,
        text=True,
        check=check,
    )


def parse_size(text):
    match = re.match(r"\s*([\d.]+)\s*([A-Za-z]+)", text)
    if not match:
        return None
    value, unit = match.groups()
    return int(float(value) * UNITS[unit.lower()])


def read_cgroup_peak(service):
    result = compose(
        "exec", "-T", service, "sh", "-c", PEAK_CMD,
        check=False,
    )
    text = result.stdout.strip()
    return int(text) if text.isdigit() else None


class StatsSampler(threading.Thread):

    def __init__(self, container_id):
        super().__init__(daemon=True)
        self.container_id = container_id
        self.maximum = None
        self.samples = 0
        self.stop_event = threading.Event()

    def run(self):
        while not self.stop_event.is_set():
            result = subprocess.run(
                ["docker", "stats", "--no-stream",
                 "--format", "{{.MemUsage}}", self.container_id],
                capture_output=True, text=True,
            )
            usage = parse_size(result.stdout.split("/")[0])
            if usage is not None:
                self.samples += 1
                self.maximum = max(self.maximum or 0, usage)

    def stop(self):
        self.stop_event.set()
        self.join()


def measure_once(run, script):

    print(f"\n=== Run {run}: recreating db container ===", flush=True)
    compose("up", "-d", "--force-recreate", "--wait", "db", capture=False)

    db_id = compose("ps", "-q", "db").stdout.strip()

    sampler = StatsSampler(db_id)
    sampler.start()

    print(f"Running {script} in a fresh pipeline container...", flush=True)

    # Print the container's own cgroup peak as the last line of output.
    command = (
        f"uv run --no-sync python -u {script} "
        f"&& echo MEMORY_PEAK=$({PEAK_CMD})"
    )

    start = time.perf_counter()
    result = compose(
        "run", "--rm", "--no-deps", "pipeline", "sh", "-c", command,
        check=False,
    )
    elapsed = time.perf_counter() - start

    sampler.stop()
    db_peak = read_cgroup_peak("db")

    print(result.stdout[-2000:])
    if result.returncode != 0:
        print(result.stderr[-2000:], file=sys.stderr)
        raise SystemExit(
            f"Run {run}: {script} failed with exit code {result.returncode}"
        )

    match = re.search(r"MEMORY_PEAK=(\d+)", result.stdout)
    pipeline_peak = int(match.group(1)) if match else None

    return [
        {
            "run": run,
            "script": script,
            "container": "pipeline",
            "cgroup_peak_bytes": pipeline_peak,
            "docker_stats_max_bytes": "",
            "docker_stats_samples": "",
            "run_seconds": round(elapsed, 3),
        },
        {
            "run": run,
            "script": script,
            "container": "db",
            "cgroup_peak_bytes": db_peak,
            "docker_stats_max_bytes": sampler.maximum,
            "docker_stats_samples": sampler.samples,
            "run_seconds": round(elapsed, 3),
        },
    ]


def main():

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--script", default="src/pipeline.py")
    args = parser.parse_args()

    rows = []
    for run in range(1, args.repeats + 1):
        rows.extend(measure_once(run, args.script))

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    mib = 1024**2
    print("\nRun  Container  cgroup peak (MiB)  docker stats max (MiB)")
    for row in rows:
        peak = row["cgroup_peak_bytes"]
        stats = row["docker_stats_max_bytes"]
        print(
            f"{row['run']:>3}  {row['container']:<9}  "
            f"{peak / mib if peak else float('nan'):>17.2f}  "
            f"{stats / mib if stats else float('nan'):>22.2f}"
        )
    print(f"\nSaved: {OUTPUT}")


if __name__ == "__main__":
    main()
