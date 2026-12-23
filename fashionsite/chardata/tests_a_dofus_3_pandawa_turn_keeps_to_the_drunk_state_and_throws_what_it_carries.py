# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Dofus 3 Pandawa turn casts each spell Drunk or Sober as the game asks, lands the rows of that state and throws only what it carries."""
from django.test import SimpleTestCase

from chardata.spell_combo import ap_back_by_cast, best_turn, castable_spells, push_cells_by_cast, same_turn
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta')
SOBER, DRUNK = 0, 1
KARCHAM, CHAMRAK = 12787, 12810
FIERY_BREATH, SPIRIT_BOND, STAIN, FERMENTATION, PANDINIURAS = 12805, 12799, 12792, 12819, 12798
ASKS_DRUNK = {FIERY_BREATH, SPIRIT_BOND, STAIN, FERMENTATION, PANDINIURAS}
ASKS_SOBER = {KARCHAM, CHAMRAK, 12789, 12813}
MAKES_DRUNK = {12786, 12809, 12820, 12821, 14307}
MAKES_SOBER = {12803, 12817, 24038}
FLIPS = {12780, 12804}
THROWS = {12788, 12793, 12808, 12811, 12823}
STATS = {'str': 600, 'int': 500, 'cha': 800, 'agi': 700, 'pow': 100, 'dam': 40, 'hp': 4000}


def _castable_from(order, drunk, carrying):
    """Whether these spell ids can be cast in this order from this state."""
    for spell_id in order:
        if spell_id in ASKS_DRUNK and not drunk or spell_id in ASKS_SOBER and drunk:
            return False
        if spell_id in THROWS and not carrying or spell_id in (KARCHAM, CHAMRAK) and carrying:
            return False
        carrying = spell_id in (KARCHAM, CHAMRAK) or carrying and spell_id not in THROWS
        drunk = spell_id in MAKES_DRUNK or (not drunk if spell_id in FLIPS else drunk and spell_id not in MAKES_SOBER)
    return True


class _APandawaTests(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def _stats(self, version, **wanted):
        set_current_game_version(version)
        return {**{stat.key: 0 for stat in get_structure(version).get_stats_list()}, **(wanted or STATS)}

    def _landed(self, version, order, start=SOBER, **wanted):
        """[damage] of these casts in this order, None when one cannot be made."""
        turn = same_turn(self._stats(version, **wanted), castable_spells('Pandawa', 200, version, start=start), 40,
                         [(name, 0) for name in order], game_version=version)
        return turn and [damage for _name, damage in turn]


class TheBestTurnTests(_APandawaTests):

    def test_every_best_turn_can_be_cast_from_the_state_it_starts_in(self):
        for version in VERSIONS:
            for start in (SOBER, DRUNK):
                spells = castable_spells('Pandawa', 200, version, start=start)
                ids = {spell.name: spell.spell_id for spell in spells}
                for stat in ('str', 'int', 'cha', 'agi'):
                    for ap in (6, 8, 11):
                        stats = self._stats(version, pow=100, dam=40, hp=4000, **{stat: 800})
                        total, turn = best_turn(stats, spells, ap, game_version=version)
                        order = [name for name, _damage in turn]
                        with self.subTest(version=version, start=start, stat=stat, ap=ap, order=order):
                            self.assertTrue(order)
                            self.assertTrue(any(_castable_from([ids[name] for name in order], start == DRUNK, held)
                                                for held in (False, True)))
                            again = same_turn(stats, spells, ap, turn, game_version=version)
                            self.assertAlmostEqual(total, sum(damage for _name, damage in again))


class BlowOutGivesItsApBackToADrunkCasterTests(_APandawaTests):

    def _spells(self, version, start, *names):
        spells = castable_spells('Pandawa', 200, version, start=start)
        return [spell for spell in spells if not names or spell.name in names]

    def test_only_the_cast_that_leaves_drunk_gives_one_ap(self):
        for version in VERSIONS:
            for start, given in ((SOBER, [0, 1, 0]), (DRUNK, [1, 0, 1])):
                with self.subTest(version=version, start=start):
                    self.assertEqual(given, ap_back_by_cast(self._spells(version, start), [('Blow-Out', 0)] * 3))
            self.assertEqual([0, 0, 1], ap_back_by_cast(
                self._spells(version, SOBER), [('Debauchery', 0), ('Pandatak', 0), ('Blow-Out', 0)]))

    def test_five_ap_buy_the_sober_hand_from_drunk(self):
        for version in VERSIONS:
            for start, order in ((SOBER, ["Pandawa's Hand"]), (DRUNK, ['Blow-Out', "Pandawa's Hand"])):
                with self.subTest(version=version, start=start):
                    total, turn = best_turn(self._stats(version, hp=4000),
                                            self._spells(version, start, 'Blow-Out', "Pandawa's Hand"), 5,
                                            game_version=version)
                    self.assertEqual(order, [name for name, _damage in turn])
                    self.assertAlmostEqual(71.5, total)

    def test_the_best_turn_is_the_best_of_every_order_its_ap_pays(self):
        wanted = ('Blow-Out', "Pandawa's Hand", 'Nausea', 'Fiery Breath', 'Debauchery')
        for start in (SOBER, DRUNK):
            spells = {spell.name: spell for spell in self._spells('dofus3', start, *wanted)}
            stats = self._stats('dofus3')

            def orders(done, left):
                yield done
                for name, spell in spells.items():
                    cast = done + [name]
                    if spell.cost <= left and cast.count(name) <= (spell.limit or 1):
                        yield from orders(cast, left - spell.cost + ap_back_by_cast(
                            list(spells.values()), [(made, 0) for made in cast])[-1])

            for ap in (5, 7):
                turns = [self._landed('dofus3', order, start) for order in orders([], ap) if order]
                total, _turn = best_turn(stats, list(spells.values()), ap, game_version='dofus3')
                with self.subTest(start=start, ap=ap):
                    self.assertAlmostEqual(max(sum(turn) for turn in turns if turn), total)


class TheApACastGivesInAStateIsReadFromItsRowsTests(SimpleTestCase):

    def test_a_row_gives_its_ap_at_the_values_its_mask_names(self):
        from chardata.tests import itemscraper_module
        gauges = itemscraper_module('caster_gauges')

        def given(mask, effect_id=120):
            row = {'effect_id': effect_id, 'dice': {'min': 1, 'max': 0}, 'target_mask': mask, 'triggers': 'I'}
            return gauges._ap_given({'levels': [{'effects': [row]}]},
                                    [frozenset(), frozenset({498}), frozenset({3531})])
        self.assertEqual([[0, 1, 0]], given('C,E498'))
        self.assertEqual([[1, 0, 1]], given('C,e498'))
        self.assertEqual([[0, 0, 0]], given('A,E498'))
        self.assertEqual([[0, 0, 0]], given('C,E498', effect_id=101))

    def test_a_spell_whose_ap_the_gauge_tells_is_not_named_as_left_out(self):
        from chardata.tests import itemscraper_module
        leave_out = itemscraper_module('generate_damage_spells').leave_out_the_gauge_ap
        for left, listed in (([], [1]), ([2], [1, 2])):
            found = {'Pandawa': [{'spell_id': spell_id} for spell_id in listed], 'Xelor': [{'spell_id': 1}]}
            leave_out(found, {'Pandawa': {'gives_ap': {1: [[0, 1, 0]]}}, 'Sacrier': {}})
            with self.subTest(listed=listed):
                self.assertEqual(left, [entry['spell_id'] for entry in found.get('Pandawa', ())])
                self.assertEqual([{'spell_id': 1}], found['Xelor'])


class TheCastsTests(_APandawaTests):

    def test_a_spell_asking_for_drunk_waits_for_a_drink(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertIsNone(self._landed(version, ['Fiery Breath']))
                self.assertIsNotNone(self._landed(version, ['Fiery Breath'], DRUNK))
                self.assertIsNotNone(self._landed(version, ['Debauchery', 'Fiery Breath']))
                self.assertIsNone(self._landed(version, ['Debauchery', 'Hangover', 'Fiery Breath']))

    def test_a_second_throw_needs_a_pick_up_made_sober(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertIsNone(self._landed(version, ['Brandy', 'Waterfall']))
                self.assertIsNotNone(self._landed(version, ['Brandy', 'Karcham', 'Waterfall']))
                self.assertIsNone(self._landed(version, ['Brandy', 'Debauchery', 'Karcham', 'Waterfall']))
                self.assertIsNone(self._landed(version, ['Karcham', 'Karcham']))

    def test_hangover_stays_raised_the_turn_the_caster_stops_being_drunk(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                sober, = self._landed(version, ['Hangover'])
                drunk, = self._landed(version, ['Hangover'], DRUNK)
                self.assertGreater(drunk, sober)
                self.assertAlmostEqual(drunk, self._landed(version, ['Blow-Out', 'Hangover'], DRUNK)[-1])

    def test_pandawas_hand_lands_seventy_in_one_element_sober_and_seven_in_each_of_the_five_drunk(self):
        # 5% critical, at 100 and 10
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual([71.5], self._landed(version, ["Pandawa's Hand"], hp=4000))
                self.assertEqual([35.75], self._landed(version, ["Pandawa's Hand"], DRUNK, hp=4000))
                best, = self._landed(version, ["Pandawa's Hand"], cha=100)
                self.assertAlmostEqual(143, best)
                split, = self._landed(version, ["Pandawa's Hand"], DRUNK, cha=100)
                self.assertAlmostEqual(42.9, split)

    def test_melancholy_pushes_sober_alone_and_nausea_drunk_alone(self):
        for version in VERSIONS:
            spells = castable_spells('Pandawa', 200, version)
            for order, cells in ((['Melancholy', 'Nausea', 'Alcoholic Breath'], [1, 0, 2]),
                                 (['Debauchery', 'Melancholy', 'Nausea', 'Alcoholic Breath'], [0, 0, 1, 2])):
                with self.subTest(version=version, order=order):
                    self.assertEqual(cells, push_cells_by_cast(spells, [(name, 0) for name in order]))
