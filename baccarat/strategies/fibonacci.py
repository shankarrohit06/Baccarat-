"""Fibonacci progression on Banker."""

from . import BANKER, LOSS, PUSH, Bet, Strategy, register


def fib_units(i: int) -> int:
    a, b = 1, 1
    for _ in range(i):
        a, b = b, a + b
    return a


@register("fibonacci")
class Fibonacci(Strategy):
    title = "Fibonacci (Banker)"
    rules = [
        "Always bet Banker; bet units follow 1, 1, 2, 3, 5, 8, 13, ...",
        "After a loss, move one step forward in the sequence.",
        "After a win, move two steps back (not before the first unit).",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.step = 0

    def next_bet(self, table):
        return Bet(BANKER, fib_units(self.step) * self.base_bet)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        self.step = self.step + 1 if result == LOSS else max(0, self.step - 2)
