# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The difference of two best turns of the compare page is followed by the one their damage on a later turn leaves, and has no colour when the two do not agree."""
import re
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import SimpleTestCase, TestCase

from chardata import compare_sets_view
from chardata.compare_fight import blank_difference, difference, fight_rows
from chardata.tests_the_character_tab_of_the_target_picker import _make_build
from chardata.tests_the_compare_page_shows_what_the_target_deals_to_each_set import FIRST, SECOND

SENTENCES = {'en': '+220 in all', 'fr': '+220 en tout', 'es': '+220 en total', 'pt': '+220 no total', 'de': '+220 insgesamt'}


def _hit(total, later=0):
    return {'total': total, 'later_total': later, 'hp_share': None, 'turns': None}


class TheDifferenceTests(SimpleTestCase):

    def test_the_whole_difference_adds_the_later_part_of_each_side(self):
        for later, whole in (((0, 640), '+220'), ((640, 0), '-1,060'), ((100, 740), '+220'), ((0, 420), '0')):
            with self.subTest(later=later):
                self.assertEqual('%s in all' % whole, difference(1000, 580, later=later)['whole'])

    def test_two_sets_with_as_much_landing_later_have_one_difference(self):
        self.assertEqual({'text': '-420', 'better': False}, difference(1000, 580, later=(300, 300)))
        self.assertEqual({'text': '-420', 'better': False}, difference(1000, 580))
        self.assertEqual({'text': '0', 'better': None}, difference(5, 5))

    def test_a_colour_is_kept_only_when_both_differences_have_the_same_sign(self):
        for second, later, better in ((580, (0, 640), None), (580, (0, 420), None), (1000, (0, 50), None),
                                      (580, (0, 100), False), (1200, (300, 200), True), (1200, (300, 0), None)):
            with self.subTest(second=second, later=later):
                self.assertIs(better, difference(1000, second, later=later)['better'])

    def test_the_damage_a_set_takes_later_counts_too_and_less_of_it_is_better(self):
        row, = fight_rows((FIRST, SECOND), {}, {1: _hit(500), 2: _hit(400, 60)})
        self.assertEqual({'text': '-100', 'better': True, 'whole': '-40 in all'}, row['diff'])
        row, = fight_rows((FIRST, SECOND), {}, {1: _hit(500), 2: _hit(400, 300)})
        self.assertIsNone(row['diff']['better'])

    def test_a_blank_keeps_the_line_only_where_an_answer_may_bring_it(self):
        self.assertIsNone(blank_difference(False))
        self.assertIn('whole', blank_difference(True))
        for later in (True, False):
            row, = fight_rows((FIRST, SECOND), {}, {}, {}, waiting=('taken',), later=later)
            self.assertEqual(later, row['diff'] is not None)


class ThePageTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'
        caches['best_turn'].clear()
        caches['fights'].clear()
        self.pair = [_make_build(self.owner, 'dofus3', name, 'Cra') for name in 'AB']

    def _difference(self, turns, language='en'):
        """The difference cell of the best turn row, each build having the (total, later part) given, None when it is still to be searched."""
        found = {build.pk: {'total': turn[0], 'later_total': turn[1]} for build, turn in zip(self.pair, turns) if turn}
        before = {build.pk: None for build, turn in zip(self.pair, turns) if not turn}
        searches = compare_sets_view.FightSearches
        with mock.patch.object(searches, 'of', lambda _self, row: found if row == 'turn' else {}), \
                mock.patch.object(searches, 'before', lambda _self, row: before if row == 'turn' else {}), \
                mock.patch.object(searches, 'waiting', lambda _self, row: False), \
                mock.patch.object(compare_sets_view, '_best_turn_rows', lambda chars, *_rest: (
                    {build.pk: found.get(build.pk, {}).get('total') for build in self.pair},
                    None if before else turns[1][0] - turns[0][0], '')):
            page = self.client.get('/compare_sets/%d/%d/' % (self.pair[0].pk, self.pair[1].pk),
                                   HTTP_ACCEPT_LANGUAGE=language, follow=True)
        row = re.search(r'<tr[^>]*compare-best-turn-row[^>]*>(.*?)</tr>', page.content.decode('utf-8'), re.S).group(1)
        return re.search(r'<td[^>]*>(?:(?!<td).)*</td>$', row.strip(), re.S).group(0)

    def test_the_page_says_it_in_five_languages_and_the_first_number_alone_has_no_colour(self):
        for language, sentence in SENTENCES.items():
            with self.subTest(language=language):
                cell = self._difference(((1000, 0), (580, 640)), language)
                self.assertRegex(cell, r'>\s*-420\s*<span[^>]*compare-best-turn-later[^>]*>%s</span>' % re.escape(sentence))
                self.assertNotRegex(cell, 'red-text|green-text')

    def test_two_sets_without_a_later_part_read_as_before(self):
        cell = self._difference(((1000, 0), (580, 0)))
        self.assertIn('red-text', cell)
        self.assertNotIn('compare-best-turn-later', cell)

    def test_a_difference_still_to_come_keeps_the_place_of_the_line_without_showing_it(self):
        cell = self._difference(((1000, 640), None))
        self.assertRegex(cell, r'<td[^>]*data-waiting')
        self.assertRegex(cell, r'>\s*-\s*<span[^>]*compare-best-turn-later')
