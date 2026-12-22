from __future__ import annotations

from .activities import SPORTS_STATUS, intake_text, parse_details, parse_drinks
from .db import activity_history, save_drinks, save_sport

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path

from . import get_version
from .dates import TAIPEI as TAIPEI
from .dates import taipei_date_from_datetime as taipei_date_from_datetime
from .dates import taipei_today
from .db import (
    DEFAULT_DB_PATH,
    LEGACY_DB_PATH,
    DatabaseError,
    connect,
    import_csv,
    list_vitals,
    list_weights,
    migrate_legacy_database,
    parse_vital,
    parse_weight,
    upsert_vitals,
    upsert_weight,
)
from .graph import render_graph, render_vital_graph
from .stats import calculate_stats, calculate_trend, format_stats, format_summary


def main(argv: list[str] | None = None, today_provider: Callable[[], date] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        if args.version:
            print(f"weightrail {get_version()}")
            return 0

        stats_requested = args.stats or args.weight == "stats"
        graph_requested = args.weight == "graph"
        if args.stats and args.weight is not None:
            raise ValueError("--stats cannot be combined with a weight")
        vital_values = (
            args.systolic,
            args.diastolic,
            args.resting_heart_rate,
        )
        if any(value is not None for value in vital_values) and not all(
            value is not None for value in vital_values
        ):
            raise ValueError(
                "--systolic, --diastolic, and --resting-heart-rate must be used together"
            )

        drinks = parse_drinks(args.drinks) if args.drinks is not None else None
        ml, abv = parse_details(args.ml, args.abv)
        if ml is not None and drinks is None:
            raise ValueError("Include --drinks with --ml and --abv")
        if args.sport is not None and not args.sport.strip():
            raise ValueError("Enter an activity.")
        if args.sports:
            print(f"Sports — {SPORTS_STATUS}")
        if args.sports and not any((
            args.sport, args.show, args.weight, args.import_path, args.summary, args.stats,
            args.drinks is not None, *vital_values,
        )):
            return 0
        db_path = Path(args.db_path).expanduser()
        if db_path == DEFAULT_DB_PATH and migrate_legacy_database():
            print(
                f"Copied existing Weightrail data from {LEGACY_DB_PATH} to {DEFAULT_DB_PATH}; "
                "the original was kept as a rollback copy.",
                file=sys.stderr,
            )
        with connect(db_path) as connection:
            if args.import_path is not None:
                imported = import_csv(connection, Path(args.import_path).expanduser())
                print(f"Imported {imported} rows.")

            if args.weight is not None and not stats_requested and not graph_requested:
                today = (today_provider or taipei_today)().isoformat()
                weight = parse_weight(args.weight)
                action = upsert_weight(connection, today, weight)
                print(f"{action.title()} {weight:.1f} kg for {today}.")

            if all(value is not None for value in vital_values):
                today = (today_provider or taipei_today)().isoformat()
                systolic = parse_vital(args.systolic, "upper blood pressure")
                diastolic = parse_vital(args.diastolic, "lower blood pressure")
                heart_rate = parse_vital(
                    args.resting_heart_rate,
                    "resting heart rate",
                )
                action = upsert_vitals(
                    connection,
                    today,
                    systolic,
                    diastolic,
                    heart_rate,
                )
                print(
                    f"{action.title()} {systolic}/{diastolic} mmHg and "
                    f"{heart_rate} bpm for {today}."
                )

            if drinks is not None:
                day = (today_provider or taipei_today)().isoformat()
                save_drinks(connection, day, drinks, ml, abv)
            if args.sport:
                day = (today_provider or taipei_today)().isoformat()
                save_sport(connection, day, args.sport)
            history = activity_history(connection) if args.show else []
            entries = list_weights(connection)
            vital_entries = list_vitals(connection)

        if drinks is not None:
            print(f"Alcohol intake for {day}: {intake_text(drinks, ml, abv)}")
        if args.sport:
            print(f"Sports for {day}: {args.sport}")
        for day, count, volume, strength, sport in history:
            if count is not None:
                print(f"{day}  Alcohol intake: {intake_text(count, volume, strength)}")
            if sport:
                print(f"{day}  Sports: {sport}")

        if stats_requested:
            print(format_stats(calculate_stats(entries)))
            return 0

        if graph_requested:
            print(render_graph(entries))
            print(render_vital_graph(vital_entries, "blood_pressure"))
            print(render_vital_graph(vital_entries, "heart_rate"))
            return 0

        if args.summary:
            print(format_summary(calculate_trend(entries)))
            return 0

        if (
            args.show
            or args.weight is not None
            or args.import_path is not None
            or all(value is not None for value in vital_values)
        ):
            print_table(entries, vital_entries)
            print()
            print(render_graph(entries))
            print(render_vital_graph(vital_entries, "blood_pressure"))
            print(render_vital_graph(vital_entries, "heart_rate"))
            print()
            print(format_summary(calculate_trend(entries)))
            return 0

        if drinks is None and not args.sport:
            parser.print_help()
        return 0
    except (DatabaseError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Track daily weight and vital signs in a local SQLite database.",
        epilog=(
            "A positional weight or a complete set of vital-sign options records or "
            "updates today's Asia/Taipei date. "
            "Use 'weightrail stats' for basic statistics or 'weightrail graph' "
            "for the terminal graph. "
            f"Default database: {DEFAULT_DB_PATH}"
        ),
    )
    parser.add_argument(
        "weight",
        nargs="?",
        help="weight in kilograms for today's Asia/Taipei date, or 'stats'/'graph'",
    )
    parser.add_argument("--ml", help="volume per drink in millilitres")
    parser.add_argument("--abv", help="alcohol percentage by volume")
    parser.add_argument("--sport", help="set today's activity, e.g. 'biking, 21 km'")
    parser.add_argument("--sports", action="store_true", help=SPORTS_STATUS)
    parser.add_argument("--drinks", "--alcohol-intake", help="set today's total drinks, e.g. 1.5")
    parser.add_argument("--show", action="store_true", help="show recorded rows, terminal graph, and trend summary")
    parser.add_argument("--summary", action="store_true", help="show only the numeric trend summary")
    parser.add_argument("--stats", action="store_true", help="show basic weight statistics")
    parser.add_argument("--import", dest="import_path", help="import date,weight_kg CSV rows and update existing dates")
    parser.add_argument("--systolic", help="upper blood pressure in mmHg")
    parser.add_argument("--diastolic", help="lower blood pressure in mmHg")
    parser.add_argument(
        "--resting-heart-rate",
        help="resting heart rate in beats per minute",
    )
    parser.add_argument("--db-path", default=str(DEFAULT_DB_PATH), help="SQLite database path")
    parser.add_argument("--version", action="store_true", help="show version and exit")
    return parser


def print_table(entries, vital_entries=()) -> None:
    weights = {entry.date: entry.weight_kg for entry in entries}
    vitals = {entry.date: entry for entry in vital_entries}
    dates = sorted(weights.keys() | vitals.keys())
    if not dates:
        print("No measurements recorded.")
        return

    print("Date        Weight kg  Blood pressure mmHg  Resting HR bpm")
    print("----------  ---------  -------------------  --------------")
    for day in dates:
        weight = f"{weights[day]:.1f}" if day in weights else "-"
        vital = vitals.get(day)
        pressure = f"{vital.systolic_mmhg}/{vital.diastolic_mmhg}" if vital else "-"
        heart_rate = str(vital.resting_heart_rate_bpm) if vital else "-"
        print(f"{day}  {weight:>9}  {pressure:>19}  {heart_rate:>14}")


def print_vitals_table(entries) -> None:
    if not entries:
        print("No vitals recorded.")
        return

    print("Date        Blood pressure  Resting bpm")
    print("----------  --------------  -----------")
    for entry in entries:
        pressure = f"{entry.systolic_mmhg}/{entry.diastolic_mmhg}"
        print(f"{entry.date}  {pressure:>14}  {entry.resting_heart_rate_bpm:11d}")
