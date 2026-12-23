# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The weapon masteries of Retro and Touch are read from the game rows and raise the hit of a worn weapon of their type, in the turn and on the page."""
import json
import re
from types import SimpleNamespace
from unittest import mock

from django.core.cache import caches
from django.test import SimpleTestCase, TestCase

from chardata import spells_view
from chardata.models import Char
from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import buff_stat_of
from chardata.spell_reference import reference_by_spell_id
from chardata.tests import itemscraper_module
from fashionistapulp.dofus_constants import NEUTRAL, BaseDamage, calculate_damage
from fashionistapulp.modelresult import ModelResultItem
from fashionistapulp.structure import get_structure, set_current_game_version

RETRO, TOUCH = ('retro', 'retrobeta'), ('touch', 'touchbeta')
TYPES = {390: 'Staff', 391: 'Sword', 392: 'Bow', 393: 'Hammer', 394: 'Wand', 395: 'Dagger', 396: 'Shovel',
         397: 'Axe'}
WEAPON_SKILL, AXE_MASTERY = 4678, 397
STATS = dict.fromkeys(('int', 'cha', 'agi', 'pow', 'cridam', 'heals', 'final', 'negfinal', 'perspedam', 'perweadam',
                       'permedam', 'perrandam', 'powweap', 'neutdam', 'earthdam', 'firedam', 'waterdam', 'airdam',
                       'pshdam', 'ch'), 0)
STATS.update({'str': 800, 'dam': 30, 'hp': 3500, 'ap': 6})


def _masteries(version):
    return {spell.spell_id: spell for spell in get_damage_spells_for_version(version).get('default', [])
            if spell.weapon_boost}


def _worn(kind):
    """The game's highest weapon of this type that hits in neutral, or None."""
    structure = get_structure()
    found = []
    for item in structure.types[200]['Weapon']:
        weapon = structure.get_weapon_for_item(item)
        worn_type = weapon and structure.get_weapon_type_by_id(weapon.weapon_type)
        hits = weapon and (weapon.non_crit_hits or {}).get(NEUTRAL)
        if worn_type and worn_type.name == kind and hits and not item.removed and weapon.ap and not hits[0].heals:
            found.append((item.level, item.id, item))
    return ModelResultItem(max(found, key=lambda entry: entry[:2])[2])


class _TurnCase(SimpleTestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)

    def turn(self, version, kind, ticked=(), blows=1, more=0):
        """The turn of a level 200 character with no class spell, wearing a weapon of this type or none, on the AP of so many blows and more."""
        set_current_game_version(version)
        worn = [_worn(kind)] if kind else []
        solution = SimpleNamespace(get_stats_total=lambda: dict(STATS), items={'Weapon': worn}, item_list=[])
        ap = (worn[0].ap * blows if worn else 6) + more
        char = SimpleNamespace(char_class='nobody', level=200, game_version=version)
        with mock.patch('chardata.spell_combo.combat_ap', return_value=ap):
            return spells_view._best_combo(char, solution, version, buff_state=dict.fromkeys(ticked, 'n1'),
                                           note_without_buffs=False)


class TheGameRowsTests(SimpleTestCase):

    def test_the_eight_retro_masteries_carry_the_numbers_of_their_ranks(self):
        for version in RETRO:
            masteries = _masteries(version)
            self.assertEqual(TYPES, {spell_id: spell.weapon_boost['type'] for spell_id, spell in masteries.items()})
            for spell_id, spell in masteries.items():
                with self.subTest(version=version, spell=spell_id):
                    self.assertEqual([1, 1, 1, 1, 1, 100], spell.level_req)
                    self.assertEqual([4] * 6, spell.weapon_boost['turns'])
                    self.assertEqual({'ap': [6, 6, 5, 4, 3, 2], 'cooldown': [6] * 6, 'crit': [50] * 6}, spell.casting)
                    digest = spell.get_effects_digest()
                    self.assertEqual([10, 15, 20, 25, 30, 35], [rank[0].min_dam for rank in digest.non_crit_dams])
                    self.assertEqual([15, 20, 25, 30, 35, 40], [rank[0].min_dam for rank in digest.crit_dams])

    def test_the_touch_weapon_skill_carries_the_numbers_of_its_ranks(self):
        for version in TOUCH:
            with self.subTest(version=version):
                (spell,) = _masteries(version).values()
                self.assertEqual((WEAPON_SKILL, None, [3] * 6), (spell.spell_id, spell.weapon_boost['type'],
                                                                 spell.weapon_boost['turns']))
                self.assertEqual({'ap': [2] * 6, 'cooldown': [6, 6, 6, 6, 6, 5], 'crit': [5] * 6}, spell.casting)
                digest = spell.get_effects_digest()
                self.assertEqual([4, 5, 6, 7, 8, 10], [rank[0].min_dam for rank in digest.non_crit_dams])
                self.assertEqual([6, 7, 8, 9, 10, 12], [rank[0].min_dam for rank in digest.crit_dams])

    def test_the_retro_reader_takes_the_mastery_category_alone(self):
        reader = itemscraper_module('get_spells_retro')

        def spell(category, effect):
            row = [True, '', 0, 4, 0, 10, 6, effect]
            rank = [None] * 20 + [[row], [row]]
            return {'n': 'S', 'c': category, 'l1': rank}

        self.assertEqual([1], reader.weapon_mastery_ids(
            {'1': spell(4, 165), '2': spell(0, 165), '3': spell(4, 138)}))

    def test_the_touch_reader_takes_a_common_spell_that_does_nothing_else(self):
        reader = itemscraper_module('get_spells_touch')

        def tables(rows_by_id, kind=21):
            return ({str(i): {'id': i, 'typeId': kind, 'spellLevels': [i]} for i in rows_by_id},
                    {str(i): {'effects': rows, 'criticalEffect': []} for i, rows in rows_by_id.items()})

        boost = {'effectId': 2808, 'targetMask': 'C'}
        books = {1: [boost], 2: [boost, {'effectId': 97, 'targetMask': 'A'}],
                 3: [dict(boost, targetMask='a')], 4: []}
        self.assertEqual([1], reader.weapon_boost_ids(*tables(books)))
        self.assertEqual([], reader.weapon_boost_ids(*tables(books, kind=5)))


class TheFormulaTests(SimpleTestCase):

    def _hit(self, is_spell=False, heals=False, **boost):
        hit = BaseDamage(7, 13, 'neut', False, heals)
        dealt = calculate_damage([hit], dict(STATS, str=100, dam=5, **boost), False, is_spell)[0]
        return dealt.min_dam, dealt.max_dam

    def test_a_retro_mastery_raises_the_base_roll_rounded_down_and_no_flat_damage(self):
        self.assertEqual((19, 31), self._hit())
        self.assertEqual((23, 39), self._hit(basewea=35))

    def test_a_retro_mastery_raises_neither_a_spell_nor_a_heal(self):
        self.assertEqual(self._hit(is_spell=True), self._hit(is_spell=True, basewea=35))
        self.assertEqual(self._hit(heals=True), self._hit(heals=True, basewea=35))

    def test_each_row_raises_a_stat_only_a_weapon_reads(self):
        self.assertEqual(['basewea', 'perweadam', 'powweap', None], [
            buff_stat_of(BaseDamage(1, 1, token, False, False))
            for token in ('buff_base_weapon', 'buff_perweadam_weapon', 'buff_pow_weapon', 'buff_pow_glyph')])


class TheTurnTests(_TurnCase):

    def test_a_ticked_retro_mastery_raises_the_weapon_of_its_type_alone(self):
        for version in RETRO:
            names = {spell.weapon_boost['type']: spell.name for spell in _masteries(version).values()}
            for kind in ('Sword', 'Bow', 'Axe'):
                with self.subTest(version=version, kind=kind):
                    plain = self.turn(version, kind)['total']
                    self.assertGreater(self.turn(version, kind, [names[kind]])['total'], plain)
                    others = [name for other, name in names.items() if other != kind]
                    self.assertEqual(plain, self.turn(version, kind, others)['total'])

    def test_a_retro_weapon_no_mastery_names_is_raised_by_none(self):
        everything = [spell.name for spell in _masteries('retro').values()]
        self.assertEqual(self.turn('retro', 'Pickaxe')['total'],
                         self.turn('retro', 'Pickaxe', everything)['total'])

    def test_the_touch_weapon_skill_raises_any_weapon(self):
        for version in TOUCH:
            (skill,) = _masteries(version).values()
            for kind in ('Sword', 'Bow'):
                with self.subTest(version=version, kind=kind):
                    self.assertGreater(self.turn(version, kind, [skill.name])['total'],
                                       self.turn(version, kind)['total'])

    def test_no_mastery_is_cast_without_a_weapon(self):
        for version in ('retro', 'touch'):
            with self.subTest(version=version):
                self.assertIsNone(self.turn(version, None, [spell.name for spell in _masteries(version).values()]))

    def test_the_turn_casts_the_mastery_before_the_blows_it_raises(self):
        mastery = _masteries('retro')[AXE_MASTERY]
        cost = mastery.casting['ap'][-1]
        for more, casts in ((0, 0), (cost, 1)):
            with self.subTest(more=more):
                shown = [cast['ap'] for cast in self.turn('retro', 'Axe', blows=2, more=more)['casts']]
                self.assertEqual(2 + casts, len(shown))
                self.assertEqual([cost] * casts, shown[:casts])


class ThePageTests(TestCase):

    def _cards(self, version, item):
        """{spell id: idle} of the masteries on the page of a level 200 Iop wearing this item alone."""
        self.client.cookies.clear()
        self.client.post('/%s/import/text/' % version, {'text': item.name, 'confirm': '1', 'char_class': 'Iop',
                                                        'level': '200'})
        char = Char.objects.order_by('-id').first()
        self.assertEqual(version, char.game_version)
        body = self.client.get('/%s/spells/%d/' % (version, char.id)).content.decode('utf-8')
        digests = json.loads(re.search(r'var spellDigests = (\[.*?\]);\n', body, re.S).group(1))
        ids = {spell.name: spell_id for spell_id, spell in _masteries(version).items()}
        cards = [digest for digest in digests if digest.get('canonical') in ids]
        self.assertTrue(all(card['non_crit_dams'] and card['reference'] for card in cards))
        return {ids[card['canonical']]: bool(card.get('idle')) for card in cards}

    def _item(self, version, kind):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(version)
        if kind:
            return _worn(kind)
        return max((item for item in get_structure().types[200]['Hat'] if not item.removed),
                   key=lambda item: (item.level, item.id))

    def test_every_retro_mastery_is_shown_and_only_the_one_of_the_worn_weapon_can_be_ticked(self):
        for kind, worn in (('Axe', AXE_MASTERY), ('Pickaxe', None), (None, None)):
            with self.subTest(kind=kind):
                self.assertEqual({spell_id: spell_id != worn for spell_id in TYPES},
                                 self._cards('retro', self._item('retro', kind)))

    def test_the_touch_weapon_skill_can_be_ticked_with_any_weapon_and_not_without_one(self):
        for kind, idle in (('Bow', False), (None, True)):
            with self.subTest(kind=kind):
                self.assertEqual({WEAPON_SKILL: idle}, self._cards('touch', self._item('touch', kind)))


class TheReferenceTests(SimpleTestCase):

    def test_each_mastery_has_its_words_cost_and_duration(self):
        for version in RETRO + TOUCH:
            reference = reference_by_spell_id(version, 'default')
            masteries = _masteries(version)
            self.assertLessEqual(set(masteries), set(reference))
            for spell_id, spell in masteries.items():
                with self.subTest(version=version, spell=spell_id):
                    entry = reference[spell_id]
                    self.assertEqual(spell.weapon_boost['turns'], entry['duration'])
                    self.assertEqual(spell.casting['ap'], entry['ap'])
                    self.assertEqual(spell.level_req, entry['levels'])
                    for lang in ('en', 'fr', 'es', 'pt', 'de'):
                        self.assertTrue(entry['description'][lang] and entry['name'][lang])
