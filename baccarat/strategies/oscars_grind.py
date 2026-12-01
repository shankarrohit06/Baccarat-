"""Oscar's Grind on Banker."""

from . import BANKER, PUSH, WIN, Bet, Strategy, register


@register("oscars-grind")
class OscarsGrind(Strategy):
    title = "Oscar's Grind (Banker)"
    rules = [
        "Always bet Banker. Each series aims for +1 unit; start at 1 unit.",
        "After a loss, keep the same bet.",
        "After a win, raise the bet by 1 unit, but never more than needed to finish the series at +1 unit.",
        "When the series reaches +1 unit or more, start a new series at 1 unit.",
        "Tie: the bet pushes, so repeat it. (Units are counted at even money; commission is ignored.)",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.units = 1
        self.series = 0        # series profit in units

    def next_bet(self, table):
        return Bet(BANKER, self.units * self.base_bet)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        if result == WIN:
            self.series += self.units
            if self.series >= 1:
                self.units, self.series = 1, 0
            else:
                self.units = min(self.units + 1, 1 - self.series)
        else:
            self.series -= self.units
