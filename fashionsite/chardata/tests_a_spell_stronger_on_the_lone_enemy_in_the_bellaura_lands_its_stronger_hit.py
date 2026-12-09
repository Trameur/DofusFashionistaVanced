# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A spell whose card says it hits harder on the only enemy in the Bellaura lands that hit on the turn's one target."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from chardata.spell_reference import reference_by_spell_id, state_name
from chardata.spells_view import _cast_note, _localized_aggregate_label

VERSIONS = ('dofus3', 'beta')
TOP_LEVEL = 200
COUNTER = '99001'


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _counter_spell(start):
    return {'ankama_id': int(COUNTER), 'levels': [{'effects': [
        {'effect_id': _generator().COUNTER_INIT_EFFECT_ID, 'dice': {'min': start, 'max': 1},
         'target_mask': 'C'}]}]}


def _gates(*values):
    return [(COUNTER, '=', str(value)) for value in values]


def _card_entries():
    return sorted(_generator()._MODERN_COUNTER_FROM_THE_CARD.items())


def _spell(game_version, spell_id):
    return next(spell for spells in get_damage_spells_for_version(game_version).values()
                for spell in spells if spell.spell_id == spell_id)


def _group_rows(spell, label_head, level_index=0):
    """(min, max) of the rows of each group of the run the label heads."""
    digest = spell.get_effects_digest()
    rows = digest.non_crit_dams[level_index]
    aggregates = digest.aggregates
    start = next(index for index, (label, _indices) in enumerate(aggregates)
                 if label.startswith(label_head))
    run = [aggregates[start]]
    for label, indices in aggregates[start + 1:]:
        if label:
            break
        run.append((label, indices))
    return [(rows[index].min_dam, rows[index].max_dam)
            for _label, indices in run for index in indices]


class TheGeneratorReadsTheCounterAtTheCardsValueTests(SimpleTestCase):

    def test_without_a_card_value_the_start_value_group_comes_first(self):
        aggregates = [('', [0]), ('', [1])]
        labelled = _generator()._label_counter_groups(
            aggregates, _gates(0, 1), {int(COUNTER): _counter_spell(0)})
        self.assertEqual(['Counter %s=0' % COUNTER, 'Counter %s=1' % COUNTER],
                         [label for label, _indices in labelled])

    def test_the_card_value_puts_its_group_first(self):
        aggregates = [('', [0]), ('', [1])]
        labelled = _generator()._label_counter_groups(
            aggregates, _gates(0, 1), {int(COUNTER): _counter_spell(0)}, {COUNTER: 1})
        self.assertEqual([('Counter %s=1' % COUNTER, [1]), ('Counter %s=0' % COUNTER, [0])],
                         labelled)

    def test_a_card_that_lost_its_sentence_stops_the_generator(self):
        generator = _generator()
        for spell_id, (counter, value, quote) in _card_entries():
            gates = [(counter, '=', str(value))]
            with self.subTest(spell_id=spell_id):
                self.assertEqual({counter: value}, generator._counter_from_the_card(
                    {'ankama_id': spell_id, 'description_fr': quote.upper()}, gates))
                with self.assertRaises(SystemExit):
                    generator._counter_from_the_card(
                        {'ankama_id': spell_id, 'description_fr': 'autre chose'}, gates)

    def test_rows_without_the_gate_the_card_names_stop_the_generator(self):
        generator = _generator()
        for spell_id, (counter, value, quote) in _card_entries():
            with self.subTest(spell_id=spell_id):
                with self.assertRaises(SystemExit):
                    generator._counter_from_the_card(
                        {'ankama_id': spell_id, 'description_fr': quote},
                        [(counter, '=', str(value + 1))])


class TheShippedSpellLandsTheHitTheCardNamesTests(SimpleTestCase):

    def test_the_card_still_says_it_in_french(self):
        for game_version in VERSIONS:
            for spell_id, (_counter, _value, quote) in _card_entries():
                entry = reference_by_spell_id(game_version, 'Bellaphone').get(spell_id)
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertIsNotNone(entry)
                    self.assertIn(quote, entry['description']['fr'].lower())

    def test_the_counter_is_the_count_of_enemies_in_the_bellaura(self):
        for game_version in VERSIONS:
            for spell_id, (counter, _value, _quote) in _card_entries():
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertEqual('Enemies in the Bellaura',
                                     state_name(game_version, 'Ct' + counter, 'en'))
                    self.assertEqual('Ennemis dans la Bellaura',
                                     state_name(game_version, 'Ct' + counter, 'fr'))

    def test_the_turn_lands_the_rows_of_the_card_value_and_they_are_the_strongest(self):
        for game_version in VERSIONS:
            for spell_id, (counter, value, _quote) in _card_entries():
                spell = _spell(game_version, spell_id)
                head = 'Counter %s=%s' % (counter, value)
                held = _group_rows(spell, head)
                others = [label for label, _indices in spell.get_effects_digest().aggregates
                          if label.startswith('Counter %s' % counter) and not label.startswith(head)]
                castable = next(cast for cast in castable_spells('Bellaphone', TOP_LEVEL, game_version)
                                if cast.spell_id == spell_id)
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertTrue(others)
                    self.assertIn([(hit.min_dam, hit.max_dam) for hit in castable.hits],
                                  [[rows] for rows in held])
                    for other in others:
                        self.assertGreater(min(held), max(_group_rows(spell, other)))

    def test_the_panel_says_which_count_it_assumed(self):
        for game_version in VERSIONS:
            for spell_id, (counter, value, _quote) in _card_entries():
                castable = next(cast for cast in castable_spells('Bellaphone', TOP_LEVEL, game_version)
                                if cast.spell_id == spell_id)
                with self.subTest(game_version=game_version, spell_id=spell_id):
                    self.assertTrue(castable.scored_group.startswith(
                        'Counter %s=%s' % (counter, value)))
                    for language in ('en', 'fr'):
                        with translation.override(language):
                            note = _cast_note(castable, castable.name, {}, 100, game_version)
                            shown = _localized_aggregate_label(castable.scored_group, game_version)
                            self.assertIn(shown, note)
                            self.assertTrue(shown.startswith(
                                '%s = %s' % (state_name(game_version, 'Ct' + counter, language),
                                             value)))
