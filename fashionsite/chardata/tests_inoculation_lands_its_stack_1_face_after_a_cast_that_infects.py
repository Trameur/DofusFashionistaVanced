# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Inoculation lands its Stack 1 face, one Infected enemy, on a target an earlier cast of the turn infected or that starts the turn Infected."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_combo import (Castable, best_turn, castable_spells, counter_views_by_cast)
from chardata.spell_reference import (get_spell_reference, target_state_face,
                                      target_state_moves)
from chardata.spells_view import _cast_note
from chardata.tests import itemscraper_module
from fashionistapulp.structure import get_structure, set_current_game_version

INOCULATION, POISONED_WIND, HEMLOCK, CONTAGION = 13569, 13529, 13577, 13575
INFECTED = 263
DARK_RAY, TELEFRAG = 13253, 251
VERSIONS = ('dofus3', 'beta')


def _stats(version):
    stats = {stat.key: 0 for stat in get_structure(version).get_stats_list()}
    stats.update({'agi': 800, 'pow': 100, 'airdam': 40, 'ap': 12})
    return stats


def _sadida(version, *spell_ids):
    set_current_game_version(version)
    found = {spell.spell_id: spell for spell in castable_spells('Sadida', 200, version)}
    return [found[spell_id] for spell_id in spell_ids]


class InoculationOnAnInfectedTargetTests(SimpleTestCase):

    def test_only_inoculation_and_dark_ray_grow_on_a_target_state(self):
        for version in VERSIONS:
            grown = {(char_class, entry['id']): entry['damage_by_target_state']
                     for char_class, entries in get_spell_reference(version).items()
                     for entry in entries or [] if 'damage_by_target_state' in entry}
            self.assertEqual({('Sadida', INOCULATION): [{'state': INFECTED}] * 2,
                              ('Xelor', DARK_RAY): [{'state': TELEFRAG}] * 3}, grown, version)

    def test_the_sadida_casts_that_infect_are_read_from_the_game(self):
        for version in VERSIONS:
            infect = {entry['name']['en'] for entry in get_spell_reference(version)['Sadida']
                      if INFECTED in target_state_moves(version, entry['id'])[0]}
            self.assertEqual({'Bramble', 'Paralysing Sap', 'Voodoo Sacrifice', 'Poisoned Wind',
                              'Miasmas', 'Haunted Forest', 'Mandrake'}, infect, version)
            self.assertEqual((frozenset(), frozenset({INFECTED})),
                             target_state_moves(version, INOCULATION))

    def test_a_cast_that_only_refreshes_an_infection_does_not_infect(self):
        for spell_id in (HEMLOCK, CONTAGION):
            self.assertNotIn(INFECTED, target_state_moves('dofus3', spell_id)[0])
        store = itemscraper_module('store_spell_reference')
        refresh = {'effect_id': 950, 'value': 7, 'target_mask': 'a,A,E7'}
        self.assertEqual((set(), set(), set()),
                         store._target_state_moves([refresh], {7}, {}.get))
        consume = {'effect_id': 951, 'value': 7, 'target_mask': 'a,A,E7'}
        self.assertEqual((set(), {7}, set()),
                         store._target_state_moves([consume], {7}, {}.get))

    def test_the_store_reads_the_state_from_the_child_that_raises_the_spell(self):
        store = itemscraper_module('store_spell_reference')
        raise_it = {'effect_id': 293, 'dice': {'min': 5}, 'value': 5, 'target_mask': 'C'}
        children = {9: [{'grade': 2, 'effects': [raise_it]}]}
        levels = [{'effects': [{'effect_id': 1160, 'dice': {'min': 9, 'max': 2},
                                'target_mask': 'A,E7', 'triggers': 'I'}]}]
        listed = {5: 'pour chaque ennemi vert'}
        self.assertEqual([{'state': 7}], store._damage_by_target_state_per_rank(
            5, levels, children.get, 'Plus fort pour chaque ennemi vert.', listed))
        with self.assertRaises(ValueError):
            store._damage_by_target_state_per_rank(5, levels, children.get, 'Autre texte.',
                                                   listed)
        with self.assertRaises(ValueError):
            store._damage_by_target_state_per_rank(6, levels, children.get,
                                                   'pour chaque ennemi vert', {6: 'vert'})
        self.assertIsNone(store._damage_by_target_state_per_rank(5, levels, children.get))

    def test_the_infected_face_is_the_stack_1_rows(self):
        for version in VERSIONS:
            inoculation, = _sadida(version, INOCULATION)
            self.assertEqual(INFECTED, inoculation.face_target_state)
            self.assertEqual(INFECTED, target_state_face(version, INOCULATION))
            plain = Castable(inoculation.spell, 1, False, group='Stack 1')
            self.assertEqual([[(row.min_dam, row.max_dam) for row in face]
                              for face in plain.plain_alternatives],
                             [[(row.min_dam, row.max_dam) for row in face]
                              for face in inoculation.state_view.plain_alternatives])
            self.assertEqual([(44, 48)], [(row.min_dam, row.max_dam)
                                          for row in inoculation.state_view.hits])
            self.assertEqual([(39, 43)], [(row.min_dam, row.max_dam)
                                          for row in inoculation.hits])

    def test_inoculation_alone_reads_stack_0_unless_the_target_starts_infected(self):
        for version in VERSIONS:
            inoculation, = _sadida(version, INOCULATION)
            stats = _stats(version)
            bare = best_turn(stats, [inoculation], 5, game_version=version)[0]
            infected = best_turn(stats, [inoculation], 5, game_version=version,
                                 target_states={INFECTED})[0]
            self.assertGreater(bare, 0)
            self.assertGreater(infected, bare)

    def test_an_infecting_cast_before_inoculation_lands_its_stack_1(self):
        for version in VERSIONS:
            wind, inoculation = _sadida(version, POISONED_WIND, INOCULATION)
            stats = _stats(version)
            alone = best_turn(stats, [inoculation], 5, game_version=version)[0]
            infected = best_turn(stats, [inoculation], 5, game_version=version,
                                 target_states={INFECTED})[0]
            ap = wind.cost + inoculation.cost
            _total, order = best_turn(stats, [wind, inoculation], ap, game_version=version)
            self.assertEqual(['Poisoned Wind', 'Inoculation'], [name for name, _ in order])
            self.assertAlmostEqual(infected, order[1][1])
            self.assertNotAlmostEqual(alone, order[1][1])

    def test_the_panel_says_the_cast_was_counted_on_one_infected_enemy(self):
        wind, inoculation = _sadida('dofus3', POISONED_WIND, INOCULATION)
        order = [('Poisoned Wind', 1.0), ('Inoculation', 1.0)]
        notes = {}
        for language in ('en', 'fr'):
            with translation.override(language):
                cast, _at = counter_views_by_cast([wind, inoculation], order)[1]
                after = _cast_note(cast, 'Inoculation', {}, 1.0, 'dofus3')
                alone, _at = counter_views_by_cast([inoculation], order[1:])[0]
                notes[language] = (after, _cast_note(alone, 'Inoculation', {}, 1.0, 'dofus3'))
        self.assertEqual(('counted on Stack 1 - With Infected', 'counted on Stack 0'),
                         notes['en'])
        self.assertIn('Infect', notes['fr'][0])
        self.assertNotEqual(notes['en'][0], notes['fr'][0])

    def test_no_other_class_casts_a_spell_with_a_target_state_face(self):
        for version in VERSIONS:
            set_current_game_version(version)
            for char_class in get_spell_reference(version):
                if char_class == 'default':
                    continue
                faced = [spell.name for spell in castable_spells(char_class, 200, version)
                         if getattr(spell, 'face_target_state', None) is not None]
                expected = {'Sadida': ['Inoculation'], 'Xelor': ['Dark Ray']}.get(char_class, [])
                self.assertEqual(expected, faced, (version, char_class))
