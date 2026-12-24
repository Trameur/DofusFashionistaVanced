# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An imported build is of the elements its points were spent in, else those its title names, else those its gear gives."""

import json
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import dofusbook_import, presets
from chardata.char_blobs import read_char_blob
from chardata.dofusbook_rune_fixtures import opener, slot_code
from chardata.models import Char
from chardata.smart_build import get_standard_weights, level_minimums
from chardata.text_build_import import read_items
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'dofus2', 'retro', 'touch')
ELEMENT_STATS = ('str', 'int', 'cha', 'agi', 'earthdam', 'firedam', 'waterdam', 'airdam', 'neutdam')
LINKS = {'dofus3': 'https://www.dofusbook.net/fr/stuff/123456-invented',
         'retro': 'https://retro.dofusbook.net/fr/stuff/123456-invented'}


def linked(name, pieces, spent):
    """An invented DofusBook answer read in place of the site's."""
    payload = {
        'stuff': {'name': name, 'character_level': 200, 'allowed_classes': [9], 'stuffCarac': spent,
                  'stuffItem': {slot_code('Hat'): 1, slot_code('Belt'): 2}},
        'items': [{'id': number, 'official': item.ankama_id, 'name': item.name}
                  for number, item in enumerate(pieces, 1)],
        'fmItems': {}, 'fmGlobal': {}}
    return mock.patch('chardata.text_build_view.read_build',
                      lambda url: dofusbook_import.read_build(url, opener=opener(payload)))


def strength_pieces(version):
    """A hat and a belt whose only element is Strength."""
    structure = get_structure(version)
    keys = {structure.stat_dict_key[key].id: key for key in ELEMENT_STATS if key in structure.stat_dict_key}
    pieces = []
    for type_name in ('Hat', 'Belt'):
        pieces.append(next(
            item for item in structure.types[200][type_name]
            if not item.removed and item.ankama_id and item.level <= 200 and not getattr(item, 'classes', ())
            and structure.items_dict_ankama.get(item.ankama_id) is item
            and dict(item.stats).get(structure.stat_dict_key['str'].id, 0) >= 10
            and {keys[stat] for stat, value in item.stats if value > 0 and stat in keys} == {'str'}))
    return structure, pieces


class _ImportMixin(object):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.addCleanup(cache.clear)
        cache.clear()
        self.client.force_login(User.objects.create_user('import-type', 'import-type@test.local', 'pw-import-type-9'))

    def bring_in(self, version, text, char_class='Cra', level='200'):
        set_current_game_version(version)
        before = Char.objects.count()
        path = '/import/text/' if version == 'dofus3' else '/%s/import/text/' % version
        response = self.client.post(path, {
            'text': text, 'confirm': '1', 'char_class': char_class, 'level': level},
            HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(302, response.status_code)
        self.assertEqual(before + 1, Char.objects.count())
        return Char.objects.order_by('-id').first()

    def elements(self, char):
        return read_char_blob(char.aspects, set(), 'aspects', char)

    def pasted(self, version, title='', points='', **kwargs):
        structure, pieces = strength_pieces(version)
        names = [structure.get_item_name_in_language(item, 'en') for item in pieces]
        return self.bring_in(version, '\n'.join([title] + names + [points]), **kwargs)


class ThePointsSayTheTypeTests(_ImportMixin, TestCase):

    def test_chance_points_win_over_strength_gear_and_an_earth_title(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.pasted(version, 'Cra earth 200', 'Stat points: Vitality 2, Chance 281')
                self.assertEqual({'cha'}, self.elements(char))

    def test_a_second_element_counts_from_half_of_the_main_one(self):
        for spent, expected in (('Chance 300, Agility 150', {'cha', 'agi'}),
                                ('Chance 300, Agility 149', {'cha'}),
                                ('Chance 300, Agility 200, Strength 180', {'cha', 'agi'})):
            with self.subTest(spent=spent):
                self.assertEqual(expected, self.elements(self.pasted('dofus3', points='Stat points: ' + spent)))

    def test_the_weights_and_minimums_are_those_of_that_type(self):
        char = self.pasted('dofus3', points='Stat points: Chance 281')
        self.assertEqual(get_standard_weights(char), read_char_blob(char.stats_weight, {}, 'stats_weight', char))
        self.assertEqual(level_minimums(char, {'cha'}),
                         read_char_blob(char.minimum_stats, {}, 'minimum_stats', char))

    def test_a_site_link_and_a_sent_build_follow_their_points(self):
        for version, link in LINKS.items():
            _structure, pieces = strength_pieces(version)
            spent = {'base_ch': 300, 'base_vi': 100}
            with self.subTest(version=version), linked('Cra earth', pieces, spent):
                self.assertEqual({'cha'}, self.elements(self.bring_in(version, link)))
            sent = {'format': 'fashionista-build', 'version': 1, 'game': version, 'class': 'cra',
                    'level': 200, 'characteristics': {'intelligence': 300},
                    'items': [item.ankama_id for item in pieces]}
            with self.subTest(version=version, sent=True):
                self.assertEqual({'int'}, self.elements(self.bring_in(version, json.dumps(sent))))


class TheTitleSaysItWithoutPointsTests(_ImportMixin, TestCase):

    def test_a_title_wins_over_the_gear(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual({'int'}, self.elements(self.pasted(version, 'Cra feu 200')))

    def test_vitality_and_wisdom_alone_leave_the_title(self):
        char = self.pasted('dofus3', 'Cra feu 200', 'Stat points: Vitality 900, Wisdom 30')
        self.assertEqual({'int'}, self.elements(char))

    def test_the_name_of_a_linked_build_is_a_title(self):
        _structure, pieces = strength_pieces('dofus3')
        for name, expected in (('Cra eau', {'cha'}), ('Air/Eau', {'agi', 'cha'}), ('Kikoo', {'str'})):
            with self.subTest(name=name), linked(name, pieces, {}):
                self.assertEqual(expected, self.elements(self.bring_in('dofus3', LINKS['dofus3'])))


class TheGearSaysItOtherwiseTests(_ImportMixin, TestCase):

    def test_neither_points_nor_title(self):
        for version in VERSIONS:
            for title, points in (('', ''), ('Cra 200', 'Stat points: Vitality 900')):
                with self.subTest(version=version, title=title):
                    self.assertEqual({'str'}, self.elements(self.pasted(version, title, points)))


class TheElementsATitleNamesTests(SimpleTestCase):

    def test_in_five_languages_alone_or_together(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        for title, expected in (
                ('Water Bellaphone, level 110, Optimised', {'cha'}), ('Pandawa Feu', {'int'}),
                ('Yopuka tierra nvl 200', {'str'}), ('Sacr\u00f3grito \u00e1gua nv 90', {'cha'}),
                ('Halsabschneider Luft Stufe 60', {'agi'}), ('Iop force 199', {'str'}),
                ('Ouginak terre/feu', {'str', 'int'}), ('Cra terre feu eau', {'str', 'int', 'cha'}),
                ('Cra terre feu eau air', {'str', 'int', 'cha', 'agi', 'omni'}),
                ('Un - Cra niv. 200 - Dofus 3', set()), ('Eau - Cra niv. 200 - Dofus 3', {'cha'}),
                ('Cra feu\nUn - Cra niv. 200 - Dofus 3', {'int'}),
                ('Iop feu\nUn - Cra niv. 200 - Dofus 3', set()), ('Cra pvp 200', set())):
            with self.subTest(title=title):
                self.assertEqual(expected, read_items(title + '\nGelano', 'dofus3', 'en')['elements'])


class TheThresholdIsTheOneOfTheGearTests(SimpleTestCase):

    def test_strong_elements(self):
        for points, expected in (({}, set()), ({'str': 0, 'int': 0}, set()),
                                 ({'str': 100, 'int': 50}, {'str', 'int'}), ({'str': 100, 'int': 49}, {'str'}),
                                 (dict.fromkeys(presets.ELEMENT_DAMAGE, 100), {'str', 'int', 'cha', 'agi', 'omni'})):
            with self.subTest(points=points):
                self.assertEqual(expected, presets.strong_elements(points))
