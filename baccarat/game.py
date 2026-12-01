"""Punto Banco baccarat: an 8-deck shoe dealt with the real tableau (third-card) rules.

Every hand is actually dealt card by card, so streaks, ties and shoe effects
come out the way they do at a real table: Banker wins ~45.9%, Player ~44.6%,
Tie ~9.5% of hands.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

PLAYER, BANKER, TIE = "P", "B", "T"
SIDE_NAMES = {PLAYER: "Player", BANKER: "Banker", TIE: "Tie"}

# Baccarat values of one suit: A=1, 2-9 face value, 10/J/Q/K = 0.
_SUIT = [1, 2, 3, 4, 5, 6, 7, 8, 9, 0, 0, 0, 0]


@dataclass(frozen=True)
class Hand:
    outcome: str            # "P", "B" or "T"
    player_total: int
    banker_total: int
    player_cards: tuple
    banker_cards: tuple


class Shoe:
    """A multi-deck shoe with a cut card and the standard burn on each new shoe."""

    def __init__(self, decks: int = 8, rng: random.Random | None = None,
                 cut_card: int = 14, burn: bool = True):
        self.decks = decks
        self.rng = rng or random.Random()
        self.cut_card = cut_card      # reshuffle once this many cards (or fewer) remain
        self.burn = burn
        self._stacked = False
        self.shuffle()

    @classmethod
    def stacked(cls, cards: list[int]) -> "Shoe":
        """A shoe that deals exactly `cards` in order, never reshuffling (for tests)."""
        shoe = cls.__new__(cls)
        shoe.cards, shoe.pos, shoe.cut_card, shoe._stacked = list(cards), 0, 0, True
        return shoe

    def shuffle(self) -> None:
        self.cards = _SUIT * 4 * self.decks
        self.rng.shuffle(self.cards)
        self.pos = 0
        if self.burn:
            first = self.draw()
            self.pos += first or 10   # burn as many cards as the first card shows (tens burn 10)

    def draw(self) -> int:
        card = self.cards[self.pos]
        self.pos += 1
        return card

    def needs_shuffle(self) -> bool:
        return not self._stacked and len(self.cards) - self.pos <= self.cut_card


def banker_draws(banker_total: int, player_third: int | None) -> bool:
    """The banker's tableau. `player_third` is None when the player stood."""
    if player_third is None:
        return banker_total <= 5
    if banker_total <= 2:
        return True
    if banker_total == 3:
        return player_third != 8
    if banker_total == 4:
        return 2 <= player_third <= 7
    if banker_total == 5:
        return 4 <= player_third <= 7
    if banker_total == 6:
        return player_third in (6, 7)
    return False


def deal_hand(shoe: Shoe) -> Hand:
    if shoe.needs_shuffle():
        shoe.shuffle()
    p = [shoe.draw()]
    b = [shoe.draw()]
    p.append(shoe.draw())
    b.append(shoe.draw())
    pt, bt = (p[0] + p[1]) % 10, (b[0] + b[1]) % 10

    if pt < 8 and bt < 8:                 # no natural: draw by the tableau
        player_third = None
        if pt <= 5:
            player_third = shoe.draw()
            p.append(player_third)
            pt = (pt + player_third) % 10
        if banker_draws(bt, player_third):
            card = shoe.draw()
            b.append(card)
            bt = (bt + card) % 10

    outcome = PLAYER if pt > bt else BANKER if bt > pt else TIE
    return Hand(outcome, pt, bt, tuple(p), tuple(b))
