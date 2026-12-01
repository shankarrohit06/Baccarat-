"""Paroli (reverse martingale) on Banker."""

from . import BANKER, PUSH, WIN, Bet, Strategy, register


@register("paroli")
class Paroli(Strategy):
    title = "Paroli (Banker)"
    rules = [
        "Always bet Banker, starting with the base bet.",
        "After a win, double the bet.",
        "After 3 wins in a row, take the profit and go back to the base bet.",
        "After any loss, go back to the base bet.",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.amount = self.base_bet
        self.wins = 0

    def next_bet(self, table):
        return Bet(BANKER, self.amount)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        if result == WIN and self.wins < 2:
            self.wins += 1
            self.amount *= 2
        else:                       # third win in a row, or a loss
            self.reset()
