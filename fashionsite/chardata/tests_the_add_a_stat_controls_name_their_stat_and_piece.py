# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The number box and the plus button that add a stat say what they do, the box takes the name of the chosen stat."""
from unittest import skipIf

from django.template import Context, Template
from django.test import SimpleTestCase
from django.utils.translation import override

from chardata.node_for_tests import NODE, run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_an_exo_typed_on_a_malus_line_moves_the_total_at_once import HARNESS

ADD_ROW = """
var exoStatIds = {'20': 'ap'};
var statFilterOptions = [{id: '', label: 'None'}, {id: 7, label: 'Vitality'}, {id: 20, label: 'AP'}];
var box = $('#stat-lines-hat');
box.attr('data-roll-piece', 'Glass Hat');
showEditMode('hat', 17, []);
var row = box.children[0].children, select = row[0], number = row[1], plus = row[2];
return [''].concat([7, 20, '']).map(function(picked, turn) {
    if (turn) { select.val(picked); select.handlers.change.call(select); }
    return [number.attr('aria-label'), plus.attr('aria-label')];
});
"""


@skipIf(NODE is None, 'node is not installed')
class NamedAddControlsTests(SimpleTestCase):

    def test_the_box_and_the_button_are_named_in_two_languages(self):
        page = _read('templates', 'chardata', 'solution.html')
        for language, add in (('en', 'Add a stat - Glass Hat'), ('de', 'Wert hinzufügen - Glass Hat')):
            with self.subTest(language=language), override(language):
                source = Template('{% load i18n %}' + _function(page, 'showEditMode')).render(Context())
                self.assertEqual([[add, add], ['Vitality - Glass Hat', add], ['AP - Glass Hat', add], [add, add]],
                                 run_node(HARNESS, source + ADD_ROW, {'options': {}}))
