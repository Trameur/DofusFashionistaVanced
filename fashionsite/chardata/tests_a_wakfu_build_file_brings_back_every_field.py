# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The JSON file of a Wakfu build brings back every field, and its imports are counted without what they held."""

import copy
import dataclasses
import json
import re
import unittest
from unittest import mock

from django.contrib.auth.models import User
from django.test import override_settings
from django.utils import timezone

from chardata import (wakfu_build_file, wakfu_build_file_view, wakfu_build_options, wakfu_deck, wakfu_enchant,
                      wakfu_search, wakfu_solution, wakfu_spells_data)
from chardata.models import Char, ImportAttempt, ImportSourceHit
from chardata.tests_the_import_page_counts_which_site_a_paste_comes_from import BROWSER
from chardata.wakfu_solution_for_tests import ResultPageCase, pieces
from fashionistapulp import wakfu_solve, wakfu_sublimations
from fashionistapulp.structure import get_structure

# What the solver proved or measured about its own search
SEARCH_FACTS = {'key', 'origin', 'seconds', 'rounds', 'status', 'settled', 'settled_by', 'value',
                'damage_top', 'damage_floor', 'unlocks', 'unlock_count', 'legacy_left_out'}


@unittest.skipIf(wakfu_sublimations.load() is None,
                 'generate_wakfu_special_items.py has not been run')
class AWakfuBuildFileBringsBackEveryField(ResultPageCase):

    solved = None

    def setUp(self):
        super().setUp()
        structure = get_structure('wakfu')
        choices = wakfu_build_options.read(self.char)
        if self.solved is None:
            # A solved set carries what the hand-made one leaves out: spread lines, sublimations
            result = wakfu_solve.solve_build(
                structure, seconds=60,
                **wakfu_build_options.solve_arguments(structure, self.char.level, choices))
            type(self).solved = wakfu_solution.from_result(
                structure, self.char.level, choices, 'key', result)
        self.solved.key = wakfu_search.Search(self.char).key
        wakfu_search.keep(self.char, self.solved)
        self.char.refresh_from_db()

    @property
    def file(self):
        return '/wakfu/export/fashionista/%d/' % self.char.pk

    def exported(self):
        return self.client.get(self.file).json()

    def post(self, payload, confirm=True):
        text = payload if isinstance(payload, str) else json.dumps(payload)
        data = {'text': text, 'confirm': '1'} if confirm else {'text': text}
        return self.client.post('/wakfu/import/text/', data, HTTP_USER_AGENT=BROWSER)

    def brought_back(self, payload):
        before = set(Char.objects.values_list('pk', flat=True))
        response = self.post(payload)
        self.assertEqual(response.status_code, 302, response.content[:300])
        return Char.objects.exclude(pk__in=before).get()

    def test_the_set_worn_and_its_figures_come_back(self):
        copied = wakfu_solution.read(self.brought_back(self.exported()))
        names = set(vars(self.solved)) - SEARCH_FACTS
        self.assertTrue({'totals', 'sheet_totals', 'spread', 'life', 'turn_damage'} <= names)
        for name in sorted(names):
            with self.subTest(field=name):
                self.assertEqual(getattr(copied, name), getattr(self.solved, name))

    def test_the_set_covers_runes_sublimations_aptitudes_and_passives(self):
        for name in ('runes', 'sublimations', 'aptitudes', 'passives', 'item_per_slot',
                     'spread', 'levels'):
            self.assertTrue(getattr(self.solved, name), name)

    def test_what_the_solver_proved_does_not_travel(self):
        copied = wakfu_solution.read(self.brought_back(self.exported()))
        self.assertEqual((copied.origin, copied.status, copied.settled),
                         (wakfu_solution.IMPORTED, None, False))

    def test_the_name_the_class_and_the_level_come_back(self):
        Char.objects.filter(pk=self.char.pk).update(name='My tank', char_name='Bob')
        copied = self.brought_back(self.exported())
        self.char.refresh_from_db()
        self.assertEqual(
            (copied.name, copied.char_name, copied.level, copied.char_class,
             copied.game_version, copied.owner),
            ('My tank', 'Bob', self.char.level, self.char.char_class, 'wakfu',
             User.objects.get(username='wakfu_owner')))

    def test_every_choice_comes_back(self):
        structure = get_structure('wakfu')
        items = [item.id for item in structure.get_items_list()]
        pet = next(item for item in structure.get_items_list()
                   if getattr(item, 'level_cap', None))
        nation = 30
        asked = wakfu_build_options.WakfuChoices(
            class_id=self.solved.class_id, preset='tank', elements=('water', 'air'),
            content='pvp', movement=0.25, battleground=True, rarities_out=(5, 7),
            min_item_level=20, budget='realistic', minimums={'ap': 7, 'hp': 900},
            proposed=('ap',),
            locked=((items[0], None), (items[1], None)), forbidden=(items[2], items[3]),
            aptitudes={sorted(structure.aptitude_abilities)[0]: 1}, pet_level=10,
            mount_level=5, rune_tier=2, item_levels={pet.id: 3}, runes='none',
            sublimations='none', passives='none',
            state={'wakfu_gauge': 51, 'company_rank': 2, 'nation': nation,
                   'citizenship': {nation: 500}})
        start = wakfu_build_options.WakfuChoices()
        for field in dataclasses.fields(asked):
            self.assertNotEqual(getattr(asked, field.name), getattr(start, field.name),
                                field.name)
        self.assertEqual(wakfu_build_options.problems(structure, self.char.level, asked), [])
        wakfu_build_options.store(self.char, asked)
        copied = wakfu_build_options.read(self.brought_back(self.exported()))
        for field in dataclasses.fields(asked):
            with self.subTest(field=field.name):
                self.assertEqual(getattr(copied, field.name), getattr(asked, field.name))

    def test_the_set_comes_back_after_a_piece_above_its_level_is_locked(self):
        higher = pieces(200, ('HEAD',))['HEAD']
        wakfu_build_options.store(self.char, wakfu_build_options.lock(
            self.choices(), higher, 'HEAD'))
        Char.objects.filter(pk=self.char.pk).update(level=200)
        copied = self.brought_back(self.exported())
        self.assertEqual(self.solved.item_per_slot,
                         getattr(wakfu_solution.read(copied), 'item_per_slot', None))
        self.assertEqual(((higher, 'HEAD'),), wakfu_build_options.read(copied).locked)

    def test_the_runes_and_aptitudes_changed_by_hand_come_back(self):
        snap = wakfu_enchant.stored_result(self.char)
        held = wakfu_enchant.choices_of(self.char, snap)
        position = sorted(held.runes)[0]
        runes = dict(held.runes)
        runes[position] = tuple((colour, None, None) for colour, _rune, _tier in runes[position])
        aptitudes = dict(held.aptitudes)
        aptitudes.pop(sorted(aptitudes)[0])
        changed = held._replace(runes=runes, aptitudes=aptitudes)
        wakfu_enchant.save(self.char, snap, changed)
        copied = self.brought_back(self.exported())
        snap = wakfu_enchant.stored_result(copied)
        self.assertTrue(wakfu_enchant.is_edited(copied, snap))
        self.assertEqual(wakfu_enchant.choices_of(copied, snap),
                         wakfu_enchant.choices_of(self.char, wakfu_enchant.stored_result(
                             self.char)))

    def test_the_deck_comes_back(self):
        unlocks = wakfu_spells_data.active_unlocks(
            wakfu_spells_data.index('en'), self.solved.class_id)
        passives = wakfu_sublimations.passives_of(self.solved.class_id, self.char.level)[:2]
        deck = wakfu_deck.Deck(tuple(sorted(unlocks, key=unlocks.get)[:3]), tuple(passives))
        self.assertTrue(deck.passives)
        wakfu_deck.store(self.char, deck)
        self.assertEqual(wakfu_deck.read(self.brought_back(self.exported())), deck)

    def test_a_second_export_writes_the_same_file(self):
        first = self.exported()
        self.assertTrue(first['set']['current'])
        copied = self.brought_back(first)
        second = self.client.get('/wakfu/export/fashionista/%d/' % copied.pk).json()
        self.assertEqual(second, first)

    def test_the_result_page_says_the_set_was_imported(self):
        copied = self.brought_back(self.exported())
        page = self.client.get('/wakfu/solution/%d/' % copied.pk).content.decode()
        self.assertIn('This set was imported:', page)
        self.assertNotIn('/wakfu/continuesearch/', page)

    def test_a_refused_set_leaves_no_build_or_guest_session_pointing_to_it(self):
        payload = self.exported()
        self.client.logout()
        before = Char.objects.count()
        with mock.patch.object(wakfu_search, 'keep', return_value=False) as keep:
            answer = self.post(payload)
        keep.assert_called_once()
        self.assertEqual(409, answer.status_code)
        self.assertEqual(before, Char.objects.count())
        self.assertNotIn('wakfu', self.client.session.get('char_ids', {}))

    def test_a_stale_enchantment_rolls_back_the_whole_import(self):
        payload = self.exported()
        payload['enchantment'] = {name: payload['set'][name]
                                  for name in ('runes', 'sublimations', 'specials', 'aptitudes')}
        before = Char.objects.count()
        with mock.patch.object(wakfu_enchant, 'save',
                               side_effect=wakfu_enchant.StaleResult) as save:
            answer = self.post(payload)
        save.assert_called_once()
        self.assertContains(answer, 'This build has a new result.', status_code=409)
        self.assertEqual(before, Char.objects.count())

    def test_the_preview_creates_nothing(self):
        before = Char.objects.count()
        response = self.post(self.exported(), confirm=False)
        self.assertContains(response, 'Bring this build in')
        self.assertEqual(Char.objects.count(), before)

    def test_only_the_owner_exports(self):
        self.client.force_login(User.objects.create_user('someone_else'))
        self.assertNotEqual(self.client.get(self.file).status_code, 200)

    def test_an_old_set_that_names_one_element_twice_counts_it_once(self):
        old = copy.deepcopy(self.solved)
        old.origin = wakfu_solution.IMPORTED
        lines = list(old.spread)
        index = next(i for i, line in enumerate(lines) if len(line[-1]) > 1 and line[3])
        position, item, key, value, names = lines[index]
        first, second = names[:2]
        lines[index] = (position, item, key, value, (first, first, *names[2:]))
        old.spread = tuple(lines)
        self.assertTrue(wakfu_search.keep(self.char, old))
        self.char.refresh_from_db()
        snap = wakfu_enchant.stored_result(self.char)
        self.assertIn('data-wakfu-enchant', self.text(self.path('enchant')))
        for edited in (False, True):
            with self.subTest(edited=edited):
                if edited:
                    wakfu_enchant.save(self.char, snap, wakfu_enchant.solver_choices(snap))
                shown = wakfu_enchant.edited_solution(get_structure('wakfu'), self.char, old)
                self.assertEqual(edited, shown.enchanted)
                self.assertEqual((first, *names[2:]), shown.spread[index][-1])
                self.assertEqual(old.sheet_totals.get(first, 0), shown.sheet_totals.get(first, 0))
                self.assertEqual(old.sheet_totals.get(second, 0) - value,
                                 shown.sheet_totals.get(second, 0))
                self.text()

    def test_a_set_whose_line_counts_one_element_twice_is_left_out(self):
        payload = self.exported()
        lines = next(line for rows in payload['set']['spread'].values()
                     for line in rows if len(line) > 1)
        lines[1] = lines[0]
        reading = wakfu_build_file.read(json.dumps(payload))
        self.assertIsNone(reading.solution)
        self.assertEqual(['set'], reading.warnings)

    def test_a_set_that_breaks_a_rule_is_left_out_and_the_choices_kept(self):
        payload = self.exported()
        for change in ({'aptitudes': {key: 999 for key in payload['set']['aptitudes']}},
                       {'worn': dict(payload['set']['worn'], HEAD=999999999)},
                       {'level': 1}, {'passives': [1]}, {'spread': {}},
                       {'runes': {next(iter(payload['set']['runes'])): [[1, 1, 99]] * 9}},
                       {'class_id': 99999}):
            broken = copy.deepcopy(payload)
            broken['set'].update(change)
            with self.subTest(change=sorted(change)):
                reading = wakfu_build_file.read(json.dumps(broken))
                self.assertIsNone(reading.solution)
                self.assertEqual(reading.warnings, ['set'])
                self.assertEqual(reading.choices, wakfu_build_options.read(self.char))

    def test_an_item_the_game_lost_is_left_out_of_the_choices(self):
        payload = self.exported()
        payload['choices']['forbidden'] = [999999999]
        reading = wakfu_build_file.read(json.dumps(payload))
        self.assertEqual(reading.choices.forbidden, ())
        self.assertIn('choices', reading.warnings)

    @mock.patch.object(wakfu_build_file_view, 'IMPORT_POSTS_PER_ACCOUNT', 10 ** 6)
    def test_no_field_of_another_shape_reaches_the_page_as_an_error_of_ours(self):
        payload = self.exported()
        strange = (None, [], {}, 'x', -1, 1.5, True, [[]], [{}], {'x': {}}, {'1': [None]},
                   10 ** 30, [10 ** 30], {'head': [10 ** 30]}, {'\u00b2': 1},
                   {'citizenship': 5})
        paths = [('level',), ('name',), ('choices',), ('set',), ('deck',), ('enchantment',)]
        paths += [('choices', name) for name in payload['choices']]
        paths += [('set', name) for name in payload['set']]
        paths += [('deck', 'actives'), ('deck', 'passives'), ('enchantment', 'runes'),
                  ('enchantment', 'aptitudes')]
        for path in paths:
            for value in strange:
                broken = copy.deepcopy(payload)
                broken.setdefault('deck', {'actives': [], 'passives': []})
                broken.setdefault('enchantment', {
                    'runes': {}, 'sublimations': {}, 'specials': {}, 'aptitudes': {}})
                held = broken
                for name in path[:-1]:
                    held = held[name]
                held[path[-1]] = value
                with self.subTest(path=path, value=value):
                    response = self.post(broken, confirm=False)
                    self.assertIn(response.status_code, (200, 400))

    def test_a_file_that_is_no_build_is_refused(self):
        payload = self.exported()
        for text in ('[1]', '{', 'Zorglub Quietus', json.dumps(dict(payload, format='other')),
                     json.dumps(dict(payload, version=2)), json.dumps(dict(payload, game='chess')),
                     '{"a": "%s"}' % ('x' * 40000)):
            with self.subTest(text=text[:40]):
                before = Char.objects.count()
                self.assertEqual(self.post(text).status_code, 400)
                self.assertEqual(Char.objects.count(), before)

    def test_a_dofus_file_is_sent_to_the_dofus_page(self):
        response = self.post({'format': 'fashionista-build', 'version': 1, 'game': 'dofus3',
                              'items': [44]})
        self.assertEqual(response.status_code, 400)
        self.assertContains(response, '/import/text/', status_code=400)
        self.assertContains(response, 'Dofus 3', status_code=400)

    def test_a_wakfu_file_on_a_dofus_page_is_sent_to_the_wakfu_page(self):
        response = self.client.post('/import/text/', {'text': json.dumps(self.exported())})
        self.assertContains(response, 'href="/wakfu/import/text/"')

    def test_a_wakfu_file_sent_to_the_dofus_address_moves_to_the_wakfu_one(self):
        text = json.dumps(self.exported())
        response = self.client.post('/import/build/', {'data': text, 'hop': '1'})
        self.assertEqual((response.status_code, response['Location']),
                         (307, '/wakfu/import/build/'))
        shown = self.client.post('/wakfu/import/build/', {'data': text, 'hop': '1'})
        self.assertContains(shown, 'Bring this build in')

    def test_a_guest_who_holds_a_build_is_not_given_a_second_one(self):
        payload = self.exported()
        self.client.logout()
        self.assertEqual(self.post(payload).status_code, 302)
        before = Char.objects.count()
        response = self.post(payload)
        self.assertContains(response, 'You already have a build on Wakfu')
        self.assertEqual(Char.objects.count(), before)

    def test_a_build_without_aptitudes_comes_back_without_points_to_spend(self):
        wakfu_build_options.change(self.char, aptitudes=wakfu_build_options.APTITUDES_OFF)
        payload = self.exported()
        payload['set']['aptitudes'] = {}
        reading = wakfu_build_file.read(json.dumps(payload))
        self.assertEqual({}, reading.solution.unspent)

    def failures(self):
        self.client.force_login(User.objects.create_superuser('boss', 'b@x.test', 'x'))
        return self.client.get(
            '/admin-tools/', {
                'tab': 'import_failures', 'version': 'wakfu',
                'to': timezone.localdate().isoformat()}).content.decode()

    @override_settings(IMPORT_CAPTURE_CONTENT=True)
    def test_the_staff_page_lists_the_imports_that_failed_and_keeps_nothing_of_them(self):
        secret = 'Zorglub Quiet'
        payload = dict(self.exported(), name=secret, char_name=secret)
        self.assertEqual(400, self.post(dict(payload, level='x')).status_code)
        self.assertEqual(400, self.post(json.dumps(payload)[:-9]).status_code)
        broken = copy.deepcopy(payload)
        broken['choices']['forbidden'] = [999999999]
        self.assertEqual(302, self.post(broken).status_code)
        self.assertEqual(302, self.post(payload).status_code)
        rows = list(ImportAttempt.objects.order_by('pk'))
        self.assertEqual([('error', 'bad_field'), ('error', 'not_json'),
                          ('partial', 'left_out'), ('imported', '')],
                         [(row.outcome, row.reason) for row in rows])
        self.assertEqual('build.level', rows[0].summary['field'])
        for row in rows:
            stored = str([getattr(row, one.attname) for one in ImportAttempt._meta.concrete_fields])
            self.assertNotIn('Zorglub', stored)
            self.assertNotIn('wakfu_owner', stored)
            self.assertEqual(('', '', {}), (row.text, row.link, row.unread))
        hit = ImportSourceHit.objects.get()
        self.assertEqual(('api', 'wakfu', 4, 2),
                         (hit.source, hit.game_version, hit.attempts, hit.imported))
        page = self.failures()
        self.assertEqual(3, len(re.findall(r'id="?import-attempt-', page)))
        self.assertIn('bad_field', page)

    def test_a_preview_then_its_confirm_is_one_import(self):
        payload = self.exported()
        self.client.get('/wakfu/import/text/')
        self.post(payload, confirm=False)
        self.assertEqual('previewed', ImportAttempt.objects.get().outcome)
        self.post(payload)
        self.assertEqual('imported', ImportAttempt.objects.get().outcome)
