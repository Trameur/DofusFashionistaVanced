# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The scripts and pages write a figure above 999 with the thousands mark of the language of the page."""

import re

from django.template import engines
from django.test import SimpleTestCase
from django.utils import translation
from django.utils.formats import number_format

from chardata import compare_fight, wakfu_game_text, wakfu_guide_tables, workshop_view
from chardata.node_for_tests import run_node
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read

LANGUAGES = ('en', 'fr', 'de', 'es', 'pt')
VALUES = (0, 7, 999, 1000, -1234, 38303, 1285857)
GROUPED = """
var asked = JSON.parse(process.argv[2]), window = {};
var document = {documentElement: {lang: ''}};
eval('window.groupedFigure = ' + process.argv[1].trim().replace(/;$/, ''));
console.log(JSON.stringify(asked.languages.map(function (language) {
    document.documentElement.lang = language;
    return asked.values.map(function (value) { return window.groupedFigure(value).replace(/\\xa0/g, '_'); });
})));
"""
ONE_FIGURE = """
var asked = JSON.parse(process.argv[2]), document = {documentElement: {lang: 'es'}}, quantityFormatter = new Intl.NumberFormat('es', {useGrouping: 'always'});
var window = {groupedFigure: function (value) { return '<' + value + '>'; }};
eval(process.argv[1]);
console.log(JSON.stringify(eval(asked).replace(/\\xa0/g, '_')));
"""


def script(name):
    return _read('static', 'chardata', name)


def template(name):
    return _read('templates', 'chardata', name)


class GroupedFiguresTests(SimpleTestCase):

    def test_the_scripts_use_the_marks_of_the_templates(self):
        source = re.search(r'window\.groupedFigure = (function .*?\n    \};)', script('spell_tip.js'), re.S).group(1)
        shown = run_node(GROUPED, source, {'languages': LANGUAGES, 'values': VALUES})
        for language, figures in zip(LANGUAGES, shown):
            with self.subTest(language=language), translation.override(language):
                self.assertEqual([number_format(value, 0, force_grouping=True).replace('\xa0', '_') for value in VALUES], figures)

    def test_the_cells_of_the_pages_go_through_the_shared_function(self):
        for source, name, call, expected in (
                (template('solution.html'), 'formatDofusStatValue', 'formatDofusStatValue(4123)', '<4123>'),
                (template('compare_sets.html'), 'compareFigure', 'compareFigure(4123)', '<4123>'),
                (script('solution_popup.js'), 'popupFigure', 'popupFigure(4123)', '<4123>')):
            with self.subTest(name=name):
                self.assertEqual(expected, run_node(ONE_FIGURE, _function(source, name), call))

    def test_the_damage_of_a_spell_card_is_grouped(self):
        lines = _function(template('spells.html'), 'writeDamageLine')
        self.assertGreaterEqual(lines.count('figure('), 2)

    def test_the_counts_and_limits_of_the_pages_go_through_the_grouping_filter(self):
        for name, pattern in (('encyclopedia.html', r'\{\{\s*items_count\s*\}\}'),
                              ('encyclopedia.html', r'=(?:resource|monster)_total\s*%\}'),
                              ('score_breakdown_panel.html', r'\{\{\s*line\.value\s*\}\}'),
                              ('forgemagie.html', r'\{\{\s*row\.max_over\s*\}\}'),
                              ('encyclopedia_monster.html', r'\{\{\s*g\.hp\s*\}\}'),
                              ('user_profile.html', r'\{\{\s*total_views\s*\}\}')):
            with self.subTest(name=name, pattern=pattern):
                self.assertNotRegex(template(name), pattern)

    def test_a_gallery_figure_is_grouped_and_a_written_one_stays(self):
        cell = re.search(r'\{% if build\.stats_in_fight %\}\{\{.*?\{% endif %\}', template('shared_builds.html')).group(0)
        shown = engines['django'].from_string('{% load i18n %}' + cell)
        with translation.override('de'):
            self.assertEqual('4.321', shown.render({'build': {}, 'stat': {'value': 4321}}))
            self.assertEqual('4 321 LP', shown.render({'build': {'stats_in_fight': True}, 'stat': {'value': '4 321 LP'}}))

    def test_the_craft_ingredients_of_a_build_are_grouped(self):
        recipe = {'ingredients': [{'quantity': 5299}], 'recipes_available': True}
        self.assertIn(' 5.299 ', workshop_view._ingredients_payload(recipe, 'de')['ingredients_meta'])
        self.assertIn('(window.groupedFigure || String)(ing.quantity)', template('solution.html'))
        self.assertIn('(window.groupedFigure || String)(one.quantity)', script('wakfu-tools.js'))

    def test_the_life_of_a_monster_offered_as_a_target_is_grouped(self):
        self.assertIn('(window.groupedFigure || String)(entry.hp)', script('compare_target.js'))

    def test_the_comparison_of_fights_is_grouped(self):
        with translation.override('fr'):
            self.assertEqual('12\xa0345', compare_fight._figure(12345))


class SpanishThousandsTests(SimpleTestCase):

    def test_spanish_wakfu_figures_use_the_mark_of_the_dofus_pages(self):
        with translation.override('es'):
            dofus = number_format(30000, 0, force_grouping=True)
            self.assertEqual(dofus, wakfu_guide_tables.number(30000, 'es'))
            self.assertEqual(dofus, wakfu_game_text.localized(wakfu_game_text._plain(30000), 'es'))

    def test_spanish_scripts_use_the_same_mark(self):
        self.assertEqual('9_000', run_node(ONE_FIGURE, _function(script('workshop.js'), 'formatQuantity'),
                                             'formatQuantity(9000)'))
