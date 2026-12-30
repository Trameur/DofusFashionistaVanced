# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Under the sentence naming the items its total leaves out, the defensive panel folds what each gives on the turns that alone decide it."""
import re
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata import item_protections, turn_limits
from chardata.defense_turn import percent_of_level
from chardata.spells_view import _protections_by_turn
from chardata.tests_a_spells_page_without_its_defensive_turn_comes_first_and_the_panel_after import A_READER, _panel_of
from chardata.tests_the_defensive_panel_names_the_worn_items_whose_protection_it_leaves_out import (
    LEVEL_SHIELD, NOTE, RUN, STATE, TAKEN, WITH_A_FILE, _effect, _generator, _piece, _spell)
from chardata.tests_the_panel_names_the_worn_items_whose_effects_it_leaves_out import LANGUAGES, _text, _WithBuilds
from fashionistapulp.structure import get_structure

FOLD = re.compile(r'<details[^>]*best-defense-items[^>]*>(.*?)</details>', re.S)
HEAL = 'heal: #1{{~1~2 to }}#2% of max hp'
SUFFERED = 'heals #1{{~1~2 to }}#2% of damage suffered'


def _row(wording, low=0, high=0, lasts=1, trigger_lasts=0, hidden=False, **more):
    return dict(_effect(wording, low, high, **more), duration=lasts, effect_trigger_duration=trigger_lasts,
                flags=16 if hidden else 0)


def _read(*spells):
    generator = _generator()
    return generator.protection_turns({spell['ankama_id']: spell for spell in spells}, spells[0]['ankama_id'],
                                      generator.defense.kinds_by_wording('dofus3'))


def _amounts(*spells):
    return [(one['amount'], one['first'], one['last'], one.get('every')) for one in _read(*spells)[0]]


def _by_turn(pieces, level=200, stats=None, version='dofus3'):
    with override('en'):
        return _protections_by_turn(SimpleNamespace(item_list=pieces, sets=[]), level, stats or {}, version)


def _item_of(version, spell_id):
    return get_structure(version).passive_sources[spell_id].items[0]


class TheTurnsAreReadFromTheRowsTests(SimpleTestCase):

    def test_a_row_lands_after_its_delay_and_for_its_duration(self):
        self.assertEqual([(550, 1, 1, None), (200, 3, 4, None)], _amounts(_spell(1, [
            _row(LEVEL_SHIELD, 550), _row(LEVEL_SHIELD, 200, delay=2, lasts=2)])))

    def test_a_row_at_the_start_of_each_turn_runs_once_more_than_it_lasts(self):
        self.assertEqual([(100, 1, 5, None)], _amounts(_spell(1, [_row(RUN, 1, 2, triggers='TB', trigger_lasts=4)],
                                                              [_row(LEVEL_SHIELD, 100)])))

    def test_what_a_hit_starts_is_told_only_when_it_answers_the_hit_itself(self):
        self.assertEqual([(20, 1, 1, None)], _amounts(_spell(1, [_row(TAKEN, 20, triggers='D|PD', trigger_lasts=1)])))
        self.assertEqual(([], True), _read(_spell(1, [_row(LEVEL_SHIELD, 100, triggers='D', trigger_lasts=1)])))

    def test_a_heal_that_the_attacker_sends_back_keeps_the_turn_of_the_hit(self):
        self.assertEqual([(60, 1, 1, None), (30, 2, 2, None)], _amounts(
            _spell(1, [_row(RUN, 2, 1, triggers='D', trigger_lasts=1),
                       _row(RUN, 2, 2, triggers='D', trigger_lasts=1, delay=1)]),
            _spell(2, [_row(RUN, 2, 3, mask='A,O')], [_row(RUN, 2, 4, mask='A,O')],
                   [_row(SUFFERED, 60)], [_row(SUFFERED, 30)])))

    def test_a_spell_that_runs_itself_again_comes_back_every_so_many_turns(self):
        self.assertEqual([(10, 3, 3, 3)], _amounts(_spell(1, [_row(RUN, 1, 2, delay=2)], [
            _row(HEAL, 10, lasts=0), _row(RUN, 1, 2, delay=3)])))

    def test_a_row_only_the_tooltip_shows_is_not_read(self):
        self.assertEqual(([], False), _read(_spell(1, [_row(LEVEL_SHIELD, 100, hidden=True)])))

    def test_what_the_fight_decides_has_no_turn(self):
        for more in ({'triggers': 'TE'}, {'triggers': 'TB', 'trigger_lasts': 63}, {'mask': 'C,*E1672'},
                     {'mask': 'a'}, {'lasts': -1}):
            with self.subTest(more=more):
                self.assertEqual(([], True), _read(_spell(1, [_row(STATE), _row(LEVEL_SHIELD, 100, **more)])))


class TheFilesAgreeWithTheTextOfTheItemsTests(SimpleTestCase):

    def test_each_amount_is_written_in_the_text_of_an_item_that_gives_it(self):
        for version in WITH_A_FILE:
            structure = get_structure(version)
            read = item_protections.protection_turns(version)
            self.assertGreater(len(read), 5)
            for spell_id, amounts in read.items():
                texts = ' '.join(' '.join(structure.get_item_by_id(item_id).localized_extras.get('en') or ())
                                 for item_id in structure.passive_sources[spell_id].items)
                for one in amounts:
                    shown = 100 - one['amount'] if one['kind'] == 'received_multiplier' else one['amount']
                    with self.subTest(version=version, spell=spell_id, amount=one):
                        self.assertRegex(texts, r'\b%d\b' % shown)

    def test_each_protecting_spell_has_amounts_by_turn_or_waits_on_the_fight(self):
        for version in WITH_A_FILE:
            with self.subTest(version=version):
                self.assertEqual(set(item_protections.protecting_spells(version)),
                                 set(item_protections.protection_turns(version))
                                 | item_protections.decided_by_the_fight(version))


class TheAmountsAreThoseOfTheBuildTests(SimpleTestCase):

    def _spell_giving(self, kind, version='dofus3'):
        return next(spell_id for spell_id, amounts in item_protections.protection_turns(version).items()
                    if amounts[0]['kind'] == kind and 'every' not in amounts[0])

    def test_a_shield_follows_the_level(self):
        for version in WITH_A_FILE:
            spell_id = self._spell_giving('shield_percent_level', version)
            first = item_protections.protection_turns(version)[spell_id][0]
            for level in (50, 200):
                with self.subTest(version=version, level=level):
                    points = percent_of_level(level, first['amount'], version)
                    self.assertIn(': {:,} shield points'.format(points), _by_turn(
                        [_piece(_item_of(version, spell_id))], level, version=version)['worn'][0]['lines'][0])

    def test_a_heal_of_max_hp_follows_the_hp(self):
        spell_id = next(spell_id for spell_id, amounts in item_protections.protection_turns('dofus3').items()
                        if amounts[0]['kind'] == 'heal_percent_max_hp')
        first = item_protections.protection_turns('dofus3')[spell_id][0]
        lines = _by_turn([_piece(_item_of('dofus3', spell_id))], stats={'hp': 3000})['worn'][0]['lines']
        self.assertEqual(['Every %d turns from turn %d: %d HP restored' % (
            first['every'], first['first'], 30 * first['amount'])], lines)

    def test_less_damage_taken_and_a_lost_resistance_carry_their_sign(self):
        for kind, label in (('received_multiplier', r'^Turn 1: -\d+% damage taken$'),
                            ('resist_percent_lost', r'^Turn 1: -\d+% resistance$')):
            with self.subTest(kind=kind):
                self.assertRegex(_by_turn([_piece(_item_of('dofus3', self._spell_giving(kind)))])['worn'][0]['lines'][0],
                                 label)

    def test_every_kind_a_file_holds_has_its_words(self):
        for version in WITH_A_FILE:
            for spell_id, amounts in item_protections.protection_turns(version).items():
                with self.subTest(version=version, spell=spell_id):
                    worn = _by_turn([_piece(_item_of(version, spell_id))], stats={'hp': 3000}, version=version)['worn']
                    self.assertEqual(len(amounts), len(worn[0]['lines']))

    def test_an_item_the_fight_decides_is_named_apart_and_alone_opens_nothing(self):
        waits = next(iter(item_protections.decided_by_the_fight('dofus3')
                          - set(item_protections.protection_turns('dofus3'))))
        pieces = [_piece(_item_of('dofus3', waits), 'Waits')]
        self.assertIsNone(_by_turn(pieces))
        shield = _item_of('dofus3', self._spell_giving('shield_percent_level'))
        found = _by_turn(pieces + [_piece(shield, 'Shield')])
        self.assertEqual((['Shield'], 'Waits'), ([one['name'] for one in found['worn']], found['by_fight']))


class ThePanelFoldsThemTests(_WithBuilds):

    def setUp(self):
        super().setUp()
        for name in ('best_turn', 'fights'):
            caches[name].clear()
            self.addCleanup(caches[name].clear)
        self.client.defaults['HTTP_USER_AGENT'] = A_READER

    def _build_with_amounts(self):
        structure = get_structure('dofus3')
        for spell_id in item_protections.protection_turns('dofus3'):
            item_id = structure.passive_sources[spell_id].items[0]
            char = self._build([self._name(item_id)])
            if item_id in self._worn_ids(char):
                return char, item_id
        self.fail('no build wears an item with amounts')

    def test_the_amounts_are_folded_under_the_sentence_in_five_languages(self):
        char, item_id = self._build_with_amounts()
        lines = set()
        for language in LANGUAGES:
            with self.subTest(language=language):
                panel = _panel_of(self._page('/spells/%d/' % char.id, language))
                opening = re.search(r'<details[^>]*best-defense-items[^>]*>', panel).group(0)
                self.assertNotRegex(opening, r'\sopen\b')
                fold = FOLD.search(panel).group(1)
                self.assertEqual(1, len(NOTE.findall(panel)))
                self.assertRegex(fold, r'(?s)^\s*<summary>\s*<span[^>]*best-defense-item-effects-note')
                self.assertIn(self._name(item_id, language), _text(fold.split('</summary>')[1]))
                lines.add(_text(re.search(r'<dd>(.*?)(?=<d[dt]>|</d)', fold, re.S).group(1)))
        self.assertEqual(len(LANGUAGES), len(lines))

    def test_the_panel_that_waits_for_its_turn_has_the_same_fold(self):
        char, _item_id = self._build_with_amounts()
        with mock.patch.object(turn_limits, 'PAGE_CPU_SECONDS', 0):
            panel = _panel_of(self._page('/spells/%d/' % char.id))
        self.assertIn('is-waiting', panel)
        answer = self.client.get('/best_defense/%d/' % char.id).json()['html']
        self.assertEqual(*(_text(FOLD.search(markup).group(1)) for markup in (panel, answer)))

    def test_a_build_wearing_none_has_no_fold(self):
        self.assertNotIn('best-defense-items', _panel_of(self._page('/spells/%d/' % self._ordinary_build().id)))
