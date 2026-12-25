# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
"""A workshop page open since before a new set can neither reset nor save over that set's changes."""

import json
import os
import pickle
import re
import shutil
import subprocess
import unittest
from unittest import mock

from chardata import wakfu_enchant, wakfu_enchant_view, wakfu_search
from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.wakfu_solution_for_tests import ResultPageCase, make_solution, pieces

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      'static', 'chardata', 'wakfu-enchant.js')
RESET = """
var data = {result: 'shown', urls: {reset: '/reset/'}}, sequence = 0, timer = null, sent;
var choices = {};
if (body().result !== 'shown') throw Error('missing result');
var texts = {stale: 'reload', failed: 'failed', refused: 'refused'};
function post(url, body) {
    sent = [url, body];
    return {then: function (done) { done({status: 409, error: 'stale'}); }};
}
function drawState(text) { console.log(JSON.stringify([sent, text])); }
reset();
"""


class AWakfuResetFromAnOldPageTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.old = wakfu_enchant.stored_result(self.char)
        self.other = {place: ident for place, ident in pieces().items() if place != 'BELT'}

    def edit(self, char, **facts):
        """A new set, then changes made to it by hand."""
        found = make_solution(char, **(facts or {'item_per_slot': self.other}))
        self.assertTrue(wakfu_search.keep(char, found))
        char.refresh_from_db()
        snap = wakfu_enchant.stored_result(char)
        wakfu_enchant.save(char, snap, wakfu_enchant.solver_choices(snap)._replace(
            aptitudes={1: 3}))

    def points(self):
        self.char.refresh_from_db()
        return wakfu_enchant.choices_of(
            self.char, wakfu_enchant.stored_result(self.char)).aptitudes

    def post(self, action, snap, **fields):
        body = {'result': wakfu_enchant.revision(snap), **fields}
        return self.client.post('/wakfu/enchant/%d/%s/' % (self.char.pk, action),
                                json.dumps(body), content_type='application/json')

    def test_a_reset_of_the_set_worn_before_is_refused(self):
        self.edit(self.char)
        answer = self.post('reset', self.old)
        self.assertEqual({1: 3}, self.points())
        self.assertEqual((409, 'stale'), (answer.status_code, answer.json()['error']))

    def test_the_same_pieces_with_other_points_are_another_result(self):
        self.edit(self.char, aptitudes={1: 2})
        for action in ('preview', 'reset', 'save'):
            with self.subTest(action=action):
                answer = self.post(action, self.old)
                self.assertEqual((409, 'stale'), (answer.status_code, answer.json()['error']))
                self.assertEqual({1: 3}, self.points())

    def test_an_identical_result_stored_again_also_retires_the_open_page(self):
        self.edit(self.char, item_per_slot=self.old['worn'])
        self.assertEqual(409, self.post('reset', self.old).status_code)
        self.assertEqual({1: 3}, self.points())

    def test_a_workshop_saved_with_the_piece_fingerprint_still_opens_saves_and_resets(self):
        options = read_char_blob(self.char.options, {}, 'options')
        options['wakfu_enchant'] = {
            'result': wakfu_enchant.fingerprint(self.old), 'aptitudes': {1: 3},
            'runes': {}, 'sublimations': {}, 'specials': {}}
        self.char.options = pickle.dumps(options)
        self.char.save()
        html = self.text(self.path('enchant'))
        shown = json.loads(re.search(r'<script[^>]*we-data[^>]*>(.*?)</script>', html,
                                     re.S).group(1))
        self.assertEqual({'1': 3}, shown['choices']['aptitudes'])
        self.assertEqual(wakfu_enchant.revision(self.old, self.char), shown['result'])
        result = shown['result']
        for action in ('save', 'reset'):
            answer = self.post(action, self.old, result=result)
            self.assertEqual(200, answer.status_code)
            result = answer.json()['result']
            self.assertEqual({}, self.points())

    def test_a_reset_that_names_no_set_is_refused(self):
        self.edit(self.char)
        for body in ('{}', '[]', '', '{'):
            with self.subTest(body=body):
                answer = self.client.post('/wakfu/enchant/%d/reset/' % self.char.pk, body,
                                          content_type='application/json')
                self.assertIn(answer.status_code, (400, 409))
                self.assertEqual({1: 3}, self.points())

    def test_a_new_set_stored_during_the_request_keeps_its_changes(self):
        read = wakfu_enchant_view.get_char_or_raise
        empty = {'runes': {}, 'sublimations': {}, 'specials': {}, 'aptitudes': {}}

        def late(request, char_id):
            char = read(request, char_id)
            self.edit(Char.objects.get(pk=char_id), aptitudes={1: 2})
            return char

        for action, fields in (('reset', {}), ('save', empty)):
            with self.subTest(action=action):
                self.assertTrue(wakfu_search.keep(self.char, make_solution(self.char)))
                self.char.refresh_from_db()
                shown = wakfu_enchant.stored_result(self.char)
                with mock.patch.object(wakfu_enchant_view, 'get_char_or_raise', late):
                    answer = self.post(action, shown, result=wakfu_enchant.revision(
                        shown, self.char), **fields)
                self.assertEqual(409, answer.status_code)
                self.assertEqual({1: 3}, self.points())

    def test_a_reset_of_the_set_shown_gives_the_searchs_choices_back(self):
        self.edit(self.char)
        snap = wakfu_enchant.stored_result(self.char)
        answer = self.post('reset', snap, result=wakfu_enchant.revision(snap, self.char))
        self.assertEqual(200, answer.status_code)
        self.assertEqual({}, self.points())

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_button_names_its_set_and_says_to_reload(self):
        with open(SCRIPT, encoding='utf-8') as handle:
            source = handle.read()
        parts = [re.search(r'    function %s\(.*?\n    }\n' % name, source, re.S).group(0)
                 for name in ('body', 'errorText', 'reset')]
        done = subprocess.run([shutil.which('node'), '-e', '\n'.join(parts + [RESET])],
                              capture_output=True, text=True, timeout=60, check=True)
        self.assertEqual([['/reset/', {'result': 'shown'}], 'reload'], json.loads(done.stdout))
