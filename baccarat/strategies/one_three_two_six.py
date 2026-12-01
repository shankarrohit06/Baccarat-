"""1-3-2-6 on Banker."""

from . import BANKER, PUSH, WIN, Bet, Strategy, register

UNITS = (1, 3, 2, 6)


@register("one-three-two-six")
class OneThreeTwoSix(Strategy):
    title = "1-3-2-6 (Banker)"
    rules = [
        "Always bet Banker, with units 1, 3, 2, 6 on consecutive wins.",
        "After a win, move on to the next number in the sequence.",
        "After a loss, or after winning the 6, go back to 1 unit.",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.step = 0

    def next_bet(self, table):
        return Bet(BANKER, UNITS[self.step] * self.base_bet)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        self.step = self.step + 1 if result == WIN and self.step < 3 else 0
