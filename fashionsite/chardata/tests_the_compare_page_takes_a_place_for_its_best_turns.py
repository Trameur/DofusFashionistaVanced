# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The best turns of the compare page are searched in the place and under the CPU count of compare_turns: a quick one is on the page when it loads, a slow one is left blank for compare_turns, and a visitor past the count gets the page with dashes and a sentence."""
import re
from unittest import mock

from chardata import solver_slots, turn_limits
from chardata.compare_sets_view import TURNS_UNFINISHED
from chardata.tests_the_compare_turns_stop_at_a_budget_and_are_searched_once import ANSWERS, BROWSER, _OneSlot

ROW = re.compile(r'<tr[^>]*compare-fight-row.*?</tr>', re.S)
CELL = re.compile(r'<td align="center"[^>]*>(.*?)</td>', re.S)


class TheBestTurnOfThePageTests(_OneSlot):

    page_searches = True

    def setUp(self):
        self.slow = set()
        super().setUp()
        patched = mock.patch.object(solver_slots, 'cpu_clock', lambda: self.now)
        patched.start()
        self.addCleanup(patched.stop)

    def _searching(self):
        def search(_searches, row, build_id):
            self.searched.append((row, build_id))
            self.now += 0.25
            if build_id in self.slow and not turn_limits._here.limit.finishes:
                raise turn_limits.SearchStopped()
            return ANSWERS[row]
        return search

    def page(self, builds, **headers):
        return self.client.get(self.url(builds).replace('compare_turns', 'compare_sets'), **(headers or BROWSER))

    def cells(self, html):
        return [[re.sub('<[^>]+>', '', cell).strip() for cell in CELL.findall(row)] for row in ROW.findall(html)]

    def test_a_quick_turn_is_on_the_page_and_its_cpu_is_counted(self):
        builds = self.builds(2)
        page = self.page(builds)
        self.assertEqual([('turn', build.pk) for build in builds], self.searched)
        self.assertEqual(['500', '500', '0'], self.cells(page.content.decode())[0])
        self.assertEqual({500}, set(self.spent().values()))

    def test_a_slow_turn_alone_is_left_blank_and_answered_later(self):
        builds = self.builds(2)
        self.slow = {builds[1].pk}
        page = self.page(builds)
        first, second, difference = self.cells(page.content.decode())[0]
        self.assertEqual(('500', '...', '-'), (first, second[:3], difference[:1]))
        self.assertContains(page, 'data-turns-url')

        self.assertEqual(['500', '500', '0'], self.cells(self.ask(builds).json()['rows'])[0])

    def test_a_taken_place_leaves_the_turns_blank_to_be_asked_for(self):
        builds = self.builds(2)
        self.hold(1, 'fight')
        page = self.page(builds)
        self.assertEqual([], self.searched)
        self.assertEqual(200, page.status_code)
        self.assertEqual({'...'}, {cell[:3] for cell in self.cells(page.content.decode())[0][:2]})
        self.assertContains(page, 'data-turns-url')

    def test_a_visitor_past_the_count_gets_the_page_with_dashes_and_a_sentence(self):
        builds = self.builds(2)
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            page = self.page(builds)
        self.assertEqual([], self.searched)
        self.assertEqual(200, page.status_code)
        rows = self.cells(page.content.decode())
        self.assertEqual({'-'}, {cell for row in rows for cell in row})
        self.assertEqual(5, len(rows))
        self.assertTrue(page.context['fight_note'].endswith(str(TURNS_UNFINISHED)))
        for held_back in ('data-turns-url', 'aria-busy="true"', 'data-waiting', 'compare_turns.js'):
            self.assertNotContains(page, held_back)

    def test_a_known_turn_is_shown_to_a_visitor_past_the_count(self):
        builds = self.builds(2)
        self.page(builds)
        with mock.patch.object(solver_slots, 'FIGHT_CPU_MS_PER_CLIENT', 0):
            page = self.page(builds)
        self.assertEqual(['500', '500', '0'], self.cells(page.content.decode())[0])

    def test_a_robot_starts_no_search(self):
        page = self.page(self.builds(2), HTTP_USER_AGENT='Googlebot/2.1')
        self.assertEqual((200, []), (page.status_code, self.searched))
        self.assertNotContains(page, 'data-turns-url')
