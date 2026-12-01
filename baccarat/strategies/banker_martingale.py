"""Always bet Banker, doubling after a loss."""

from . import BANKER, LOSS, PUSH, Bet, Strategy, register


@register("banker-martingale")
class BankerMartingale(Strategy):
    title = "Banker martingale"
    rules = [
        "Always bet Banker.",
        "After a loss, double the bet.",
        "After a win, go back to the base bet.",
        "Tie: the bet pushes, so repeat it.",
    ]
    side = BANKER

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.amount = self.base_bet

    def next_bet(self, table):
        return Bet(self.side, self.amount)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        self.amount = self.amount * 2 if result == LOSS else self.base_bet
