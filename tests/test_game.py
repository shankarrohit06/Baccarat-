import random
from collections import Counter

from baccarat.game import BANKER, PLAYER, TIE, Shoe, banker_draws, deal_hand


def test_shoe_has_eight_full_decks():
    shoe = Shoe(8, random.Random(0), burn=False)
    counts = Counter(shoe.cards)
    assert len(shoe.cards) == 416
    assert counts[0] == 128                      # tens and faces
    assert all(counts[v] == 32 for v in range(1, 10))


def test_natural_stands():
    hand = deal_hand(Shoe.stacked([4, 3, 5, 3]))   # deal order P, B, P, B
    assert (hand.player_total, hand.banker_total, hand.outcome) == (9, 6, PLAYER)
    assert len(hand.player_cards) == len(hand.banker_cards) == 2


def test_player_draws_on_five_banker_stands_on_seven():
    hand = deal_hand(Shoe.stacked([2, 3, 3, 4, 9]))
    assert hand.player_cards == (2, 3, 9) and hand.banker_cards == (3, 4)
    assert (hand.player_total, hand.banker_total, hand.outcome) == (4, 7, BANKER)


def test_banker_three_stands_against_player_eight():
    hand = deal_hand(Shoe.stacked([1, 1, 1, 2, 8]))
    assert hand.banker_cards == (1, 2)
    assert (hand.player_total, hand.banker_total, hand.outcome) == (0, 3, BANKER)


def test_banker_six_draws_against_player_six():
    hand = deal_hand(Shoe.stacked([0, 3, 0, 3, 6, 1]))
    assert hand.banker_cards == (3, 3, 1)
    assert (hand.player_total, hand.banker_total, hand.outcome) == (6, 7, BANKER)


def test_banker_tableau():
    assert banker_draws(5, None) and not banker_draws(6, None)
    assert banker_draws(2, 8)
    assert banker_draws(3, 9) and not banker_draws(3, 8)
    assert banker_draws(4, 2) and banker_draws(4, 7) and not banker_draws(4, 1) and not banker_draws(4, 8)
    assert banker_draws(5, 4) and banker_draws(5, 7) and not banker_draws(5, 3)
    assert banker_draws(6, 6) and banker_draws(6, 7) and not banker_draws(6, 5)
    assert not banker_draws(7, 0)


def test_outcome_frequencies_match_real_baccarat():
    shoe = Shoe(8, random.Random(42))
    n = 300_000
    c = Counter(deal_hand(shoe).outcome for _ in range(n))
    # Known 8-deck probabilities: Banker 45.86%, Player 44.62%, Tie 9.52%.
    assert abs(100 * c[BANKER] / n - 45.86) < 0.4
    assert abs(100 * c[PLAYER] / n - 44.62) < 0.4
    assert abs(100 * c[TIE] / n - 9.52) < 0.3
