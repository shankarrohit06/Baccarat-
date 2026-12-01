"""Always bet Player, doubling after a loss."""

from . import PLAYER, Bet, Strategy, register
from .banker_martingale import BankerMartingale


@register("player-martingale")
class PlayerMartingale(BankerMartingale):
    title = "Player martingale"
    rules = [
        "Always bet Player.",
        "After a loss, double the bet.",
        "After a win, go back to the base bet.",
        "Tie: the bet pushes, so repeat it.",
    ]
    side = PLAYER
