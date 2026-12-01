"""Command line: python -m baccarat run <strategy> [options]   |   python -m baccarat list"""

from __future__ import annotations

import argparse
import shlex
import sys
import time
from pathlib import Path

from . import strategies
from .report import build_payload, text_summary, write_html
from .simulate import Settings, run_study


def _value(text: str):
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return {"true": True, "false": False}.get(text.lower(), text)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m baccarat", description="Baccarat betting-strategy simulator")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="list the strategies you can run")

    run = sub.add_parser("run", help="simulate a strategy")
    run.add_argument("strategy")
    run.add_argument("-p", "--param", action="append", default=[], metavar="KEY=VALUE",
                     help="strategy setting, e.g. -p base_bet=10 (repeatable)")
    run.add_argument("-n", "--sessions", type=int, default=1000, help="sessions to simulate (default 1000)")
    run.add_argument("--bankroll", type=float, default=1000, help="starting bankroll (default 1000)")
    run.add_argument("--table-min", type=float, default=5, help="table minimum bet (default 5)")
    run.add_argument("--table-max", type=float, default=None, help="table maximum bet (default: none)")
    run.add_argument("--commission", type=float, default=0.05, help="Banker commission (default 0.05)")
    run.add_argument("--decks", type=int, default=8)
    run.add_argument("--max-hands", type=int, default=100_000, help="stop a session that survives this long")
    run.add_argument("--when-short", choices=["all-in", "stop"], default="all-in",
                     help="if the next bet is more than you have: bet what's left, or stop (default all-in)")
    run.add_argument("--seed", type=int, default=1)
    run.add_argument("--out", default="reports", help="folder for the HTML report (default reports/)")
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

    settings = Settings(bankroll=args.bankroll, table_min=args.table_min, table_max=args.table_max,
                        commission=args.commission, decks=args.decks, max_hands=args.max_hands,
                        when_short=args.when_short)
    t0 = time.time()
    tty = sys.stderr.isatty()
    study = run_study(cls, params, settings, sessions=args.sessions, seed=args.seed,
                      progress=(lambda i, n: print(f"\r  simulating... {i:,}/{n:,}", end="", file=sys.stderr))
                      if tty else None)
    cr = "\r" if tty else ""
    print(f"{cr}  simulated {args.sessions:,} sessions in {time.time() - t0:.1f}s{' ' * 10}\n",
          file=sys.stderr)

    command = "python -m baccarat " + " ".join(shlex.quote(a) for a in (argv if argv is not None else sys.argv[1:]))
    payload = build_payload(study, command)
    path = write_html(payload, Path(args.out) / f"{cls.key}.html")
    print(text_summary(study, payload))
    print(f"\nReport: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
