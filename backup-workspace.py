"""Create and integrity-check a consistent SQLite backup while ReplayDesk runs."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import app


def backup(source, destination):
    source = Path(source).resolve()
    destination = Path(destination).resolve()
    # Exclusive creation protects an existing backup or the running database.
    with destination.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(destination)) as saved:
                original.backup(saved)
                if saved.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise RuntimeError("Backup failed its integrity check.")
                counts = {table: saved.execute("SELECT count(*) FROM " + table).fetchone()[0]
                          for table in ("runs", "reviews")}
        return counts
    except Exception:
        destination.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--source", type=Path, default=app.DB)
    args = parser.parse_args()
    try:
        counts = backup(args.source, args.destination)
        print("Verified backup", args.destination, "with", counts["reviews"], "reviews and", counts["runs"], "lab runs")
    except (OSError, sqlite3.Error, RuntimeError) as error:
        parser.exit(1, "Backup unavailable - " + str(error) + "\n")
