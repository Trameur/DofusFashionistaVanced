# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The defensive panel names the worn items and sets whose own spell protects their wearer, as the client's rows say, since its total leaves them out."""
import json
import os
import re
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import gettext, override

from chardata import item_protections, turn_limits
from chardata.tests_a_defensive_turn_counts_only_what_lands_on_the_caster import SHIELD, _entry
from chardata.tests_a_spells_page_without_its_defensive_turn_comes_first_and_the_panel_after import A_READER, _panel_of
from chardata.tests_the_defensive_panel_shows_the_turn_the_search_finds import _panel, _Solution
from chardata.tests_the_compare_page_shows_what_the_target_deals_to_each_set import every_turn
from chardata.tests_the_panel_names_the_worn_items_whose_effects_it_leaves_out import (LANGUAGES, SENTENCE, _expected,
                                                                                       _text, _WithBuilds)
from fashionistapulp.game_versions import version_keys
from fashionistapulp.structure import get_structure

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WITH_A_FILE = ('dofus3', 'beta')
NOTE = re.compile(r'<span[^>]*best-defense-item-effects-note[^>]*>(.*?)</span>', re.S)
AS_SHIELD = re.compile(r'\bbearer gains [^.]*\bof their level as shield', re.I)
STATE, RUN = '#3 state', '#1'
LEVEL_SHIELD = '#1{{~1~2 to }}#2% of level to shield'
TAKEN = 'x#1% damage sustained'
RESIST = '#1{{~1~2 to }}#2% resistance'


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('store_item_protections')


def _effect(wording, low=0, high=0, mask='C', triggers='I', effect_id=1, category=0, delay=0):
    return {'effect_id': effect_id, 'target_mask': mask, 'triggers': triggers, 'delay': delay,
            'dice': {'min': low, 'max': high},
            'effect_metadata': {'category': category, 'description': {'en': wording}}}


def _spell(number, *grades):
    return {'ankama_id': number, 'levels': [{'grade': place + 1, 'effects': list(effects)}
                                            for place, effects in enumerate(grades)]}


def _kinds(*spells):
    """The kinds of protection the first of these spells gives."""
    generator = _generator()
    by_id = {spell['ankama_id']: spell for spell in spells}
    first = spells[0]['ankama_id']
    return generator.protections(by_id, [first], generator.defense.kinds_by_wording('dofus3')).get(first, [])


def _sources(version):
    return [source for spell_id, source in get_structure(version).passive_sources.items()
            if spell_id in item_protections.protecting_spells(version)]


def _piece(item_id, name='Piece', added=True):
    return SimpleNamespace(id=item_id, name=name, localized_name=name, item_added=added)


def _worn(pieces=(), sets=(), version='dofus3'):
    return item_protections.worn_protections(SimpleNamespace(item_list=list(pieces), sets=[
        SimpleNamespace(id=set_id, name=name, localized_name=name, number_of_items=count)
        for set_id, name, count in sets]), version)


class ARowProtectsWhoWearsTheItemTests(SimpleTestCase):

    def test_a_shield_on_the_wearer_is_one_whatever_starts_it_and_however_late(self):
        for more in ({}, {'triggers': 'TB'}, {'triggers': 'D'}, {'delay': 2}, {'mask': 'a'}, {'mask': 'C,*E1672'}):
            with self.subTest(more=more):
                self.assertEqual(['shield_percent_level'], _kinds(_spell(1, [_effect(LEVEL_SHIELD, 100, **more)])))

    def test_a_shield_or_a_resistance_that_skips_the_wearer_is_none(self):
        for mask in ('g', 'j,P', 'h,m,d', 'A'):
            with self.subTest(mask=mask):
                self.assertEqual([], _kinds(_spell(1, [_effect(LEVEL_SHIELD, 100, mask=mask),
                                                       _effect(RESIST, 5, mask=mask)])))

    def test_damage_taken_protects_only_under_a_hundred_percent(self):
        self.assertEqual(['received_multiplier'], _kinds(_spell(1, [_effect(TAKEN, 90)])))
        self.assertEqual([], _kinds(_spell(1, [_effect(TAKEN, 110)])))

    def test_a_resistance_taken_from_the_wearer_is_none(self):
        self.assertEqual([], _kinds(_spell(1, [_effect('-' + RESIST.replace('#2', '-#2'), 10)])))

    def test_what_a_steal_takes_goes_to_the_wearer(self):
        self.assertEqual(['steal'], _kinds(_spell(1, [_effect('#1{{~1~2 to }}#2 Fire steal', 10, mask='A',
                                                              category=2)])))

    def test_the_grade_and_the_spell_a_row_runs_are_read_and_no_other_grade(self):
        shield = _effect(LEVEL_SHIELD, 100)
        ran = [_effect(RUN, 2, 3, mask='A')]
        self.assertEqual(['shield_percent_level'], _kinds(_spell(1, ran), _spell(2, [], [], [shield])))
        self.assertEqual([], _kinds(_spell(1, ran), _spell(2, [], [shield], [])))
        self.assertEqual([], _kinds(_spell(1, [_effect(STATE)], [shield])))

    def test_two_spells_that_run_each_other_end(self):
        self.assertEqual([], _kinds(_spell(1, [_effect(RUN, 2, 1)]), _spell(2, [_effect(RUN, 1, 1)])))

    def test_a_defence_worded_anew_stops_the_import(self):
        with self.assertRaises(SystemExit):
            _kinds(_spell(1, [_effect('#1 shield of a new sort', 10)]))

    def test_a_spell_the_file_lacks_stops_the_import(self):
        generator = _generator()
        with self.assertRaises(SystemExit):
            generator.protections({}, [1], generator.defense.kinds_by_wording('dofus3'))


class TheFilesAreThoseOfTheServedVersionsTests(SimpleTestCase):

    def test_each_file_was_read_from_the_version_the_site_serves(self):
        for version in WITH_A_FILE:
            with self.subTest(version=version), open(os.path.join(
                    item_protections._DIRECTORY, '%s.json' % version), encoding='utf-8') as handle:
                stored = json.load(handle)
                self.assertEqual(version, stored['game_version'])
                self.assertEqual(_generator().defense._tag_of(version), stored['data_version'])

    def test_each_spell_of_a_file_is_given_by_an_item_or_a_set(self):
        for version in WITH_A_FILE:
            with self.subTest(version=version):
                protecting = set(item_protections.protecting_spells(version))
                self.assertTrue(protecting)
                self.assertEqual(set(), protecting - set(get_structure(version).passive_sources))

    def test_each_item_whose_text_gives_its_bearer_a_shield_is_found(self):
        for version in WITH_A_FILE:
            structure = get_structure(version)
            found = 0
            for spell_id, source in structure.passive_sources.items():
                for item_id in source.items:
                    item = structure.get_item_by_id(item_id)
                    if AS_SHIELD.search(' '.join(item.localized_extras.get('en') or ())):
                        found += 1
                        with self.subTest(version=version, item=item.name):
                            self.assertIn(spell_id, item_protections.protecting_spells(version))
            self.assertGreater(found, 5)

    def test_the_versions_without_a_file_have_no_item_that_names_its_spell(self):
        for version in version_keys(include_experimental=True):
            if version not in WITH_A_FILE and version != 'wakfu':
                with self.subTest(version=version):
                    self.assertEqual({}, item_protections.protecting_spells(version))
                    self.assertEqual({}, get_structure(version).passive_sources)

    def test_the_update_of_each_version_rebuilds_its_file(self):
        for script, version in (('update_data.py', 'dofus3'), ('update_data_beta.py', 'beta')):
            with self.subTest(script=script), open(os.path.join(ROOT, script), encoding='utf-8') as handle:
                self.assertEqual([version], re.findall(
                    r'"itemscraper\.store_item_protections",\s*"--game-version", "(\w+)", "--tag", version',
                    handle.read()))


class TheWornItemsAndSetsAreFoundTests(SimpleTestCase):

    def test_the_protecting_items_worn_are_named_in_the_order_worn(self):
        for version in WITH_A_FILE:
            with self.subTest(version=version):
                first, second = [source.items[0] for source in _sources(version)[:2]]
                self.assertEqual(['Second', 'First'], _worn([_piece(second, 'Second'), _piece(first, 'First')],
                                                            version=version))

    def test_an_item_whose_spell_does_not_protect_or_that_is_not_worn_is_not_named(self):
        protecting = item_protections.protecting_spells('dofus3')
        other = next(source.items[0] for spell_id, source in get_structure('dofus3').passive_sources.items()
                     if spell_id not in protecting and source.items)
        self.assertEqual([], _worn([_piece(other), _piece(_sources('dofus3')[0].items[0], added=False)]))

    def test_a_set_is_named_from_the_pieces_that_give_the_spell(self):
        source = next(source for source in _sources('dofus3') if source.sets)
        set_id, fewest = source.sets[0]
        self.assertEqual([], _worn(sets=[(set_id, 'Set', fewest - 1)]))
        for count in (fewest, fewest + 1):
            self.assertEqual(['Set'], _worn(sets=[(set_id, 'Set', count)]))

    def test_a_spell_an_item_and_a_set_both_give_names_the_item(self):
        source = next(source for source in _sources('dofus3') if source.sets and source.items)
        set_id, fewest = source.sets[0]
        self.assertEqual(['Piece'], _worn([_piece(source.items[0])], [(set_id, 'Set', fewest)]))

    def test_a_version_without_a_file_names_nothing(self):
        self.assertEqual([], _worn([_piece(_sources('dofus3')[0].items[0])], version='retro'))


class ThePanelSaysItTests(_WithBuilds):

    def setUp(self):
        super().setUp()
        for name in ('best_turn', 'fights'):
            caches[name].clear()
            self.addCleanup(caches[name].clear)
        self.client.defaults['HTTP_USER_AGENT'] = A_READER

    def _shielded_build(self):
        item_id = next(source.items[0] for source in _sources('dofus3') if source.sets)
        char = self._build([self._name(item_id)])
        self.assertIn(item_id, self._worn_ids(char), 'the import did not wear the Dofus')
        return char, item_id

    def test_the_five_languages_name_the_item_in_their_own_words(self):
        char, item_id = self._shielded_build()
        for language in LANGUAGES:
            with self.subTest(language=language):
                found = NOTE.search(_panel_of(self._page('/spells/%d/' % char.id, language)))
                self.assertIsNotNone(found)
                self.assertEqual(_expected([self._name(item_id, language)], language, SENTENCE),
                                 _text(found.group(1)))

    def test_the_panel_that_waits_for_its_turn_says_it_already(self):
        char, item_id = self._shielded_build()
        with mock.patch.object(turn_limits, 'PAGE_CPU_SECONDS', 0):
            panel = _panel_of(self._page('/spells/%d/' % char.id))
        self.assertIn('is-waiting', panel)
        answer = self.client.get('/best_defense/%d/' % char.id).json()['html']
        for markup in (panel, answer):
            self.assertEqual(_expected([self._name(item_id)], sentence=SENTENCE), _text(NOTE.search(markup).group(1)))

    def test_a_build_wearing_none_has_no_sentence(self):
        panel = _panel_of(self._page('/spells/%d/' % self._ordinary_build().id))
        self.assertNotIn('best-defense-item-effects-note', panel)

    def test_the_compare_page_names_the_items_of_every_set_before_and_after_its_turns(self):
        ids = [source.items[0] for source in _sources('dofus3') if source.items][:2]
        pair = '/'.join(str(self._build([self._name(item_id)]).id) for item_id in ids)
        for language in LANGUAGES:
            with self.subTest(language=language):
                caches['fights'].clear()
                expected = _expected([self._name(item_id, language) for item_id in ids], language, SENTENCE)
                page = self._page('/compare_sets/%s/' % pair, language)
                self.assertEqual(1, _text(page).count(expected))
                with mock.patch.dict(self.client.defaults, HTTP_X_PAGE_LANGUAGE=language):
                    answer = every_turn(self.client, '/compare_turns/%s/' % pair).json()
                self.assertEqual(1, (answer['best_note'] + ' ' + answer['note']).count(expected))

    def test_the_compare_page_of_sets_wearing_none_has_no_sentence(self):
        pair = '/'.join(str(self._ordinary_build().id) for _side in range(2))
        page = self.client.get('/compare_sets/%s/' % pair)
        self.assertIn('defensive turn', page.context['fight_note'])
        self.assertNotIn('Special effects of worn items', page.context['fight_note'])

    def test_the_item_adds_nothing_to_the_total(self):
        without, _turn = _panel([_entry(1, [SHIELD], per_turn=1)])
        self.assertEqual('', without['item_effects_note'])
        source = _sources('dofus3')[0]
        with mock.patch.object(_Solution, 'item_list', [_piece(source.items[0])], create=True), override('en'):
            worn, _turn = _panel([_entry(1, [SHIELD], per_turn=1)])
            self.assertEqual(gettext(SENTENCE) % {'items': 'Piece'}, worn['item_effects_note'])
        self.assertEqual(without['total'], worn['total'])
