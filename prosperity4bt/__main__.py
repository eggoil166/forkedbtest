# prosperity4bt/__main__.py

import sys
from collections import defaultdict
from datetime import datetime
from functools import reduce
from importlib import import_module, metadata, reload
from pathlib import Path
from typing import Annotated, Any, Optional

from typer import Argument, Option, Typer

from prosperity4bt.data import has_day_data
from prosperity4bt.file_reader import FileReader, FileSystemReader, PackageResourcesReader
from prosperity4bt.metrics import format_risk_metrics_block, risk_metrics_full_period
from prosperity4bt.models import BacktestResult, TradeMatchingMode
from prosperity4bt.open import open_visualizer
from prosperity4bt.runner import run_backtest


app = Typer(context_settings={"help_option_names": ["--help", "-h"]})


def parse_algorithm(algorithm: Path) -> Any:
    sys.path.append(str(algorithm.parent))

    from prosperity4bt import datamodel
    sys.modules["datamodel"] = datamodel

    return import_module(algorithm.stem)


def parse_data(data_root: Optional[Path]) -> FileReader:
    if data_root is not None:
        return FileSystemReader(data_root)
    return PackageResourcesReader()


def parse_days(file_reader: FileReader, days: list[str]) -> list[tuple[int, int]]:
    parsed = []

    for arg in days:
        if "-" in arg:
            r, d = map(int, arg.split("-", 1))
            if has_day_data(file_reader, r, d):
                parsed.append((r, d))
        else:
            r = int(arg)
            for d in range(-5, 100):
                if has_day_data(file_reader, r, d):
                    parsed.append((r, d))

    if not parsed:
        print("No valid days found")
        sys.exit(1)

    return parsed


def parse_out(out: Optional[Path], no_out: bool):
    if out:
        return out
    if no_out:
        return None

    ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return Path.cwd() / "backtests" / f"{ts}.log"


def print_day_summary(result):
    last_timestamp = result.activity_logs[-1].timestamp

    total = 0
    rows = []

    for row in reversed(result.activity_logs):
        if row.timestamp != last_timestamp:
            break
        rows.append(f"{row.columns[2]}: {row.columns[-1]:,.0f}")
        total += row.columns[-1]

    print(*reversed(rows), sep="\n")
    print(f"Total profit: {total:,.0f}")


def version_callback(value: bool):
    if value:
        print(f"prosperity4bt {metadata.version(__package__)}")
        sys.exit(0)


@app.command()
def cli(
    algorithm: Annotated[Path, Argument(...)],
    days: Annotated[list[str], Argument(...)],

    reverse: Annotated[
        bool,
        Option("--reverse", help="Run each day with timestamps reversed"),
    ] = False,

    out: Annotated[Optional[Path], Option()] = None,
    no_out: Annotated[bool, Option("--no-out")] = False,
    data: Annotated[Optional[Path], Option()] = None,
    print_output: Annotated[bool, Option("--print")] = False,
    no_progress: Annotated[bool, Option("--no-progress")] = False,

    version: Annotated[
        bool,
        Option("--version", "-v", is_eager=True, callback=version_callback),
    ] = False,
):
    trader_module = parse_algorithm(algorithm)

    if not hasattr(trader_module, "Trader"):
        print("Trader class missing")
        sys.exit(1)

    file_reader = parse_data(data)
    parsed_days = parse_days(file_reader, days)
    output_file = parse_out(out, no_out)

    show_progress = not no_progress and not print_output

    results = []

    for round_num, day_num in parsed_days:
        print(f"Backtesting {algorithm} on round {round_num} day {day_num}")

        reload(trader_module)
        trader = trader_module.Trader()

        result = run_backtest(
            trader=trader,
            file_reader=file_reader,
            round_num=round_num,
            day_num=day_num,
            print_output=print_output,
            trade_matching_mode=TradeMatchingMode.all,
            no_names=True,
            show_progress_bar=show_progress,
            reverse_intraday=reverse,
        )

        print_day_summary(result)
        print()

        results.append(result)

    metrics = risk_metrics_full_period(results)
    print(format_risk_metrics_block(metrics))


def main():
    print("running dev")
    app()


if __name__ == "__main__":
    main()