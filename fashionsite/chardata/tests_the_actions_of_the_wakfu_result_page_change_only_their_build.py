# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Lock, forbid, swap, remove, search on, closest set and sharing of a Wakfu build."""

import re
import shutil
import subprocess
import tempfile
from unittest import mock
from urllib.parse import urlencode

from django.contrib.auth import get_user_model
from django.test import Client
from django.utils.html import escape

from chardata import (fashion_action, solution_view, solver_slots, wakfu_search,
                      wakfu_solution_view, wakfu_urls)
from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.solution import get_solution, set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution import CLOSEST, EDITED, MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution, pieces
from fashionistapulp.structure import get_structure

POSTED = ('searchagain', 'continuesearch', 'closestset', 'keepclosest', 'setitemlocked',
          'setitemforbidden', 'exchange', 'remove')
SOLVING = ('searchagain', 'continuesearch', 'closestset', 'exchange', 'remove')
READ = ('solution', 'infeasible', 'itemexchange', 'itemadd', 'fashion')
SHARING = ('getsharinglink', 'hidesharinglink')


SHARING_HARNESS = r"""
var focused = null, answer = null, nodes = {};
function node(id) {
    return {id: id, hidden: id === 'wakfu-unshare', disabled: false, value: '', dataset: {},
            setAttribute: function() {},
            addEventListener: function(name, run) { this.press = run; },
            focus: function() { if (!this.disabled && !this.hidden) { focused = id; } }};
}
var document = {getElementById: function(id) { return nodes[id] = nodes[id] || node(id); }};
var $ = {post: function() {
    var calls = [], step = function(kind) {
        return function(run) { calls.push([kind, run]); return request; };
    };
    var request = {always: step('always'), done: step('done'), fail: step('fail')};
    answer = function() {
        calls.forEach(function(one) { if (one[0] !== 'fail') { one[1]('link'); } });
    };
    return request;
}};
"""


class TheActionsOfTheWakfuResultPageTests(ResultPageCase):
    def head(self):
        return self.stored.item_per_slot['HEAD']

    def post(self, name, client=None, **values):
        return (client or self.client).post(self.path(name), values)

    def other_piece(self, position):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        return next(one.id for one in structure.get_available_items_list()
                    if (one.type, position) in fits and one.level <= self.char.level
                    and one.id != self.stored.item_per_slot.get(position))

    def test_a_locked_piece_is_kept_by_the_next_search_then_let_go(self):
        self.post('setitemlocked', slot='HEAD', item_id=self.head(), locked='true')
        self.assertEqual(((self.head(), 'HEAD'),), tuple(self.choices().locked))
        self.assertIn('Your choices changed', self.text())
        self.post('setitemlocked', item_id=self.head(), locked='false')
        self.assertEqual((), tuple(self.choices().locked))
        self.assertNotIn('Your choices changed', self.text())

    def test_a_forbidden_piece_is_listed_and_allowed_again(self):
        self.post('setitemforbidden', item_id=self.head(), forbidden='true')
        self.assertEqual((self.head(),), tuple(self.choices().forbidden))
        self.assertIn('Forbidden pieces', self.text())
        self.post('setitemforbidden', item_id=self.head(), forbidden='false')
        self.assertEqual((), tuple(self.choices().forbidden))

    def test_the_picker_lists_pieces_of_the_slot_the_character_may_wear(self):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        for name in ('itemexchange', 'itemadd'):
            text = self.text(self.path(name) + '?slot=HEAD')
            found = [int(re.search(r'value="?(\d+)', tag).group(1))
                     for tag in re.findall(r'<button[^>]*item_id[^>]*>', text)]
            self.assertGreater(len(found), 5)
            self.assertNotIn(self.head(), found)
            for ident in found:
                one = structure.get_item_by_id(ident)
                self.assertIn((one.type, 'HEAD'), fits)
                self.assertLessEqual(one.level, self.char.level)

    def test_a_piece_above_the_level_is_named_with_its_level_and_refused_for_it(self):
        structure = get_structure('wakfu')
        fits = structure.get_type_positions()
        high = max((one for one in structure.get_available_items_list()
                    if (one.type, 'HEAD') in fits), key=lambda one: (one.level, one.id))
        text = self.text(self.path('itemexchange') + '?' + urlencode(
            {'slot': 'HEAD', 'q': high.name}))
        self.assertIn('they need more than level %d:' % self.char.level, text)
        self.assertRegex(text, r'%s\s*\(Level %d\)' % (re.escape(escape(high.name)), high.level))
        self.assertNotIn('they need more than level', self.text(
            self.path('itemexchange') + '?slot=HEAD'))
        with self.solving(None) as run:
            answer = self.post('exchange', slot='HEAD', item_id=high.id)
        self.assertFalse(run.called)
        self.assertIn('above_level', answer['Location'])
        self.assertIn('this piece needs a higher level', self.text(answer['Location']))

    def test_a_swap_a_removal_and_an_addition_store_the_new_set(self):
        for name, values, note in (
                ('exchange', {'slot': 'HEAD', 'item_id': self.other_piece('HEAD')}, 'changed'),
                ('exchange', {'slot': 'LEGS', 'item_id': self.other_piece('LEGS')}, 'changed'),
                ('remove', {'slot': 'NECK'}, 'removed')):
            with self.subTest(name=name, values=values):
                found = make_solution(self.char, origin=EDITED, value=float(len(note)))
                with self.solving(found) as run:
                    response = self.post(name, **values)
                self.assertEqual('%s?done=%s&slot=%s#slot-%s' % (
                    self.path('solution'), note, values['slot'], values['slot']),
                    response['Location'])
                asked = dict((place, ident) for ident, place in run.call_args.kwargs['locked'])
                expected = dict(self.stored.item_per_slot)
                expected.pop(values['slot'], None)
                if 'item_id' in values:
                    expected[values['slot']] = values['item_id']
                self.assertEqual(expected, asked)
                self.assertFalse(set(expected.values()) & set(run.call_args.kwargs['forbidden']))
                self.assertEqual(found.value, self.held().value)
                set_minimal_solution(self.char, self.stored)

    def test_a_change_no_build_allows_leaves_the_set_as_it_was(self):
        for cause, note in ((wakfu_search.INFEASIBLE, 'change_infeasible'),
                            (wakfu_search.TIME, 'change_time')):
            with self.subTest(cause=cause), self.solving(wakfu_search.NoSet(cause)):
                response = self.post('remove', slot='HEAD')
                self.assertIn('?done=%s&slot=HEAD' % note, response['Location'])
                self.assertEqual(self.stored.item_per_slot, self.held().item_per_slot)

    def test_a_piece_of_another_slot_or_no_piece_at_all_is_refused(self):
        for name, values in (
                ('exchange', {'slot': 'HEAD', 'item_id': self.stored.item_per_slot['NECK']}),
                ('exchange', {'slot': 'Hat', 'item_id': self.head()}),
                ('exchange', {'slot': 'HEAD', 'item_id': 'x'}),
                ('remove', {'slot': ''}),
                ('setitemlocked', {'slot': 'NECK', 'item_id': self.head(), 'locked': 'true'}),
                ('setitemforbidden', {'item_id': 999999999, 'forbidden': 'true'})):
            with self.subTest(name=name, values=values), self.solving(self.stored) as run:
                self.assertEqual(404, self.post(name, **values).status_code)
                run.assert_not_called()

    def test_a_longer_search_keeps_the_better_set_only(self):
        for value, note in ((9.0, 'no_better'), (12.0, 'better')):
            with self.subTest(value=value):
                self.stored = make_solution(self.char, settled=False)
                set_minimal_solution(self.char, self.stored)
                with self.solving(make_solution(self.char, value=value,
                                                item_per_slot=pieces(50))) as run:
                    response = self.post('continuesearch')
                self.assertTrue(response['Location'].endswith('done=' + note))
                self.assertEqual(self.stored.totals, dict(run.call_args.kwargs['point']))
                self.assertEqual(max(value, 10.0), self.held().value)

    def test_the_closest_set_is_shown_then_kept_on_request_only(self):
        self.char = make_char(self.owner, minimums={'ap': 16})
        with self.solving(wakfu_search.NoSet(wakfu_search.INFEASIBLE)):
            response = self.client.get(self.path('fashion'))
        self.assertEqual(self.path('infeasible'), response['Location'])
        text = self.text(self.path('infeasible'))
        self.assertIn('No set keeps all your choices', text)
        self.assertIn('closestset', text)
        near = make_solution(self.char, origin=CLOSEST, shortfalls=(('ap', 16, 11),))
        MEMORY.keep_better(wakfu_search.Search(self.char).key, near, CLOSEST)
        text = self.text(self.path('infeasible'))
        self.assertIn('It misses these minimums', text)
        self.assertIsNone(self.held())
        self.post('keepclosest')
        self.assertEqual(near.item_per_slot, self.held().item_per_slot)
        self.assertIn('This is the closest one found', self.text())

    def test_keeping_a_set_warns_only_the_owner_about_to_publish(self):
        self.char = make_char(self.owner, minimums={'ap': 16})
        near = make_solution(self.char, origin=CLOSEST, shortfalls=(('ap', 16, 11),))
        MEMORY.keep_better(near.key, near, CLOSEST)
        warning = 'Keeping this set will make your build public.'
        with mock.patch.object(wakfu_solution_view, '_failure', return_value=wakfu_search.INFEASIBLE):
            for auto, shared, expected in ((False, False, 0), (True, True, 0), (True, False, 1)):
                with self.subTest(auto=auto, shared=shared):
                    self.char.auto_publish, self.char.link_shared = auto, shared
                    self.char.save()
                    page = self.text(self.path('infeasible'))
                    self.assertIn('Keep this set', page)
                    self.assertEqual(expected, page.count(warning))
            visitor = get_user_model().objects.create_user('plume', is_superuser=True)
            self.client.force_login(visitor)
            page = self.text(self.path('infeasible'))
            self.assertIn('Keep this set', page)
            self.assertNotIn(warning, page)
            self.client.logout()
            self.char.owner = None
            self.char.save()
            with mock.patch('chardata.anon_projects.owns_anon_char', return_value=True):
                page = self.text(self.path('infeasible'))
                self.assertIn('Keep this set', page)
                self.assertNotIn(warning, page)

    def test_the_answer_of_a_piece_is_said_in_its_own_slot(self):
        page = self.client.get(self.path('solution') + '?done=removed&slot=NECK')
        text = page.content.decode('utf-8')
        slot = text.index('id="slot-NECK"')
        self.assertEqual('NECK', page.context['note_slot'])
        self.assertGreater(text.index('wakfu-slot-note'), slot)
        self.assertNotIn('wakfu-slot-note', self.text())

    def test_a_forbidden_piece_still_worn_is_marked_and_can_be_allowed_again(self):
        self.assertNotIn('Allow again', self.text())
        self.post('setitemforbidden', item_id=self.head(), forbidden='true')
        self.assertIn('Allow again', self.text())
        self.post('setitemforbidden', item_id=self.head(), forbidden='false')
        self.assertNotIn('Allow again', self.text())

    def test_a_class_without_a_spell_for_the_choices_is_told_so(self):
        said = 'your class has no spell for the elements'
        for locked, shown in (((), True), (((self.head(), 'HEAD'),), False)):
            self.char = make_char(self.owner, locked=locked)
            with self.solving(wakfu_search.NoSet(wakfu_search.CHOICES)):
                self.client.post(self.path('searchagain'))
            self.assertEqual(shown, said in self.text(self.path('infeasible')), locked)

    def test_a_set_found_after_a_failure_clears_it(self):
        with self.solving(wakfu_search.NoSet(wakfu_search.TIME)):
            self.client.post(self.path('searchagain'))
        self.assertIn('Time ran out before a set was found', self.text(self.path('infeasible')))
        with self.solving(self.stored):
            self.client.post(self.path('searchagain'))
        self.assertEqual(302, self.client.get(self.path('infeasible')).status_code)

    def test_a_build_without_a_set_starts_its_search_from_the_page(self):
        self.char = make_char(self.owner)
        self.assertIn(self.path('fashion'), self.text())

    def test_another_account_and_a_guest_reach_no_page_and_change_nothing(self):
        intruder = Client()
        intruder.force_login(get_user_model().objects.create_user('other', password='x'))
        before = Char.objects.filter(pk=self.char.pk).values().get()
        values = {'slot': 'HEAD', 'item_id': self.other_piece('HEAD'), 'locked': 'true',
                  'forbidden': 'true'}
        for who, client in (('other', intruder), ('guest', Client())):
            with self.solving(self.stored) as run:
                for name in POSTED + SHARING:
                    with self.subTest(who=who, name=name):
                        self.assertIn(self.post(name, client, **values).status_code, (403, 404))
                for name in READ:
                    with self.subTest(who=who, name=name):
                        self.assertIn(client.get(self.path(name), {'slot': 'HEAD'}).status_code,
                                      (403, 404))
                run.assert_not_called()
        self.assertEqual(before, Char.objects.filter(pk=self.char.pk).values().get())

    def test_an_action_without_the_forms_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        with self.solving(self.stored) as run:
            for name in POSTED + SHARING:
                with self.subTest(name=name):
                    self.assertEqual(403, self.post(name, client, slot='HEAD').status_code)
            run.assert_not_called()

    def test_a_deleted_build_answers_no_page_and_no_action(self):
        shared = self.post('getsharinglink').content.decode('utf-8')
        Char.objects.filter(pk=self.char.pk).update(deleted=True)
        with self.solving(self.stored) as run:
            for name in READ:
                with self.subTest(name=name):
                    self.assertEqual(403, self.client.get(
                        self.path(name), {'slot': 'HEAD'}).status_code)
            for name in POSTED + SHARING:
                with self.subTest(name=name):
                    self.assertEqual(403, self.post(name, slot='HEAD').status_code)
            run.assert_not_called()
        self.assertEqual(404, Client().get(
            '/wakfu/s/' + shared.split('/wakfu/s/')[1]).status_code)

    def test_a_wakfu_build_is_not_solved_by_a_dofus_page(self):
        with self.solving(self.stored) as run:
            for prefix in ('', '/beta', '/dofus2', '/touch', '/retro'):
                for name in ('fashion', 'solution', 'infeasible'):
                    with self.subTest(prefix=prefix, name=name):
                        self.assertEqual(404, self.client.get(
                            '%s/%s/%d/' % (prefix, name, self.char.id)).status_code)
            run.assert_not_called()

    def test_every_search_waits_for_a_solver_slot(self):
        set_minimal_solution(self.char, make_solution(self.char, settled=False))
        with tempfile.TemporaryDirectory() as folder, self.settings(
                SOLVER_SLOTS=1, SOLVER_SLOT_DIR=folder), self.solving(self.stored) as run:
            with mock.patch.object(solver_slots, '_take_slot', return_value=None):
                for name in SOLVING:
                    with self.subTest(name=name):
                        self.assertEqual(429, self.post(
                            name, slot='NECK', item_id=self.other_piece('NECK')).status_code)
            run.assert_not_called()
            with mock.patch.object(solver_slots, 'SOLVES_PER_CLIENT', 2):
                found = [self.post('searchagain').status_code for _ in range(3)]
            self.assertEqual([302, 302, 429], found)

    def test_an_action_answers_to_a_post_only(self):
        for name in POSTED:
            with self.subTest(name=name):
                self.assertEqual(405, self.client.get(self.path(name)).status_code)

    def test_a_dofus_build_is_not_served_by_the_wakfu_pages(self):
        Char.objects.filter(pk=self.char.pk).update(game_version='dofus3')
        with self.solving(self.stored) as run:
            for name in READ:
                with self.subTest(name=name):
                    self.assertEqual(404, self.client.get(self.path(name)).status_code)
            for name in POSTED:
                with self.subTest(name=name):
                    self.assertEqual(404, self.post(name, slot='HEAD').status_code)
            run.assert_not_called()

    def test_a_shared_build_opens_for_a_visitor_without_its_actions(self):
        link = self.post('getsharinglink').content.decode('utf-8')
        shared = '/wakfu/s/' + link.split('/wakfu/s/')[1]
        visitor = Client().get(shared)
        self.assertEqual(200, visitor.status_code)
        text = visitor.content.decode('utf-8')
        self.assertIn('id="slot-HEAD"', re.sub(r'id=(slot-\w+)', r'id="\1"', text))
        for name in POSTED + SHARING + ('itemexchange', 'itemadd'):
            self.assertNotIn('/wakfu/%s/' % name, text)
        self.assertNotIn('noindex', text)
        self.post('hidesharinglink')
        self.assertIn(Client().get(shared).status_code, (403, 404))

    def test_the_public_pages_read_past_a_shared_wakfu_build(self):
        self.post('getsharinglink')
        encoded = encode_char_id(self.char.id)
        for path in ('/', '/wakfu/', '/sharedbuilds/', '/sitemap.xml', '/api/v1/shared-builds/',
                     '/api/v1/shared-builds/%s/' % encoded, '/best_combo_linked/%s/' % encoded):
            with self.subTest(path=path):
                self.assertEqual(200, Client().get(path).status_code)
        self.assertIsNone(get_solution(self.char))

    def test_with_the_flag_off_every_route_is_missing(self):
        paths = [self.path(name) for name in POSTED + READ + SHARING]
        paths.append('/wakfu/s/Braise/abc/')
        with wakfu_flag(False):
            for path in paths:
                for ask in (self.client.get, self.client.post):
                    with self.subTest(path=path, ask=ask.__name__):
                        self.assertEqual(404, ask(path).status_code)

    def test_sharing_and_stopping_keep_the_keyboard_focus_on_the_page(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        page = self.client.get(self.path('solution')).content.decode()
        script = next(one for one in re.findall(r'<script>(.*?)</script>', page, re.S)
                      if "'wakfu-share'" in one)
        program = SHARING_HARNESS + script + """
            nodes['wakfu-share'].press(); answer(); console.log(focused);
            nodes['wakfu-unshare'].press(); answer(); console.log(focused);"""
        done = subprocess.run([node, '-e', program], capture_output=True, timeout=60, check=True)
        self.assertEqual(['wakfu-share-url', 'wakfu-share'], done.stdout.decode().split())

    def test_every_route_of_the_result_page_is_covered_here(self):
        known = set(POSTED + READ + SHARING)
        served = (wakfu_solution_view.__name__, fashion_action.__name__, solution_view.__name__)
        found = {re.match(r'\^(\w+)/\(\?P<char_id>', str(one.pattern))
                 for one in wakfu_urls.urlpatterns if one.callback.__module__ in served}
        self.assertEqual(set(), {one.group(1) for one in found if one} - known)
