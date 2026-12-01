"""Command line: python -m baccarat run <strategy> [options]   |   python -m baccarat list"""

from __future__ import annotations

import argparse
import dataclasses
import shlex
import sys
import time
from pathlib import Path

from . import stops, strategies
from .report import build_payload, scan_summary, text_summary, write_html
from .simulate import Settings, run_study


def _value(text: str):
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return {"true": True, "false": False, "none": None}.get(text.lower(), text)


def _common(cmd: argparse.ArgumentParser, sessions: int) -> None:
    cmd.add_argument("strategy")
    cmd.add_argument("-p", "--param", action="append", default=[], metavar="KEY=VALUE",
                     help="strategy setting, e.g. -p base_bet=10 (repeatable)")
    cmd.add_argument("-n", "--sessions", type=int, default=sessions, help=f"sessions to simulate (default {sessions})")
    cmd.add_argument("--bankroll", type=float, default=1000, help="starting bankroll (default 1000)")
    cmd.add_argument("--table-min", type=float, default=5, help="table minimum bet (default 5)")
    cmd.add_argument("--table-max", type=float, default=None, help="table maximum bet (default: none)")
    cmd.add_argument("--commission", type=float, default=0.05, help="Banker commission (default 0.05)")
    cmd.add_argument("--decks", type=int, default=8)
    cmd.add_argument("--max-hands", type=int, default=100_000, help="stop a session that survives this long")
    cmd.add_argument("--when-short", choices=["all-in", "stop"], default="all-in",
                     help="if the next bet is more than you have: bet what's left, or stop (default all-in)")
    cmd.add_argument("--loss-streak-stop", type=int, default=None, metavar="K",
                     help="walk away after K losing bets in a row (a tie neither counts nor resets the run)")
    cmd.add_argument("--loss-limit", type=float, default=None, metavar="X",
                     help="walk away as soon as the bankroll is X or more below where it started")
    cmd.add_argument("--win-target", type=float, default=None, metavar="X",
                     help="walk away as soon as the bankroll is X or more above where it started")
    cmd.add_argument("--workers", type=int, default=None, metavar="N",
                     help="processes to use (default: one per CPU; results are the same for any N)")
    cmd.add_argument("--seed", type=int, default=1)
    cmd.add_argument("--out", default="reports", help="folder for the HTML report (default reports/)")


def _progress(label: str):
    if not sys.stderr.isatty():
        return None
    return lambda i, n: print(f"\r  {label}... {i:,}/{n:,}", end="", file=sys.stderr)


def _done(label: str, n: int, t0: float) -> None:
    cr = "\r" if sys.stderr.isatty() else ""
    print(f"{cr}  {label} {n:,} sessions in {time.time() - t0:.1f}s{' ' * 10}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m baccarat", description="Baccarat betting-strategy simulator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list the strategies you can run")

    run = sub.add_parser("run", help="simulate a strategy")
    _common(run, 1000)
    run.add_argument("--stop-after", type=int, default=None, metavar="N",
                     help="walk away once N hands have been played (default: play until broke)")
    run.add_argument("--stop-style", choices=["next-win", "exact"], default="next-win",
                     help="with --stop-after: walk away at the first win from hand N on (default), "
                          "or exactly at hand N")

    find = sub.add_parser("find-stop", help="find the stopping hand that ends the most sessions ahead, "
                                            "then re-run with it on fresh shoes")
    _common(find, 5000)
    find.add_argument("--up-to", type=int, default=1000, help="largest stopping hand to try (default 1000)")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        for key, cls in strategies.all_strategies().items():
            print(f"{key:<22} {cls.title}")
            for rule in cls.rules:
                print(f"{'':<24}- {rule}")
        return 0

    try:
        cls = strategies.get(args.strategy)
    except KeyError as e:
        print(e.args[0], file=sys.stderr)
        return 2
    params = {}
    for item in args.param:
        key, _, val = item.partition("=")
        params[key.strip()] = _value(val.strip())

    try:
        settings = Settings(bankroll=args.bankroll, table_min=args.table_min, table_max=args.table_max,
                            commission=args.commission, decks=args.decks, max_hands=args.max_hands,
                            when_short=args.when_short, loss_streak_stop=args.loss_streak_stop,
                            loss_limit=args.loss_limit, win_target=args.win_target)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    command = "python -m baccarat " + " ".join(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))
    scan_result, seed, name = None, args.seed, cls.key

    if args.cmd == "find-stop":
        t0 = time.time()
        scan_result = stops.scan(cls, params, settings, sessions=args.sessions, seed=args.seed,
                                 grid=stops.stop_grid(args.up_to), progress=_progress("scanning"),
                                 workers=args.workers)
        _done("scanned", args.sessions, t0)
        print(scan_summary(scan_result))
        best = scan_result["best"]
        settings = dataclasses.replace(settings, stop_after=best["n"], stop_style=best["style"])
        seed = args.seed + 1          # check the chosen stop on cards it was not chosen from
        name = f"{cls.key}-stop"
        print(f"\nRe-running {args.sessions:,} fresh sessions (seed {seed}) with that stop in place:\n",
              file=sys.stderr)
    elif args.stop_after:
        settings = dataclasses.replace(settings, stop_after=args.stop_after, stop_style=args.stop_style)
        name = f"{cls.key}-stop{args.stop_after}"
    for flag, tag in ((args.loss_streak_stop, "streak"), (args.loss_limit, "loss"), (args.win_target, "win")):
        if flag is not None:
            name += f"-{tag}{flag:g}"

    t0 = time.time()
    study = run_study(cls, params, settings, sessions=args.sessions, seed=seed, progress=_progress("simulating"),
                      workers=args.workers)
    _done("simulated", args.sessions, t0)
    print(file=sys.stderr)
    payload = build_payload(study, command, scan=scan_result)
    path = write_html(payload, Path(args.out) / f"{name}.html")
    print(text_summary(study, payload))
    print(f"\nReport: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
