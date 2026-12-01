"""Flat base bet on Banker every hand."""

from . import BANKER, PLAYER, Bet, Strategy, register


@register("flat-banker")
class FlatBanker(Strategy):
    title = "Flat Banker"
    rules = ["Bet the base amount on Banker every hand.", "Never change the bet."]
    side = BANKER

    def __init__(self, base_bet: float = 5):
        self.base_bet = base_bet

    def next_bet(self, table):
        return Bet(self.side, self.base_bet)


@register("flat-player")
class FlatPlayer(FlatBanker):
    title = "Flat Player"
    rules = ["Bet the base amount on Player every hand.", "Never change the bet."]
    side = PLAYER
