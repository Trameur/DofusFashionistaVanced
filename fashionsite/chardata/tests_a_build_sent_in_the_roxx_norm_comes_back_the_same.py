# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build exported to DofusBook in the RoxxSolver norm and pasted back comes back with the same items, characteristics, scrolls, forgemagie, exos, class, sex, level and name."""

import pickle
import urllib.parse

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import dofusbook_export, dofusbook_import, roxx_norm
from chardata.char_blobs import read_char_blob
from chardata.dofusbook_rune_fixtures import (RESISTANCE_KEY, draconize, piece, stand_in_runes,
                                              worn_by)
from chardata.lock_forbid import get_stat_overrides, set_stat_overrides
from chardata.models import Char, CharBaseStats
from chardata.options import get_options
from chardata.tests_a_dofusbook_export_carries_the_transcendence_totals import (
    rune_for, stand_in_transcendences, transcend)
from chardata.tests_an_exported_build_comes_back_the_same import _per_slot
from fashionistapulp import weapon_forge
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version

BROWSER = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
           '(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36')

DOFUS3_GEAR = [8098, 18670, 14063, 14080, 14077, 14089, 14081, 958, 14078, 12541,
               21451, 21452, 21453, 21995, 21996, 21997]
TOUCH_GEAR = [8098, 14063, 958, 6980]

# (base points, scroll) per characteristic
CHARACTERISTICS = {'Vitality': (250, 100), 'Wisdom': (100, 100), 'Strength': (250, 100),
                   'Intelligence': (0, 0), 'Chance': (21, 0), 'Agility': (0, 100)}


def _prefix(version):
    return '' if version == 'dofus3' else '/' + version


def _worn(char):
    minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
    return sorted(item_id for item_id in minimal.item_per_slot.values() if item_id)


def _base_stats(char):
    return {row.stat: (row.total_value, row.scrolled_value)
            for row in CharBaseStats.objects.filter(char=char)
            if row.total_value or row.scrolled_value}


def _ranged_line(item):
    """(stat id, a value inside its range below the top) of the item's first positive ranged line."""
    for stat_id, (low, high) in sorted(item.stat_ranges.items()):
        if 0 < low < high:
            return stat_id, low
    raise AssertionError('the piece has no ranged line')


class _NormRoundTrip(TestCase):

    version = 'dofus3'

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('norm-trip', 'norm@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.structure = get_structure(self.version)

    def make(self, ankama_ids, char_class, options, gender=1, name='Terre Iop'):
        set_current_game_version(self.version)
        items = [self.structure.get_item_by_ankama_id(ankama) for ankama in ankama_ids]
        model_input = {'char_class': char_class, 'char_level': 200, 'origin': 'generated',
                       'options': options,
                       'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES},
                       'locked_equips': {}}
        char = Char.objects.create(
            name=name, char_name='', char_class=char_class, char_build='', level=200,
            minimum_stats=b'', minimum_crits=b'', stats_weight=pickle.dumps({}),
            options=pickle.dumps(options), inclusions=b'', exclusions=b'', owner=self.owner,
            link_shared=True, game_version=self.version, gender=gender,
            minimal_solution=pickle.dumps(ModelResultMinimal(
                _per_slot(self.structure, items), model_input, {})))
        for stat, (points, scroll) in CHARACTERISTICS.items():
            CharBaseStats.objects.create(char=char, stat=stat, total_value=points + scroll,
                                         scrolled_value=scroll)
        set_current_game_version('dofus3')
        return char, items

    def export(self, char):
        page = self.client.get('%s/export/dofusbook/%d/' % (_prefix(char.game_version), char.id),
                               HTTP_ACCEPT_LANGUAGE='en', HTTP_USER_AGENT=BROWSER)
        self.assertEqual(200, page.status_code)
        self.assertNotIn('error', page.context)
        return page

    def token_of(self, page):
        query = urllib.parse.urlsplit(page.context['link']).query
        return urllib.parse.parse_qs(query)['stuff'][0]

    def paste(self, link, version=None):
        version = version or self.version
        done = self.client.post('%s/import/text/' % _prefix(version),
                                {'text': link, 'confirm': '1'}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, done.status_code, getattr(done, 'context', None) and
                         done.context.get('error'))
        return Char.objects.order_by('-id').first()

    def assert_same(self, original, copy):
        self.assertEqual(_worn(original), _worn(copy))
        self.assertEqual(_base_stats(original), _base_stats(copy))
        for field in ('char_class', 'level', 'gender', 'name', 'game_version'):
            with self.subTest(field=field):
                self.assertEqual(getattr(original, field), getattr(copy, field))


class ADofus3BuildComesBackTheSameTests(_NormRoundTrip):

    def setUp(self):
        super().setUp()
        self.weapon = next(
            item for item in sorted(self.structure.types[200]['Weapon'], key=lambda one: one.id)
            if item.ankama_id and not item.removed and not getattr(item, 'classes', ())
            and getattr(self.structure.get_weapon_for_item(item), 'convertible', {}).get('damage')
            and not any(getattr(self.structure.get_weapon_for_item(item), 'convertible', {}).get(k)
                        for k in ('steal', 'heal')))
        gear = [self.weapon.ankama_id] + DOFUS3_GEAR[1:]
        self.char, items = self.make(gear, 'Iop', {'ap_exo': False, 'mp_exo': True,
                                                   'range_exo': False})
        self.hat = next(item for item in items if item.ankama_id == 14063)
        self.line, self.low = _ranged_line(self.hat)
        self.range = self.structure.get_stat_by_key('range').id
        set_stat_overrides(self.char, {self.hat.id: {self.line: self.low, self.range: 1}})
        self.char.weapon_forge = weapon_forge.write_choice({'damage': ('fire', 'strong')})
        self.char.save()

    def test_the_link_opens_their_roxx_solver_page_in_the_readers_language(self):
        link = self.export(self.char).context['link']
        parts = urllib.parse.urlsplit(link)
        self.assertEqual(('https', 'www.dofusbook.net'), (parts.scheme, parts.netloc))
        self.assertEqual('/desktop/en/equipement/%s/objets' % roxx_norm.DOFUSBOOK_MODE, parts.path)

    def test_the_token_carries_each_field(self):
        norm = roxx_norm.decode(self.token_of(self.export(self.char)))
        self.assertEqual((200, roxx_norm.class_index('Iop'), 1),
                         (norm['level'], norm['class'], norm['gender']))
        self.assertEqual('Terre Iop' + roxx_norm.NAME_SUFFIX, norm['name'])
        self.assertEqual(sorted(DOFUS3_GEAR[1:] + [self.weapon.ankama_id]),
                         sorted(ankama for ankama in norm['ids'] if ankama))
        self.assertEqual(12541, norm['ids'][roxx_norm.SLOTS.index('fa')])
        self.assertEqual([100, 100, 0, 0, 100, 100], norm['scrolls'])
        self.assertEqual((weapon_forge.ELEMENTS.index('fire') + 1, 1),
                         (norm['element'], norm['potion']))
        hat = norm['pieces'][roxx_norm.SLOTS.index('ch')]
        indexes = roxx_norm.stat_index_by_key()
        self.assertIn((indexes['range'], 1), hat)
        line_key = self.structure.get_stat_by_id(self.line).key
        self.assertIn((indexes[line_key], self.low - self.hat.stat_ranges[self.line][1]), hat)
        self.assertEqual(0, sum(change for pieces in norm['pieces'] for index, change in pieces
                                if index == indexes['mp']))
        self.assertEqual([(indexes['mp'], 1)], norm['global'])

    def test_an_untouched_malus_line_sends_nothing(self):
        norm = roxx_norm.decode(self.token_of(self.export(self.char)))
        indexes = roxx_norm.stat_index_by_key()
        for ankama, key in ((14077, 'init'), (14078, 'mpres')):
            with self.subTest(ankama=ankama, key=key):
                pieces = norm['pieces'][norm['ids'].index(ankama)]
                self.assertEqual([], [change for index, change in pieces
                                      if index == indexes[key]])

    def test_the_pasted_link_builds_the_same_character(self):
        copy = self.paste(self.export(self.char).context['link'])
        self.assert_same(self.char, copy)
        hat = get_stat_overrides(copy)[self.hat.id]
        self.assertEqual({self.line: self.low, self.range: 1}, hat)
        options = get_options(copy)
        self.assertEqual((False, True, True),
                         (options['ap_exo'], options['mp_exo'], options['range_exo']))
        self.assertEqual({'damage': ('fire', 'strong')},
                         weapon_forge.read_choice(copy.weapon_forge))

    def test_the_copy_exports_the_same_token(self):
        token = self.token_of(self.export(self.char))
        copy = self.paste(self.export(self.char).context['link'])
        self.assertEqual(token, self.token_of(self.export(copy)))

    def test_the_page_says_what_travels_and_what_never_does(self):
        page = self.export(self.char).content.decode('utf-8')
        self.assertIn('id="export-norm"', page)
        self.assertIn('id="export-norm-staying"', page)
        self.assertNotIn('id="export-weapon-forge"', page)


class ATouchBuildComesBackTheSameTests(_NormRoundTrip):

    version = 'touch'

    def setUp(self):
        super().setUp()
        self.char, items = self.make(TOUCH_GEAR, 'Cra', {'ap_exo': True, 'mp_exo': False,
                                                         'range_exo': False},
                                     gender=0, name='Cra Touch')
        self.hat = next(item for item in items if item.ankama_id == 14063)
        self.line, self.low = _ranged_line(self.hat)
        set_stat_overrides(self.char, {self.hat.id: {self.line: self.low}})

    def test_the_link_opens_their_touch_site(self):
        link = self.export(self.char).context['link']
        self.assertTrue(link.startswith('https://touch.dofusbook.net/desktop/en/equipement/%s/'
                                        % roxx_norm.DOFUSBOOK_MODE))

    def test_wisdom_costs_capital_at_the_touch_price(self):
        norm = roxx_norm.decode(self.token_of(self.export(self.char)))
        wisdom = roxx_norm.characteristic_keys().index('wis')
        self.assertEqual(100, norm['capital'][wisdom])

    def test_the_pasted_link_builds_the_same_character(self):
        copy = self.paste(self.export(self.char).context['link'])
        self.assert_same(self.char, copy)
        self.assertEqual(self.low, get_stat_overrides(copy)[self.hat.id][self.line])
        self.assertTrue(get_options(copy)['ap_exo'])
        self.assertFalse(get_options(copy)['mp_exo'])

    def test_the_copy_exports_the_same_token(self):
        token = self.token_of(self.export(self.char))
        copy = self.paste(self.export(self.char).context['link'])
        self.assertEqual(token, self.token_of(self.export(copy)))


class ATouchBetaBuildGoesToTheTouchSiteTests(SimpleTestCase):

    def test_a_touchbeta_build_gets_a_touch_roxx_solver_link(self):
        self.assertTrue(dofusbook_export.supports('touchbeta'))
        self.assertTrue(dofusbook_export.uses_norm('touchbeta'))
        self.assertEqual('https://touch.dofusbook.net/desktop/en/equipement/%s/objets?stuff=x'
                         % roxx_norm.DOFUSBOOK_MODE,
                         dofusbook_export.norm_url('touchbeta', 'en', 'x'))

    def test_retro_and_its_beta_keep_the_stuffer_link(self):
        self.assertFalse(dofusbook_export.uses_norm('retro'))
        self.assertFalse(dofusbook_export.supports('retrobeta'))


class ARunedBuildTravelsWithoutItsRunesTests(_NormRoundTrip):

    def setUp(self):
        super().setUp()
        stand_in_runes(self)
        stand_in_transcendences(self)
        self.hat = piece('Hat', RESISTANCE_KEY)
        self.char = worn_by(self.client, [self.hat])
        self.rune = rune_for(self.hat, 'int')
        draconize(self.char, [(self.hat, RESISTANCE_KEY)])
        transcend(self.char, [(self.hat, self.rune)])
        set_current_game_version('dofus3')

    def test_the_piece_travels_and_both_runes_are_named_as_staying(self):
        page = self.export(self.char)
        name = self.structure.get_item_name_in_language(self.hat, 'en')
        self.assertIn(self.hat.ankama_id, roxx_norm.decode(self.token_of(page))['ids'])
        self.assertTrue(any(name in line for line in page.context['dracorunes_staying']))
        self.assertTrue(any(name in line for line in page.context['transcendences_staying']))

    def test_the_link_carries_the_catalogue_lines_not_the_runes(self):
        norm = roxx_norm.decode(self.token_of(self.export(self.char)))
        indexes = roxx_norm.stat_index_by_key()
        exos = {indexes['ap'], indexes['mp'], indexes['range']}
        self.assertEqual([], norm['pieces'][roxx_norm.SLOTS.index('ch')])
        self.assertEqual([], [(index, change) for index, change in norm['global']
                              if index not in exos or change != 1])

    def test_the_copy_wears_the_piece_without_either_rune(self):
        link = self.export(self.char).context['link']
        self.client.cookies.clear()
        copy = self.paste(link)
        self.assertEqual(_worn(self.char), _worn(copy))
        minimal = read_char_blob(copy.minimal_solution, None, 'minimal_solution', copy)
        self.assertFalse(getattr(minimal, 'dracorunes', None))
        self.assertFalse(getattr(minimal, 'transcendences', None))


class EveryNormLinkReadsOfflineTests(_NormRoundTrip):

    def norm(self):
        return {'level': 150, 'class': roxx_norm.class_index('Eniripsa'), 'gender': 1,
                'ids': [0, 0, 14063, 0, 0, 0, 0, 958] + [0] * 8,
                'capital': [100, 0, 0, 0, 0, 0], 'scrolls': [0, 50, 0, 0, 0, 0],
                'name': 'Soin'}

    def read(self, url):
        with self.assertNoNetwork():
            return dofusbook_import.read_build(url)

    def assertNoNetwork(self):
        from unittest import mock
        return mock.patch('chardata.dofusbook_import._urlopen_allowlisted',
                          side_effect=AssertionError('a norm link fetched something'))

    def test_a_roxxsolver_link_reads_its_build_parameter(self):
        build = self.read('https://roxxsolver.com/?build=%s' % roxx_norm.encode(self.norm()))
        self.assertEqual(('dofus3', 'roxxsolver.com'), (build['game_version'], build['source_host']))
        self.assertEqual(sorted([14063, 958]), sorted(build['item_ids']))
        self.assertEqual(('Eniripsa', 150, 1, 'Soin'),
                         (build['char_class'], build['level'], build['gender'], build['name']))
        self.assertEqual({'Vitality': 100}, build['base_points'])
        self.assertEqual({'Strength': 50}, build['base_scrolled'])

    def test_any_dofusbook_mode_with_a_norm_token_reads_through_the_norm(self):
        token = roxx_norm.encode(self.norm())
        for path in ('/desktop/fr/equipement/%s/objets' % roxx_norm.DOFUSBOOK_MODE,
                     '/desktop/fr/equipement/dofus-fashionista/objets',
                     '/desktop/es/equipement/un-autre-nom/objets', '/fr/equipement/objets'):
            with self.subTest(path=path):
                build = self.read('https://www.dofusbook.net%s?stuff=%s' % (path, token))
                self.assertEqual('Eniripsa', build['char_class'])

    def test_a_damaged_token_is_a_bad_link(self):
        token = roxx_norm.encode(dict(self.norm(), name='Soin' * 20))
        for url in ('https://www.dofusbook.net/desktop/fr/equipement/%s/objets?stuff=%s'
                    % (roxx_norm.DOFUSBOOK_MODE, token[:len(token) // 2]),
                    'https://www.dofusbook.net/desktop/fr/equipement/%s/objets?stuff=!!'
                    % roxx_norm.DOFUSBOOK_MODE,
                    'https://www.dofusbook.net/desktop/fr/equipement/%s/objets'
                    % roxx_norm.DOFUSBOOK_MODE,
                    'https://www.dofusbook.net/desktop/fr/equipement/dofus-fashionista/objets?stuff=!!',
                    'https://roxxsolver.com/?build=%s' % token[:len(token) // 2],
                    'https://roxxsolver.com/?build=',
                    'https://roxxsolver.com/'):
            with self.subTest(url=url):
                with self.assertRaises(dofusbook_import.ImportError_) as caught:
                    self.read(url)
                self.assertEqual('bad_link', caught.exception.args[0])

    def dofusbook_link(self, token, host='www.dofusbook.net'):
        return ('https://%s/desktop/fr/equipement/%s/objets?stuff=%s'
                % (host, roxx_norm.DOFUSBOOK_MODE, urllib.parse.quote(token, safe='')))

    def one_piece(self, slot, ankama, pieces=()):
        ids = [0] * roxx_norm.SLOT_COUNT
        lines = [[] for _ in range(roxx_norm.SLOT_COUNT)]
        ids[roxx_norm.SLOTS.index(slot)] = ankama
        lines[roxx_norm.SLOTS.index(slot)] = list(pieces)
        return roxx_norm.encode(dict(self.norm(), ids=ids, pieces=lines))

    def test_a_malus_line_moves_from_the_end_nearest_zero(self):
        ring = self.structure.get_item_by_ankama_id(14077)
        token = self.one_piece('a1', 14077, [(roxx_norm.stat_index_by_key()['init'], 4)])
        build = self.read(self.dofusbook_link(token))
        self.assertIn({'key': 'init', 'value': -397}, build['rolls'][ring.id])

    def test_a_foreign_malus_line_without_forgemagie_keeps_the_catalogue_value(self):
        wand = self.structure.get_item_by_ankama_id(180)
        build = self.read(self.dofusbook_link(self.one_piece('ar', 180)))
        self.assertEqual([wand.id], build['item_ids'])
        self.assertEqual([], [line for line in build['rolls'].get(wand.id, [])
                              if line['key'] == 'str'])

    def test_a_blank_name_travels_as_the_site_name_and_comes_back_blank(self):
        char, _items = self.make([14063, 958], 'Eniripsa', {'ap_exo': False, 'mp_exo': False,
                                                            'range_exo': False}, name='')
        token = self.token_of(self.export(char))
        self.assertEqual(roxx_norm.SITE_NAME, roxx_norm.decode(token)['name'])
        self.assertEqual('', self.read(self.dofusbook_link(token))['name'])

    def test_a_retro_roxx_solver_link_is_a_bad_link(self):
        link = self.dofusbook_link(roxx_norm.encode(self.norm()), host='retro.dofusbook.net')
        self.assertIsNone(dofusbook_import.parse_norm_link(link))
        with self.assertRaises(dofusbook_import.ImportError_) as caught:
            self.read(link)
        self.assertEqual('bad_link', caught.exception.args[0])

    def test_the_import_page_reads_a_roxxsolver_link(self):
        copy = self.paste('https://roxxsolver.com/?build=%s' % roxx_norm.encode(self.norm()))
        self.assertEqual(('Eniripsa', 150, 1, 'Soin'),
                         (copy.char_class, copy.level, copy.gender, copy.name))
        self.assertEqual(sorted([14063, 958]), _worn(copy))

    def test_an_old_stuffer_link_still_reads_the_old_way(self):
        from chardata.tests_dofusbook_export import CHARGE_MESUREE
        build = self.read('https://www.dofusbook.net/fr/equipement/dofus-stuffer/objets?stuff=%s'
                          % urllib.parse.quote(CHARGE_MESUREE, safe=''))
        self.assertTrue(build['class_is_unknown'])
        self.assertNotIn('gender', build)
