# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""The Wakfu enchantment page must list and describe the available sublimations."""

import collections
import json
import os
import re
import shutil
import subprocess

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import translation

from chardata import wakfu_enchant, wakfu_enchant_view
from chardata.wakfu_enchant_for_tests import snapshot, wakfu_char
from chardata.wakfu_flag_for_tests import wakfu_flag
from fashionistapulp import wakfu_legality, wakfu_sublimations
from fashionistapulp.structure import get_structure

SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                      'static', 'chardata', 'wakfu-enchant.js')
GOOD_DEED, ABANDON_THREE = 27134, 29006
CHANGE = """
var data = {white: 4}, texts = {runeOut: 'out %(rune)s'}, said = null;
var runesById = {7: {name: 'Fire', colour: 1}};
var held = [[1, 7, 3]];
function socketsOf() { return held; }
function setSockets(card, given, text) { said = text; }
function change(value) {
    socketChanged({value: value, closest: function () {
        return {getAttribute: function () { return '0'; }};
    }, classList: {contains: function (name) { return name === 'we-colour'; }}},
        {getAttribute: function () { return 'HEAD'; }});
    return [said === undefined ? '' : said, held[0].slice()];
}
console.log(JSON.stringify([change('4'), change('1'), change('2')]));
"""


class TheWakfuEnchantmentPageSaysWhatItDoesTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user('enchanter', password='x')
        self.client.force_login(self.owner)

    def _script(self, char):
        with wakfu_flag(True):
            page = self.client.get('/wakfu/enchant/%d/' % char.id)
        self.text = page.content.decode('utf-8')
        return json.loads(page.context['editor']['data'])

    def test_every_stat_a_total_can_hold_has_a_label_in_every_language(self):
        structure = get_structure('wakfu')
        block = wakfu_sublimations.load()
        keys = set(structure.stat_dict_key)
        for entry in (*block.STATES.values(), *block.PASSIVES.values()):
            keys.update(line[1] for line in entry['lines'])
            keys.update(key for one in entry['conversions'] for key in one[:2])
        self.assertIn('final_dmg_critical_percent', keys)
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with translation.override(language):
                texts = wakfu_enchant_view._texts(
                    wakfu_enchant_view.data._stamp(), wakfu_enchant_view._game_language())
                self.assertEqual([], sorted(
                    key for key in keys if wakfu_enchant_view._label(texts, key) == key), language)

    def test_no_two_sublimations_offered_do_the_same_and_the_game_has_each(self):
        offered = [row[0] for row in self._script(wakfu_char(owner=self.owner))['sublimations']]
        rows = collections.Counter(
            wakfu_sublimations.load().SUBLIMATIONS[ident] for ident in offered)
        self.assertEqual([], [row for row, count in rows.items() if count > 1])
        self.assertNotIn(GOOD_DEED, offered)
        self.assertGreater(len(offered), 200)

    def test_a_chosen_sublimation_is_always_offered(self):
        char = wakfu_char(owner=self.owner)
        snap = snapshot()
        position = next(iter(snap['runes']))
        for ident in (GOOD_DEED, ABANDON_THREE):
            wakfu_enchant.save(char, snap, wakfu_enchant.solver_choices(snap)._replace(
                sublimations={position: ident}))
            self.assertIn(ident, [row[0] for row in self._script(char)['sublimations']])

    def test_the_totals_are_said_to_be_those_of_a_fight(self):
        self._script(wakfu_char(owner=self.owner))
        title = self.text.index('id="we-totals-title"')
        self.assertIn('Values in a fight', self.text[title:title + 300])

    def test_the_fields_follow_the_theme_and_a_misplaced_sublimation_is_said_to_block(self):
        self._script(wakfu_char(owner=self.owner))
        self.assertIn('forms_darktheme', self.text)
        self.assertIn('cannot be saved',
                      wakfu_enchant_view._rule_text(wakfu_legality.SUBLIMATION_PATTERN))

    def test_a_doubled_rune_says_x2_before_its_name(self):
        with open(SCRIPT, encoding='utf-8') as script:
            source = script.read()
        self.assertRegex(source, r"\? 'x2 ' : ''\) \+ rune\.name")

    def test_a_colour_that_takes_a_rune_out_says_so(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with open(SCRIPT, encoding='utf-8') as script:
            source = script.read()
        parts = [re.search(r'    function %s\(.*?\n    }\n' % name, source, re.S).group(0)
                 for name in ('fill', 'socketChanged')]
        done = subprocess.run([node, '-e', '\n'.join(parts + [CHANGE])],
                              capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        self.assertEqual([['', [4, 7, 3]], ['', [1, 7, 3]], ['out Fire', [2, None, None]]],
                         json.loads(done.stdout))
        self.assertIn('drawState(said)', source)
