# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The enchantment workshop: totals, storage, refusals, access and markup."""

import json
import pickle
import re
import types
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import SimpleTestCase, TestCase

from chardata import wakfu_enchant
from chardata.char_blobs import read_char_blob
from chardata.options import set_setup_choices
from chardata.tests_wakfu_pages_carry_no_ad_code import AD_MARKERS, _every_slot_configured
from chardata.wakfu_enchant_for_tests import (CRA, LEVEL, four_socket_position, payload, snapshot,
                                              solved, three_colour_sublimation, wakfu_char)
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_aptitudes, wakfu_criteria, wakfu_defense, wakfu_legality
from fashionistapulp.structure import get_structure


class TheTotalsOfTheWorkshopAreTheSolversTests(SimpleTestCase):
    def setUp(self):
        self.structure = get_structure('wakfu')
        self.snap = snapshot()
        self.choices = wakfu_enchant.solver_choices(self.snap)

    def read(self, **fields):
        return wakfu_enchant.read(self.structure, self.snap, self.choices._replace(**fields))

    def test_the_solvers_choices_give_the_solvers_totals_and_no_problem(self):
        reading = self.read()
        self.assertEqual({key: value for key, value in solved().totals.items() if value},
                         reading.totals)
        self.assertEqual([], reading.problems)

    def test_a_stored_solution_object_gives_the_same_snapshot(self):
        """The result page keeps an object with these fields instead of the snapshot."""
        result = solved()
        solution = types.SimpleNamespace(
            item_per_slot=dict(self.snap['worn']), level=LEVEL, class_id=CRA, battleground=False,
            levels=dict(result.levels), aptitudes=dict(result.aptitudes),
            passives=tuple(result.passives), states=(), left_out={'systems': []},
            runes={position: tuple((one.rune, one.colour, one.tier, one.value, one.doubled)
                                   for one in sockets)
                   for position, sockets in result.runes.items()},
            sublimations=result.sublimations, specials=result.specials,
            spread=tuple((position, item.id, stat, number, tuple(elements))
                         for position, item, stat, number, elements
                         in result.build.spread_lines(result.worn)))
        self.assertEqual(self.snap, wakfu_enchant.from_solution(self.structure, solution))
        solution.left_out = {'systems': ['sublimations', 'passives']}
        self.assertFalse(wakfu_enchant.from_solution(self.structure, solution)['fight'])

    def test_every_kind_of_choice_moves_the_totals(self):
        before = self.read().totals
        self.assertTrue(self.choices.sublimations)
        for field in ('runes', 'aptitudes'):
            with self.subTest(field=field):
                self.assertNotEqual(before, self.read(**{field: {}}).totals)

    def test_an_aptitude_over_its_cap_or_its_category_budget_is_refused(self):
        caps = wakfu_aptitudes.caps(self.structure, LEVEL)
        budgets = wakfu_aptitudes.budgets(self.structure, LEVEL)
        table = wakfu_aptitudes.table(self.structure, LEVEL, False).abilities
        capped = next(ident for ident, cap in sorted(caps.items()) if 0 < cap)
        over = self.read(aptitudes={capped: caps[capped] + 1})
        self.assertIn(wakfu_legality.APTITUDE_CAP, [one.rule for one in over.problems])
        category = next(one for one in sorted(budgets) if budgets[one]
                        and sum(caps[ident] for ident in table if table[ident][0] == one)
                        > budgets[one])
        full = {ident: caps[ident] for ident in table if table[ident][0] == category}
        self.assertIn(wakfu_legality.APTITUDE_BUDGET,
                      [one.rule for one in self.read(aptitudes=full).problems])


class TheWorkshopPagesTests(TestCase):
    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)
        self.owner = User.objects.create_user('owner')
        self.char = wakfu_char(owner=self.owner)
        self.snap = snapshot()
        self.choices = wakfu_enchant.solver_choices(self.snap)
        self.position = four_socket_position(self.snap)
        self.client.force_login(self.owner)

    def url(self, action='', char=None):
        return '/wakfu/enchant/%d/%s' % ((char or self.char).pk, action and action + '/')

    def post(self, action, choices=None, client=None, **fields):
        body = dict(payload(self.snap, choices or self.choices), **fields)
        return (client or self.client).post(self.url(action), json.dumps(body),
                                            content_type='application/json')

    def held(self):
        self.char.refresh_from_db()
        return wakfu_enchant.choices_of(self.char, self.snap)

    def edited(self):
        """The solver's build with other colours and runes on one item and fewer points."""
        ident, pattern = three_colour_sublimation()
        runes = dict(self.choices.runes)
        runes[self.position] = tuple((colour, None, None) for colour in pattern)
        aptitude = min(self.choices.aptitudes)
        return self.choices._replace(
            runes=runes, sublimations=dict(self.choices.sublimations, **{self.position: ident}),
            aptitudes=self.choices.aptitudes
            | {aptitude: self.choices.aptitudes[aptitude] - 1})

    def test_an_edited_build_reads_back_as_it_was_saved(self):
        edited = self.edited()
        answer = self.post('save', edited)
        self.assertEqual(200, answer.status_code, answer.content)
        self.assertEqual(edited, self.held())
        html = self.client.get(self.url()).content.decode()
        shown = json.loads(re.search(r'<script[^>]*we-data[^>]*>(.*?)</script>', html,
                                     re.S).group(1))
        again = {name: shown['choices'][name]
                 for name in ('runes', 'sublimations', 'specials', 'aptitudes')}
        again['result'] = shown['result']
        expected = dict(payload(self.snap, edited), result=answer.json()['result'])
        self.assertEqual(json.loads(json.dumps(expected)), again)

    def test_the_preview_shows_the_totals_of_the_choices_and_saves_nothing(self):
        edited = self.edited()
        reading = self.post('preview', edited).json()['reading']
        totals = wakfu_enchant.read(get_structure('wakfu'), self.snap, edited).totals
        shown = {row['key']: row['now'] for row in reading['rows']}
        self.assertEqual(wakfu_defense.life(LEVEL, totals), shown['hp'])
        self.assertEqual([totals[key] for key in ('ap', 'mp', 'wp')],
                         [shown[key] for key in ('ap', 'mp', 'wp')])
        base = wakfu_criteria.base_values(get_structure('wakfu'), CRA)
        self.assertEqual(totals['ferocity'] + base['ferocity'][0], shown['ferocity'])
        self.assertEqual(totals['dmg_fire_percent'] + totals['dmg_in_percent'],
                         shown['dmg_fire_percent'])
        self.assertNotIn('dmg_in_percent', shown)
        self.assertEqual(self.choices, self.held())

    def test_a_save_that_breaks_a_rule_writes_nothing(self):
        ident, pattern = three_colour_sublimation()
        runes = dict(self.choices.runes)
        runes[self.position] = tuple((colour, None, None)
                                     for colour in (pattern[1], pattern[0], pattern[2]))
        wrong = self.choices._replace(
            runes=runes, sublimations=dict(self.choices.sublimations, **{self.position: ident}))
        answer = self.post('save', wrong)
        self.assertEqual(400, answer.status_code)
        self.assertEqual([self.position],
                         [one['position'] for one in answer.json()['reading']['problems']])
        self.assertEqual(self.choices, self.held())
        self.assertFalse(wakfu_enchant.is_edited(self.char, self.snap))

    def test_a_body_that_is_not_a_set_of_choices_is_refused(self):
        for body in ('', '[]', '{', json.dumps(dict(payload(self.snap, self.choices), runes=3)),
                     json.dumps(dict(payload(self.snap, self.choices), aptitudes={'1': 'x'})),
                     json.dumps(dict(payload(self.snap, self.choices), aptitudes={'1': True}))):
            for action in ('preview', 'save'):
                with self.subTest(body=body[:40], action=action):
                    answer = self.client.post(self.url(action), body,
                                              content_type='application/json')
                    self.assertEqual(400, answer.status_code)

    def test_choices_made_on_another_result_are_refused(self):
        self.assertEqual(409, self.post('save', result='another').status_code)
        self.assertEqual(self.choices, self.held())

    def test_the_way_back_drops_the_edits_and_keeps_the_other_options(self):
        set_setup_choices(self.char, {'wakfu': {'preset': 'kept'}})
        saved = self.post('save', self.edited())
        self.assertEqual(200, saved.status_code)
        answer = self.post('reset', result=saved.json()['result'])
        self.assertEqual(200, answer.status_code)
        self.assertEqual(self.choices, self.held())
        options = read_char_blob(self.char.options, {}, 'options', self.char)
        self.assertEqual({'preset': 'kept'}, options['wakfu'])
        self.assertNotIn(wakfu_enchant.OPTIONS_KEY, options)

    def test_another_account_or_a_guest_can_neither_open_nor_edit(self):
        other = self.client_class()
        other.force_login(User.objects.create_user('other'))
        for name, client in (('other', other), ('guest', self.client_class())):
            with self.subTest(client=name):
                self.assertEqual(403, client.get(self.url()).status_code)
                for action in ('preview', 'save', 'reset'):
                    self.assertEqual(403, self.post(action, self.edited(), client).status_code)
        self.assertEqual(self.choices, self.held())

    def test_a_save_and_a_reset_drop_the_cached_pages_of_the_build(self):
        with mock.patch('chardata.wakfu_enchant_view.remove_cache_for_char') as dropped:
            self.post('preview', self.edited())
            self.assertEqual(0, dropped.call_count)
            saved = self.post('save', self.edited())
            self.post('reset', result=saved.json()['result'])
        self.assertEqual([mock.call(self.char.pk)] * 2, dropped.call_args_list)

    def test_damaged_edits_read_as_the_optimizers_choices(self):
        self.assertEqual(200, self.post('save', self.edited()).status_code)
        self.char.refresh_from_db()
        kept = read_char_blob(self.char.options, {}, 'options', self.char)
        held = kept[wakfu_enchant.OPTIONS_KEY]
        for damage in ('text', {'result': held['result']}, dict(held, runes=None),
                       dict(held, runes={self.position: [[1]]}), dict(held, aptitudes=3)):
            with self.subTest(damage=damage):
                self.char.options = pickle.dumps({wakfu_enchant.OPTIONS_KEY: damage})
                self.char.save()
                self.assertEqual(200, self.client.get(self.url()).status_code)
                self.assertEqual(self.choices, self.held())

    def test_a_result_of_an_older_shape_has_no_editor(self):
        older = snapshot()
        del older['landing']
        for result in (older, dict(snapshot(), class_id=999),
                       {'version': wakfu_enchant.RESULT_VERSION, 'worn': {'HEAD': 1}},
                       types.SimpleNamespace(spread=(), item_per_slot={'HEAD': 1})):
            with self.subTest(result=type(result)):
                self.char.minimal_solution = pickle.dumps(result)
                self.char.save()
                page = self.client.get(self.url())
                self.assertEqual(200, page.status_code)
                self.assertNotContains(page, 'data-wakfu-enchant')
                self.assertEqual(404, self.post('save').status_code)

    def test_an_edit_is_a_post_and_the_page_is_not(self):
        self.assertEqual(405, self.client.post(self.url()).status_code)
        for action in ('preview', 'save', 'reset'):
            self.assertEqual(405, self.client.get(self.url(action)).status_code)

    def test_a_build_of_another_game_or_without_a_result_has_no_editor(self):
        dofus = wakfu_char(owner=self.owner, game_version='dofus3')
        self.assertEqual(404, self.client.get(self.url(char=dofus)).status_code)
        bare = wakfu_char(owner=self.owner)
        bare.minimal_solution = b''
        bare.save()
        page = self.client.get(self.url(char=bare))
        self.assertEqual(200, page.status_code)
        self.assertNotContains(page, 'data-wakfu-enchant')

    def test_every_url_is_missing_with_the_flag_off(self):
        with wakfu_flag(False):
            for action in ('', 'preview', 'save', 'reset'):
                with self.subTest(action=action):
                    self.assertEqual(404, self.client.get(self.url(action)).status_code)

    def test_the_page_carries_no_ad_code(self):
        with _every_slot_configured():
            html = self.client.get(self.url()).content.decode()
        for marker in AD_MARKERS:
            self.assertNotIn(marker, html)

    def test_every_control_is_native_and_named(self):
        html = self.client.get(self.url()).content.decode()
        editor = html[html.index('data-wakfu-enchant'):html.index('wakfu-enchant.js')]
        editor = re.sub(r'<script.*?</script>', '', editor, flags=re.S)
        labelled = set(re.findall(r'<label for="([^"]+)"', editor))
        inside_label = re.findall(r'<label class="we-sublimation-row">(.*?)</label>', editor, re.S)
        controls = re.findall(r'<(?:select|button|input)\b[^>]*>(?:[^<]*)', editor)
        self.assertGreater(len(controls), 50)
        for control in controls:
            ident = re.search(r' id="([^"]+)"', control)
            named = ('aria-label="' in control or 'type="hidden"' in control
                     or (ident and ident.group(1) in labelled)
                     or any(control in label for label in inside_label)
                     or ('<button' in control and control.split('>', 1)[1].strip()))
            self.assertTrue(named, control)
        self.assertNotRegex(editor, r'tabindex="[1-9-]')
        self.assertNotRegex(editor, r'\son\w+="')

    def test_the_page_speaks_the_five_languages(self):
        for prefix, title in (('', 'Sockets, runes and sublimations'),
                              ('/fr', 'Châsses, runes et sublimations'),
                              ('/es', 'Engarces, runas y sublimaciones'),
                              ('/pt', 'Engastes, runas e sublimações'),
                              ('/de', 'Sockel, Runen und Sublimationen')):
            with self.subTest(prefix=prefix):
                self.assertContains(self.client.get(prefix + self.url()), title)
