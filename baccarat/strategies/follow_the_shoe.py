"""Follow the last winner."""

from . import BANKER, LOSS, PLAYER, PUSH, Bet, Strategy, register


@register("follow-the-shoe")
class FollowTheShoe(Strategy):
    title = "Follow the shoe"
    rules = [
        "Start with the base bet on Banker.",
        "Bet the same flat amount on whichever side (Player or Banker) won the last non-tie hand.",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.side = BANKER
        self.amount = self.base_bet

    def next_bet(self, table):
        return Bet(self.side, self.amount)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        # a loss means the other side won; a win means our side did
        winner = bet.side if result != LOSS else (PLAYER if bet.side == BANKER else BANKER)
        self.side = winner
        self.after(result)

    def after(self, result):
        pass


@register("follow-martingale")
class FollowMartingale(FollowTheShoe):
    title = "Follow the shoe martingale"
    rules = [
        "Start with the base bet on Banker.",
        "Bet on whichever side (Player or Banker) won the last non-tie hand.",
        "After a loss, double the bet; after a win, go back to the base bet.",
        "Tie: the bet pushes, so repeat it.",
    ]

    def after(self, result):
        self.amount = self.amount * 2 if result == LOSS else self.base_bet
