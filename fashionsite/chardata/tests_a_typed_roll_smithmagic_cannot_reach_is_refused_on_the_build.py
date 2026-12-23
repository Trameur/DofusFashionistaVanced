# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A roll typed on a piece of a build is refused above what smithmagic reaches, with the limit, and a saved one is kept."""
import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase, TestCase

from chardata import inventory_view
from chardata.lock_forbid import get_stat_overrides, set_item_stat_override
from chardata.roll_limits import smithmagic_limits
from chardata.tests_the_weights_and_minimums_page_offers_what_each_version_reaches import _PageMixin
from fashionistapulp.structure import get_structure

SAVED_BEFORE = 99999
STUBS = r"""
var said = [], rollLimits = {'11': {limits: {'5': 7}, limit_text: 'Out of reach: {name}, {max} at most.'}};
function sayNotSaved(answer) { said.push(answer.responseJSON.message); }
REFUSED
console.log(JSON.stringify([rollRefused(11, 5, 7, 'AP'), rollRefused(11, 5, 8, 'AP'), rollRefused(11, 6, 900, 'HP'),
                            rollRefused(12, 5, 900, 'AP'), said]));
"""


class ATypedRollSmithmagicCannotReachIsRefusedOnTheBuildTests(_PageMixin, TestCase):

    def setUp(self):
        super().setUp()
        self.structure = get_structure(self.version)
        self.ap = self.structure.get_stat_by_key('ap').id
        self.item = next(item for item in self.structure.get_items_list()
                         if any(stat_id == self.ap for stat_id, _value in item.stats))
        self.most = smithmagic_limits(self.structure, self.item, ['ap'])['ap']

    def typed(self, value, stat_id=None):
        return self.client.post(self.url('setitemstatoverride'), {
            'item_id': self.item.id, 'stat_id': stat_id or self.ap, 'value': str(value)})

    def stored(self):
        self.char.refresh_from_db()
        return get_stat_overrides(self.char).get(self.item.id, {})

    def test_the_highest_roll_is_stored_and_one_more_is_refused_with_the_limit(self):
        self.assertEqual(b'ok', self.typed(self.most).content)
        refused = self.typed(self.most + 1)
        self.assertEqual(400, refused.status_code)
        self.assertEqual(inventory_view.refused_rolls_text(self.structure, {'ap': self.most}), refused.json()['message'])
        self.assertEqual({self.ap: self.most}, self.stored())

    def test_an_exotic_point_stays_within_the_limit(self):
        listed = dict(self.item.stats)[self.ap]
        self.assertGreaterEqual(self.most, listed + 1)

    def test_a_roll_saved_before_is_kept_beside_a_new_one(self):
        vitality = self.structure.get_stat_by_key('vit').id
        set_item_stat_override(self.char, self.item.id, self.ap, SAVED_BEFORE)
        self.assertEqual(b'ok', self.typed(5, vitality).content)
        self.assertEqual(b'ok', self.typed(SAVED_BEFORE).content)
        self.assertEqual(400, self.typed(SAVED_BEFORE - 1).status_code)
        self.assertEqual({self.ap: SAVED_BEFORE, vitality: 5}, self.stored())

    def test_the_details_page_says_why_a_roll_is_not_saved(self):
        answer = self.client.post(self.url('project').replace('/project/', '/saveproject/'), {
            'project': 'x', 'charname': 'x', 'class': 'Iop', 'level': '200',
            'setup_locks': 'overrides',
            'setup_locks_override': '%d:%d:%d' % (self.item.id, self.ap, self.most + 1)})
        self.assertIn(inventory_view.refused_rolls_text(self.structure, {'ap': self.most}), answer.json()['locks']['lifted'])
        self.assertEqual({}, self.stored())

    def test_the_page_is_told_the_limit_of_each_line(self):
        details = self.client.post(self.url('project').split('/project/')[0] + '/getitemdetails/',
                                   {'item': self.item.id}).json()
        self.assertEqual(self.most, details['limits'][str(self.ap)])
        self.assertEqual(inventory_view.refused_rolls_text(self.structure, {'ap': self.most}),
                         details['limit_text'].replace('{name}', 'AP').replace('{max}', str(self.most)))


class TouchTypedRollSmithmagicCannotReachIsRefusedOnTheBuildTests(
        ATypedRollSmithmagicCannotReachIsRefusedOnTheBuildTests):
    version = 'touch'


class RetroTypedRollSmithmagicCannotReachIsRefusedOnTheBuildTests(
        ATypedRollSmithmagicCannotReachIsRefusedOnTheBuildTests):
    version = 'retro'


class TheBuildPageRefusesARollBeforeItIsSentTests(SimpleTestCase):

    def test_a_roll_above_the_limit_is_refused_with_its_reason(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        path = os.path.join(os.path.dirname(__file__), 'templates', 'chardata', 'solution.html')
        with open(path, encoding='utf-8') as handle:
            refused = re.search(r'function rollRefused\(.*?\n        \}', handle.read(), re.S).group(0)
        done = subprocess.run([node, '-e', STUBS.replace('REFUSED', refused)], capture_output=True, text=True)
        self.assertEqual('', done.stderr)
        self.assertEqual([False, True, False, False, ['Out of reach: AP, 7 at most.']], json.loads(done.stdout))
