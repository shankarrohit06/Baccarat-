"""Alternating Player/Banker martingale.

Start with the base bet on Player.
  * Player loses  -> base bet on Banker.
  * Banker loses  -> stay on Banker and double the bet (martingale) until Banker wins.
  * Any win       -> switch sides and go back to the base bet
                     (Banker win -> Player, Player win -> Banker).
  * Tie           -> push; repeat the same bet.

Optional max_doubles=N: after N Banker losses in a row, give up the progression and go back to
the base bet on Player (and keep playing). Default None: double until Banker wins.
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
        "Optional (max_doubles): after that many Banker losses in a row, give up the progression "
        "and go back to the base bet on Player.",
    ]

    def __init__(self, base_bet: float = 5, max_doubles: int | None = None):
        if max_doubles is not None and max_doubles < 1:
            raise ValueError("max_doubles must be at least 1 (or None for no limit)")
        self.base_bet = base_bet
        self.max_doubles = max_doubles
        self.reset()

    def reset(self) -> None:
        self.side = PLAYER
        self.amount = self.base_bet
        self.banker_losses = 0            # consecutive Banker losses in the current progression

    def next_bet(self, table):
        return Bet(self.side, self.amount)

    def on_result(self, bet, result, hand, table):
        if result == PUSH:
            return
        if result == WIN:
            self.banker_losses = 0
            self.side = BANKER if bet.side == PLAYER else PLAYER
            self.amount = self.base_bet
        elif bet.side == PLAYER:          # lost on Player
            self.banker_losses = 0
            self.side = BANKER
            self.amount = self.base_bet
        else:                             # lost on Banker: double up
            self.banker_losses += 1
            if self.max_doubles is not None and self.banker_losses >= self.max_doubles:
                self.banker_losses = 0    # give up the progression: start over on Player
                self.side = PLAYER
                self.amount = self.base_bet
            else:
                self.amount *= 2
