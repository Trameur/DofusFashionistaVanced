# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A second exo typed on a piece that holds one is refused with its reason, in the language of the page."""
from unittest import skipIf

from django.template import Context, Template
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import HARNESS

ADD_AN_EXO = """
var MAX_STAT_VALUE = 99999, exoStatIds = {'20': 'ap', '21': 'mp'}, statIdToKey = {}, trueExoOverrides = {}, said = [];
function holdsAnotherExo() { return options.holds; }
function rollRefused() { return false; }
function sayNotSaved(answer) { said.push(answer.responseJSON.message); }
function saveOverride(posted) { saved.push(posted.stat_id); }
$('#stat-lines-cape').attr('data-roll-piece', 'Cape');
showEditMode('cape', 17, []);
var row = $('#stat-lines-cape').children[0].children;
row[0].val(20);
row[1].val(1);
row[2].handlers.click.call(row[2]);
return [said, saved];
"""


@skipIf(NODE is None, 'node is not installed')
class SecondExoTests(SimpleTestCase):

    def add_an_exo(self, holds, language='en'):
        with override(language):
            source = Template('{% load i18n %}' + _function(
                _read('templates', 'chardata', 'solution.html'), 'showEditMode')).render(Context())
        return run_node(HARNESS, source + ADD_AN_EXO,
                        {'options': {'holds': holds}, 'per_item': True, 'overrides': {}})

    def test_the_reason_is_said_and_nothing_is_saved(self):
        for language, reason in (('en', 'A piece carries one exo only'), ('fr', 'Une pièce ne porte qu’un seul exo')):
            with self.subTest(language=language):
                said, saved = self.add_an_exo(True, language)
                self.assertEqual(1, len(said))
                self.assertTrue(said[0].startswith(reason), said)
                self.assertEqual([], saved)

    def test_a_piece_without_an_exo_takes_it(self):
        self.assertEqual([[], [20]], self.add_an_exo(False))
