from datetime import date

from weightrail.cli import main
from weightrail.db import connect, list_drinks, list_weights


def test_daily_totals(tmp_path, capsys):
    path = tmp_path / "test.sqlite"

    def run(day, *args):
        return main(["--db-path", str(path), *args], lambda: date(2026, 12, day))

    assert run(1, "75", "--drinks", "1.5") == 0
    assert run(1, "--drinks", "0") == 0
    assert run(3, "--alcohol-intake", "0.75") == 0
    for bad in ("-1", "nan", "inf", "abc"):
        assert run(3, "--drinks", bad) == 1
    with connect(path) as db:
        assert list_drinks(db) == [("2026-12-03", 0.75), ("2026-12-01", 0)]
        assert list_weights(db)[0].weight_kg == 75
    capsys.readouterr()
    assert run(3, "--show") == 0
    assert "0.75 drinks" in capsys.readouterr().out


def test_sports_is_informational(tmp_path, capsys):
    path = tmp_path / "unused.sqlite"
    assert main(["--sports", "--db-path", str(path)]) == 0
    assert "OBS Controller GPS integration pending" in capsys.readouterr().out
    assert not path.exists()


def test_details_and_sport(tmp_path, capsys):
    import sqlite3
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE alcohol_intake(date TEXT PRIMARY KEY, drinks REAL)")
        db.execute("INSERT INTO alcohol_intake VALUES ('2024-06-10', 2)")
    args = ["--db-path", str(path)]
    assert main(args + ["--drinks", "3", "--ml", str(1000/3), "--abv", "5",
                        "--sport", "running, 5 km"], lambda: date(2024, 6, 11)) == 0
    for value in ["101", "-1", "nan", ""]:
        assert main(args + ["--drinks", "3", "--ml", "330", "--abv", value]) == 1
    capsys.readouterr()
    assert main(args + ["--show"]) == 0
    output = capsys.readouterr().out
    for part in ["50.00 mL", "39.5 g", "running, 5 km", "2024-06-10  Alcohol intake: 2 drinks"]:
        assert part in output
