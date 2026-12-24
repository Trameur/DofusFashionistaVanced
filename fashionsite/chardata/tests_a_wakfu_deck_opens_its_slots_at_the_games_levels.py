from django.test import SimpleTestCase

from chardata import wakfu_deck
from fashionistapulp import wakfu_legality, wakfu_sublimations

IOP = 8


class AWakfuDeckOpensItsSlotsAtTheGamesLevelsTests(SimpleTestCase):
    def setUp(self):
        if not wakfu_deck.slot_levels()[0]:
            self.skipTest('no active slot levels; run generate_wakfu_special_items.py')

    def test_a_deck_has_twelve_active_and_six_passive_slots(self):
        actives, passives = wakfu_deck.slot_levels()
        self.assertEqual((12, 6), (len(actives), len(passives)))

    def test_a_slot_opens_at_its_level_and_not_one_level_before(self):
        for position, kind in enumerate(wakfu_deck.slot_levels()):
            for need in {one for one in kind if one > 1}:
                before, at = (wakfu_deck.slots_open(level)[position] for level in (need - 1, need))
                self.assertEqual(sum(1 for one in kind if one == need), at - before, need)

    def test_the_slots_open_at_some_levels(self):
        for level, slots in ((1, 6), (9, 6), (10, 7), (40, 10), (59, 10), (60, 11), (80, 12)):
            self.assertEqual(slots, wakfu_deck.slots_open(level)[0], level)

    def test_a_level_40_deck_refuses_an_eleventh_active_spell(self):
        unlocks = {ident: 1 for ident in range(1, 13)}
        full = wakfu_deck.Deck(tuple(range(1, 11)))
        self.assertEqual([], wakfu_deck.violations(full, IOP, 40, unlocks))
        broken = wakfu_deck.violations(
            wakfu_deck.Deck(tuple(range(1, 12))), IOP, 40, unlocks)
        self.assertEqual([wakfu_deck.ACTIVE_SLOTS], [rule for rule, _text in broken])

    def test_a_deck_refuses_an_unknown_a_locked_and_a_repeated_spell(self):
        broken = wakfu_deck.violations(wakfu_deck.Deck((1, 1, 2, 3)), IOP, 40, {1: 1, 2: 41})
        self.assertEqual({wakfu_deck.ACTIVE_TWICE, wakfu_deck.ACTIVE_LEVEL,
                          wakfu_deck.ACTIVE_UNKNOWN}, {rule for rule, _text in broken})

    def test_a_deck_refuses_the_passive_of_another_class(self):
        block = wakfu_sublimations.load()
        other = next(ident for ident, entry in sorted(block.PASSIVES.items())
                     if entry['breed'] not in (IOP, -2) and entry['unlock'] <= 40)
        broken = wakfu_deck.violations(wakfu_deck.Deck((), (other,)), IOP, 40, {})
        self.assertEqual([wakfu_legality.PASSIVE_CLASS], [rule for rule, _text in broken])

    def test_the_playable_part_keeps_the_first_spells_the_level_allows(self):
        unlocks = {ident: 1 for ident in range(1, 13)}
        unlocks[2] = 200
        deck = wakfu_deck.Deck(tuple(range(1, 13)))
        self.assertEqual((1, 3, 4, 5, 6, 7),
                         wakfu_deck.playable(deck, IOP, 1, unlocks).actives)
