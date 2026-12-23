# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The compare page is served without the turn counts, the build target's turns and the defensive turns: blanks hold their rows, compare_turns gives them to whoever may see the page, and the defensive row is the spells page's own total."""
import re
from unittest import mock

from django.contrib.auth.models import User
from django.contrib.staticfiles.finders import find
from django.core.cache import caches
from django.test import Client, SimpleTestCase, TestCase

from chardata import compare_sets_view, duels
from chardata.compare_fight import STATE_NOTE, fight_note, fight_rows
from chardata.defense_turn import defense_rows, has_shields, may_assume_states
from chardata.solution import get_solution
from chardata.spells_view import _best_defense
from chardata.targets import TARGET_VERSIONS, _monster_index
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix
from chardata.tests_the_compare_page_shows_what_the_target_deals_to_each_set import FIRST, SECOND, every_turn
from fashionistapulp.structure import set_current_game_version

BROWSER = {'HTTP_USER_AGENT': 'Mozilla/5.0'}


def _panel(total, **more):
    return dict({'total': total, 'has_shields': True, 'steals_apart': False, 'assumes_states': False,
                 'waiting': False}, **more)


class TheDefensiveRowTests(SimpleTestCase):

    def test_more_restored_is_better_and_a_set_without_a_panel_has_a_dash(self):
        row, = fight_rows((FIRST, SECOND), {}, {}, {1: _panel(400), 2: _panel(900)})
        self.assertEqual({'text': '500', 'better': True}, row['diff'])
        row, = fight_rows((FIRST, SECOND), {}, {}, {1: _panel(400), 2: None})
        self.assertEqual((None, None), (row['cells'][2], row['diff']))
        self.assertEqual([], fight_rows((FIRST, SECOND), {}, {}, {1: None, 2: None}))

    def test_a_blank_row_holds_its_place_whatever_the_values(self):
        row, = fight_rows((FIRST, SECOND), {}, {}, {}, waiting=('win',))
        self.assertEqual(('win', True, None), (row['key'], row['waiting'], row['diff']))
        self.assertEqual({'...'}, {cell['text'] for cell in row['cells'].values()})

    def test_a_blank_damage_row_keeps_the_lines_its_answer_may_bring(self):
        for later, lines in ((True, 2), (False, 1)):
            row, = fight_rows((FIRST, SECOND), {}, {}, {}, waiting=('taken',), later=later)
            self.assertEqual({lines}, {len(cell['details']) for cell in row['cells'].values()})

    def test_the_lines_of_a_blank_are_never_seen(self):
        with open(find('chardata/compare.css'), encoding='utf-8') as sheet:
            rules = sheet.read()
        self.assertRegex(rules, r'\.compare-fight-row \[data-waiting\] \.compare-best-turn-later \{\s*visibility: hidden;')
        self.assertRegex(rules, r'\.compare-note-room \{\s*visibility: hidden;')

    def test_the_note_names_shields_only_where_the_game_has_them(self):
        shielded = fight_note((FIRST, SECOND), [], {}, defended={1: _panel(4), 2: None})
        self.assertIn('shield points', shielded)
        self.assertNotIn('Life steal', shielded)
        bare = fight_note((FIRST, SECOND), [], {}, defended={1: _panel(4, has_shields=False), 2: _panel(4, steals_apart=True)})
        self.assertNotIn('shield points', bare)
        self.assertIn('Life steal is not counted', bare)

    def test_what_the_defensive_turns_leave_out_is_said_after_them_and_only_once(self):
        left_out = 'Special effects are not counted here: Hat, Cloak.'
        panels = {1: _panel(4), 2: None}
        note = fight_note((FIRST, SECOND), [], {}, defended=panels, left_out=left_out)
        self.assertIn('gives itself in one turn. %s Heals count' % left_out, note)
        self.assertNotIn(left_out, fight_note((FIRST, SECOND), [], {}, 'Cap. ' + left_out, panels, left_out))
        self.assertIn(left_out, fight_note((FIRST, SECOND), [], {}, 'Special effects are not counted here: Hat.',
                                           panels, left_out))


class TheLaterAnswerTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('owner', 'o@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'
        caches['best_turn'].clear()
        caches['fights'].clear()

    def _pair(self, version='dofus3'):
        set_current_game_version(version)
        return [_make_build(self.owner, version, name, char_class) for name, char_class in (('A', 'Iop'), ('B', 'Eniripsa'))]

    def _url(self, version, pair, page='compare_sets'):
        return '%s/%s/%s/' % (_prefix(version), page, '/'.join(str(build.pk) for build in pair))

    def test_the_page_starts_none_of_the_searches_and_asks_for_them_once(self):
        pair = self._pair()
        refused = mock.Mock(side_effect=AssertionError('searched while the page was made'))
        with mock.patch.object(duels, 'their_turn', refused), \
                mock.patch('chardata.defense_turn.best_defensive_turn', refused), \
                mock.patch('chardata.spells_view._turns_to_take', refused):
            page = self.client.get(self._url('dofus3', pair) + '?target=b%d' % pair[0].pk)
        self.assertEqual(200, page.status_code)
        self.assertEqual(['taken', 'win', 'lose', 'defense'], [row['key'] for row in page.context['fight_rows'] if row['waiting']])
        self.assertContains(page, 'aria-busy="true"', count=4)
        self.assertContains(page, 'data-turns-url="%s?target=b%d"' % (self._url('dofus3', pair, 'compare_turns'), pair[0].pk), count=1)

    def test_a_page_whose_defensive_turns_are_known_asks_nothing(self):
        pair = self._pair()
        every_turn(self.client, self._url('dofus3', pair, 'compare_turns'))
        page = self.client.get(self._url('dofus3', pair))
        self.assertNotContains(page, 'data-turns-url')
        self.assertNotContains(page, 'compare_turns.js')
        self.assertNotContains(page, 'aria-busy="true"')

    def test_the_defensive_row_is_the_spells_pages_total_in_every_version(self):
        for version in TARGET_VERSIONS:
            with self.subTest(version=version):
                pair = self._pair(version)
                answer = every_turn(self.client, self._url(version, pair, 'compare_turns'))
                row, = answer.context['fight_rows']
                set_current_game_version(version)
                expected = {build.pk: _best_defense(build, get_solution(build), version)['total'] for build in pair}
                self.assertEqual(expected, {pk: cell['value'] for pk, cell in row['cells'].items()})
                self.assertGreater(expected[pair[1].pk], 0)
                self.assertEqual(has_shields(version), 'shield points' in answer.json()['note'])

    def test_the_note_of_the_page_already_says_what_the_answer_will(self):
        pair = self._pair()
        url = '?target=b%d' % pair[0].pk
        note = self.client.get(self._url('dofus3', pair) + url).context['fight_note']
        self.assertEqual(every_turn(self.client, self._url('dofus3', pair, 'compare_turns') + url).json()['note'], note)

    def test_a_class_whose_defence_needs_a_state_keeps_the_room_of_the_sentence_that_tells_it(self):
        for version in TARGET_VERSIONS:
            casters, others = [], []
            for char_class in defense_rows(version):
                (casters if may_assume_states(char_class, 200, version) else others).append(char_class)
            self.assertTrue(others)
            for char_class, kept in [(name, True) for name in casters[:1]] + [(others[0], False)]:
                with self.subTest(version=version, char_class=char_class):
                    set_current_game_version(version)
                    pair = [_make_build(self.owner, version, name, char_class) for name in 'AB']
                    with mock.patch('chardata.compare_fight_search.FightSearches._search', return_value=None):
                        page = self.client.get(self._url(version, pair))
                    self.assertEqual(kept, 'compare-note-room' in page.content.decode('utf-8'))
                    self.assertNotIn(str(STATE_NOTE), page.context['fight_note'])

    def test_every_blank_of_the_page_is_answered_under_the_same_label_and_order(self):
        for version in TARGET_VERSIONS:
            pair = self._pair(version)
            monster_id, _names, grades = _monster_index(version)[0][0]
            monster = ['m%d.%d' % (monster_id, grades[-1][0])] if version in ('dofus3', 'touch') else []
            for token in ['b%d' % pair[0].pk] + monster:
                with self.subTest(version=version, target=token):
                    page = self.client.get(self._url(version, pair) + '?target=' + token)
                    answer = every_turn(self.client, self._url(version, pair, 'compare_turns') + '?target=' + token)
                    shown = [(row['key'], row['label']) for row in page.context['fight_rows']]
                    given = [(row['key'], row['label']) for row in answer.context['fight_rows']]
                    self.assertEqual([row for row in shown if row in given], given)
                    self.assertNotIn('aria-busy', answer.json()['rows'])
                    self.assertEqual(len(given) + 1, len(re.findall('<tr ', answer.json()['rows'])))

    def test_it_answers_only_who_may_see_the_comparison(self):
        pair = self._pair()
        url = self._url('dofus3', pair, 'compare_turns')
        self.assertEqual(404, Client(**BROWSER).get(url).status_code)
        self.assertEqual(404, self.client.get('/touch' + url, **BROWSER).status_code)
        self.assertEqual(404, self.client.get('/compare_turns/' + '1/' * 5, **BROWSER).status_code)
        self.assertEqual(405, self.client.post(url, **BROWSER).status_code)
        self.assertIn('no-store', self.client.get(url, **BROWSER)['Cache-Control'])

    def test_a_robot_starts_no_search(self):
        pair = self._pair()
        with mock.patch.object(compare_sets_view, 'FightSearches') as search:
            answer = self.client.get(self._url('dofus3', pair, 'compare_turns'), HTTP_USER_AGENT='Googlebot/2.1')
        self.assertEqual({'rows': '', 'best_note': '', 'note': '', 'waiting': False}, answer.json())
        search.assert_not_called()

    def test_a_target_that_does_not_read_still_gives_the_defensive_row(self):
        pair = self._pair()
        answer = every_turn(self.client, self._url('dofus3', pair, 'compare_turns') + '?target=nope')
        self.assertEqual(['defense'], [row['key'] for row in answer.context['fight_rows']])
