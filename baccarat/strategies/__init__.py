"""Betting strategies.

To add a strategy, drop a new module in this folder with a class like:

    @register("my-strategy")
    class MyStrategy(Strategy):
        title = "My strategy"
        rules = ["Plain-English rule 1", "Rule 2"]

        def __init__(self, base_bet=5):
            self.base_bet = base_bet
            self.reset()

        def reset(self):                       # called at the start of every session
            ...

        def next_bet(self, table):             # -> Bet(side, amount), or None to walk away
            ...

        def on_result(self, bet, result, hand, table):
            ...                                # result is WIN, LOSS or PUSH

It is picked up automatically: `python -m baccarat run my-strategy`.
"""

from __future__ import annotations

import importlib
import pkgutil
from dataclasses import dataclass, field

from ..game import BANKER, PLAYER, TIE, Hand  # re-exported for strategy modules

WIN, LOSS, PUSH = "win", "loss", "push"


@dataclass(frozen=True)
class Bet:
    side: str      # PLAYER, BANKER or TIE
    amount: float


@dataclass
class Table:
    """What a strategy can see when deciding its next bet."""
    bankroll: float
    start_bankroll: float
    hand_no: int = 0                                 # hands played so far this session
    history: list[str] = field(default_factory=list)  # past outcomes, e.g. ["B", "P", "T", ...]

    @property
    def profit(self) -> float:
        return self.bankroll - self.start_bankroll


class Strategy:
    key: str = ""
    title: str = ""
    rules: list[str] = []

    def reset(self) -> None:
        pass

    def next_bet(self, table: Table) -> Bet | None:
        raise NotImplementedError

    def on_result(self, bet: Bet, result: str, hand: Hand, table: Table) -> None:
        pass


REGISTRY: dict[str, type[Strategy]] = {}


def register(key: str):
    def wrap(cls: type[Strategy]) -> type[Strategy]:
        cls.key = key
        REGISTRY[key] = cls
        return cls
    return wrap


def get(key: str) -> type[Strategy]:
    _load_all()
    if key not in REGISTRY:
        raise KeyError(f"Unknown strategy {key!r}. Available: {', '.join(sorted(REGISTRY))}")
    return REGISTRY[key]


def all_strategies() -> dict[str, type[Strategy]]:
    _load_all()
    return dict(sorted(REGISTRY.items()))


def _load_all() -> None:
    for mod in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{mod.name}")


__all__ = ["Bet", "Table", "Strategy", "register", "get", "all_strategies",
           "PLAYER", "BANKER", "TIE", "WIN", "LOSS", "PUSH", "Hand"]
