"""Alternating Player/Banker martingale.

Start with the base bet on Player.
  * Player loses  -> base bet on Banker.
  * Banker loses  -> stay on Banker and double the bet (martingale) until Banker wins.
  * Any win       -> switch sides and go back to the base bet
                     (Banker win -> Player, Player win -> Banker).
  * Tie           -> push; repeat the same bet.
"""

from . import BANKER, PLAYER, PUSH, WIN, Bet, Strategy, register


@register("alt-martingale")
class AlternatingMartingale(Strategy):
    title = "Alternating martingale"
    rules = [
        "Start with the base bet on Player.",
        "Player loses: put the base bet on Banker.",
        "Banker loses: stay on Banker and double the bet until Banker wins.",
        "Any win: switch sides and drop back to the base bet.",
        "Tie: the bet pushes, so repeat it.",
    ]

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet
        self.reset()

    def reset(self) -> None:
        self.side = PLAYER
        self.amount = self.base_bet

    def next_bet(self, table):
        return Bet(self.side, self.amount)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        if result == WIN:
            self.side = BANKER if bet.side == PLAYER else PLAYER
            self.amount = self.base_bet
        elif bet.side == PLAYER:          # lost on Player
            self.side = BANKER
            self.amount = self.base_bet
        else:                             # lost on Banker: double up
            self.amount *= 2
