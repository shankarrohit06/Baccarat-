"""D'Alembert on Banker."""

from . import BANKER, LOSS, PUSH, Bet, Strategy, register


@register("dalembert")
class DAlembert(Strategy):
    title = "D'Alembert (Banker)"
    rules = [
        "Always bet Banker, starting with one base unit.",
        "After a loss, add one base unit to the bet.",
        "After a win, take one base unit off the bet (never below one unit).",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.units = 1

    def next_bet(self, table):
        return Bet(BANKER, self.units * self.base_bet)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        self.units = self.units + 1 if result == LOSS else max(1, self.units - 1)
