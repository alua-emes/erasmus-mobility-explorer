
import csv

from database import get_connection


# Totals of the pinned source file (Zenodo v1.1, MD5 in download_data.py).
# They are properties of that exact file: the MD5 check guarantees the
# loaded file is the same, so a mismatch means a loading or schema error.
# For any other file (e.g. benchmark samples), use expected_metrics().
REFERENCE_TOTALS = (
    588109,   # records
    2554116,  # total mobility
    587225,   # international records
    2551560,  # international mobility
)


VALIDATION_QUERY = """
    SELECT
        COUNT(*),
        COALESCE(SUM(count), 0),
        COUNT(*) FILTER (
            WHERE same_country = FALSE
        ),
        COALESCE(SUM(count) FILTER (
            WHERE same_country = FALSE
        ), 0)
    FROM mobility;
"""


def expected_metrics(data_path):
    """Compute reference totals directly from the CSV file.

    Independent of PostgreSQL: the domestic/international split is
    derived in Python from the region-code prefixes, while the database
    derives it through its generated columns.
    """

    records = 0
    total_mobility = 0
    international_records = 0
    international_mobility = 0

    with data_path.open(
        encoding="utf-8-sig", newline=""
    ) as file:

        reader = csv.DictReader(file, delimiter=";")

        for row in reader:

            count = int(row["COUNT"])

            records += 1
            total_mobility += count

            if row["ORIGIN"][:2] != row["DESTINATION"][:2]:

                international_records += 1
                international_mobility += count

    return (
        records,
        total_mobility,
        international_records,
        international_mobility,
    )


def validate_database(expected):
    """Compare database-wide totals with the expected totals."""

    with get_connection() as conn:
        with conn.cursor() as cur:

            cur.execute(VALIDATION_QUERY)
            actual = tuple(int(value) for value in cur.fetchone())

    if actual != tuple(expected):
        raise ValueError(
            f"Validation failed: {actual} != {tuple(expected)}"
        )

    return actual
