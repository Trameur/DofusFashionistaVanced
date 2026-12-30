# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The smithmagic page names the hunting rune, its number fields and a search the site failed to answer."""
from django.test import TestCase

from chardata.smithmagic_script_for_tests import RING, run_on_smithmagic


class TheSmithmagicPageNamesTests(TestCase):

    def run_page(self, body, **options):
        return run_on_smithmagic(self.client.get('/forgemagie/').content.decode('utf-8'), body, **options)

    def test_a_rune_that_raises_no_stat_is_counted_under_its_name(self):
        name, used, history = self.run_page("""
            $('fm-sim-start').click();
            throwRune('nostat', 'hunting', 'sc');
            var name = JSON.parse(given.data['fm-config']).noStatRunes[0].name;
            return [name, $('fm-sim-runes-used').text, $('fm-sim-history').text];
        """, item=dict(RING, is_weapon=True))
        self.assertIn(name, used)
        self.assertIn(name, history)

    def test_every_number_field_has_a_name_of_its_own(self):
        areas = self.run_page("""
            $('fm-sim-start').click();
            throwRune('vit', 0, 'ec');
            $('fm-sim-mode-real').click();
            return ['fm-rows', 'fm-sim-rows', 'fm-sim-meters', 'fm-sim-runes-used'].map(function (id) {
                return $(id).querySelectorAll('input').map(function (field) { return field.attributes['aria-label']; });
            });
        """)
        self.assertEqual([4, 4, 1, 1], [len(names) for names in areas])
        for names in areas:
            self.assertNotIn(None, names)
            self.assertEqual(len(names), len(set(names)))

    def test_a_search_the_site_did_not_answer_is_not_an_empty_one(self):
        empty, failed = self.run_page("""
            async function search(answer) {
                await settled();
                answers = [answer];
                type($('fm-search'), 'mist');
                await settled();
                return $('fm-search-results').text;
            }
            return [await search({status: 200, data: {items: []}}), await search({status: 500, data: {}})];
        """)
        self.assertEqual('The site did not answer correctly.', failed)
        self.assertNotEqual(failed, empty)
        self.assertTrue(empty)
