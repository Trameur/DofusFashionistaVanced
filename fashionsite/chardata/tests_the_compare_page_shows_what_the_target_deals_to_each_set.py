# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""With a ?target= the compare page adds the damage that target deals to each set and the turns each side needs to take all of the other's HP, as the duel function and the turn search give them."""
from collections import namedtuple
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import SimpleTestCase, TestCase
from django.utils.html import escape

from chardata import duels, spells_view
from chardata.compare_fight import fight_note, fight_rows
from chardata.duels import NO_CHARACTERISTICS_NOTE, NO_SPELLS_NOTE, their_turn
from chardata.fight_turns import MORE, TURNS_NOTE
from chardata.models import Char
from chardata.solution import get_solution
from chardata.targets import _monster_index, read_target
from fashionistapulp.structure import set_current_game_version

Build = namedtuple('Build', 'id name')
FIRST, SECOND = Build(1, 'First-set'), Build(2, 'Second-set')


def a_turn(total, share=None, count=None, **more):
    return dict({'total': total, 'hp_share': share,
                 'turns': None if count is None else {'count': count, 'text': ''}}, **more)


def every_turn(client, url):
    """The last answer of compare_turns, asked until none is waiting as the page does."""
    for _request in range(20):
        answer = client.get(url, HTTP_USER_AGENT='Mozilla/5.0')
        if not answer.json().get('waiting'):
            break
    return answer


class TheFightRowTests(SimpleTestCase):

    def rows(self, first, second, turns=None, builds=(FIRST, SECOND)):
        return {row['key']: row for row in fight_rows(builds, turns or {}, {1: first, 2: second})}

    def test_less_damage_taken_and_fewer_turns_to_win_are_better_and_a_later_defeat_is(self):
        rows = self.rows(a_turn(900, 30, 4), a_turn(700, 20, 6), {1: 5, 2: 3})
        self.assertEqual({'text': '-200', 'better': True}, rows['taken']['diff'])
        self.assertEqual({'text': '-2', 'better': True}, rows['win']['diff'])
        self.assertEqual({'text': '2', 'better': True}, rows['lose']['diff'])
        worse = self.rows(a_turn(700, 20, 6), a_turn(900, 30, 4), {1: 3, 2: 5})
        self.assertEqual([False] * 3, [worse[key]['diff']['better'] for key in ('taken', 'win', 'lose')])

    def test_a_tie_is_neither_better_nor_worse(self):
        rows = self.rows(a_turn(700, 20, 6), a_turn(700, 20, 6), {1: 3, 2: 3})
        self.assertEqual([{'text': '0', 'better': None}] * 3, [row['diff'] for row in rows.values()])

    def test_a_count_past_the_cap_has_no_difference(self):
        row = self.rows(None, None, {1: 4, 2: MORE})['win']
        self.assertEqual(['4', '> 10'], [row['cells'][1]['text'], row['cells'][2]['text']])
        self.assertIsNone(row['diff'])

    def test_later_damage_stays_out_of_the_total(self):
        rows = self.rows(a_turn(900, 30, later=[{'damage': 40}, {'damage': 2}]),
                         a_turn(700, 20, later_total=55))
        self.assertEqual((900, ['30% of HP', '+42 on a later turn']),
                         (rows['taken']['cells'][1]['value'], rows['taken']['cells'][1]['details']))
        self.assertEqual(['20% of HP', '+55 on a later turn'], rows['taken']['cells'][2]['details'])

    def test_a_row_no_set_has_a_value_for_is_left_out(self):
        self.assertEqual(['win'], list(self.rows(a_turn(None), None, {1: 4, 2: 5})))
        self.assertEqual({}, self.rows(None, None))

    def test_one_unread_set_keeps_the_row_and_has_no_difference(self):
        row = self.rows(a_turn(900, 30, 4), None)['taken']
        self.assertIsNone(row['cells'][2])
        self.assertIsNone(row['diff'])

    def test_more_than_two_sets_have_no_difference(self):
        third = Build(3, 'Third-set')
        self.assertIsNone(self.rows(a_turn(9), a_turn(7), builds=(FIRST, SECOND, third))['taken']['diff'])

    def test_a_sentence_true_of_one_set_names_it_and_one_already_said_is_not_repeated(self):
        taken = {1: a_turn(9, kind='monster', notes=['Shared.', 'Said.']),
                 2: a_turn(7, kind='monster', notes=['Shared.', 'Said.'], not_counted=['Alone.'])}
        self.assertEqual('Shared. Second-set: Alone.', fight_note((FIRST, SECOND), [], taken, 'x Said. y'))

    def test_turn_counts_are_explained_only_when_shown(self):
        taken = {1: a_turn(9, kind='monster', notes=[]), 2: a_turn(7, kind='monster', notes=[])}
        damage = fight_rows((FIRST, SECOND), {}, taken)
        self.assertNotIn(str(TURNS_NOTE), fight_note((FIRST, SECOND), damage, taken))
        counted = fight_rows((FIRST, SECOND), {1: 2, 2: 2}, taken)
        self.assertIn(str(TURNS_NOTE), fight_note((FIRST, SECOND), counted, taken))


class TheComparePageFightTests(TestCase):

    def setUp(self):
        caches['fights'].clear()
        self.client.force_login(User.objects.create_user('owner', 'o@x.test', 'pw-42-solid'))
        self.client.defaults['HTTP_USER_AGENT'] = 'Mozilla/5.0'

    def tearDown(self):
        set_current_game_version('dofus3')

    def a_build(self, name, char_class, prefix=''):
        self.client.post(prefix + '/createproject/', {
            'project': name, 'charname': name, 'level': '150',
            'class': char_class, 'where_to_go': 'wizard', 'publish_choice': '1'})
        char = Char.objects.order_by('-id').first()
        self.client.get('%s/solution/%d/' % (prefix, char.id), follow=True)
        char.refresh_from_db()
        return char

    def two_builds(self, prefix=''):
        first = self.a_build('First-set', 'Iop', prefix)
        second = self.a_build('Second-set', 'Cra', prefix)
        return first, second, '%s/compare_sets/%d/%d/' % (prefix, first.id, second.id)

    def turns(self, url, query=''):
        """The answer the page asks for once it is shown."""
        return every_turn(self.client, url.replace('/compare_sets/', '/compare_turns/') + query)

    def a_monster(self, version):
        monster_id, _names, grades = _monster_index(version)[0][0]
        return 'm%d.%d' % (monster_id, grades[0][0])

    def duel(self, char, token, version='dofus3', request=None):
        set_current_game_version(version)
        return their_turn(char, get_solution(char), read_target(version, token, request=request)[0], version)

    def test_the_rows_are_the_duels_of_each_set_and_need_a_target(self):
        first, second, url = self.two_builds()
        plain = self.client.get(url)
        self.assertEqual(['defense'], [row['key'] for row in plain.context['fight_rows']])
        self.assertContains(plain, 'data-fight-row=', count=1)
        hitting = next('m%d.%d' % (monster_id, grade[0])
                       for monster_id, _names, grades in _monster_index('dofus3')[0]
                       for grade in grades[-1:]
                       if (self.duel(first, 'm%d.%d' % (monster_id, grade[0])) or {}).get('total'))
        page = self.client.get(url + '?target=' + hitting)
        for answer in (page, self.turns(url, '?target=' + hitting)):
            rows = {row['key']: row for row in answer.context['fight_rows']}
            for char in (first, second):
                turn = self.duel(char, hitting)
                self.assertEqual(turn['total'], rows['taken']['cells'][char.id]['value'])
                self.assertIn('%s%% of HP' % turn['hp_share'], rows['taken']['cells'][char.id]['details'])
        self.assertContains(page, 'data-fight-row="taken"', count=1)
        self.assertContains(page, escape('Damage taken from its best turn'))

    def test_a_build_target_deals_to_each_set_its_own_turn(self):
        first, second, url = self.two_builds()
        page = self.turns(url, '?target=b%d' % second.id)
        taken = {row['key']: row for row in page.context['fight_rows']}['taken']
        self.assertEqual({char.id: self.duel(char, 'b%d' % second.id, request=page.wsgi_request)['total']
                          for char in (first, second)},
                         {char_id: cell['value'] for char_id, cell in taken['cells'].items()})
        self.assertIn('Their turn uses no buffs and the default spell levels.', page.json()['note'])

    def test_the_turns_to_win_are_the_turn_searches_own_count_and_the_best_turn_stays_the_same(self):
        first, second, url = self.two_builds()
        counted = {}
        real = spells_view._best_combo

        def recorded(char, *args, **kwargs):
            combo = real(char, *args, **kwargs)
            counted[char.id] = (kwargs.get('count_turns'), combo and combo.get('turns_to_take'),
                                combo and combo['total'])
            return combo

        with mock.patch.object(spells_view, '_best_combo', recorded):
            page = self.client.get(url + '?target=' + self.a_monster('dofus3'))
            self.assertEqual({None}, {asked for asked, _turns, _total in counted.values()})
            shown = page.context['best_turn_by_char']
            page = self.turns(url, '?target=' + self.a_monster('dofus3'))
            win = [row for row in page.context['fight_rows'] if row['key'] == 'win']
            self.assertEqual({True}, {asked for asked, _turns, _total in counted.values()})
            self.assertEqual({char_id: total for char_id, (_asked, _turns, total) in counted.items()},
                             shown)
            expected = {char_id: None if turns is None else '> 10' if turns >= MORE else str(turns)
                        for char_id, (_asked, turns, _total) in counted.items()}
            self.assertEqual(expected, {char_id: cell and cell['text'] for char_id, cell in
                                        (win[0]['cells'] if win else dict.fromkeys(expected)).items()})
            counted.clear()
            self.client.get(url)
            self.assertEqual({None}, {asked for asked, _turns, _total in counted.values()})

    def test_one_set_that_cannot_be_read_shows_a_dash_and_the_page_still_answers(self):
        first, second, url = self.two_builds()
        real = duels.their_turn

        def failing(char, *args, **kwargs):
            if char.id == first.id:
                raise ValueError('unreadable')
            return real(char, *args, **kwargs)

        with mock.patch.object(duels, 'their_turn', failing), \
                self.assertLogs('chardata.compare_fight_search', 'ERROR'):
            page = self.turns(url, '?target=b%d' % second.id)
        self.assertEqual(200, page.status_code)
        taken = {row['key']: row for row in page.context['fight_rows']}['taken']
        self.assertIsNone(taken['cells'][first.id])
        self.assertIsNotNone(taken['cells'][second.id])

    def test_a_version_without_monster_spells_says_so_and_dofus_2_names_its_missing_characteristics(self):
        for version, note, other in (('touch', NO_SPELLS_NOTE, NO_CHARACTERISTICS_NOTE),
                                     ('retro', NO_SPELLS_NOTE, NO_CHARACTERISTICS_NOTE),
                                     ('dofus2', NO_CHARACTERISTICS_NOTE, NO_SPELLS_NOTE)):
            with self.subTest(version=version):
                _first, _second, url = self.two_builds('/' + version)
                page = self.client.get(url + '?target=' + self.a_monster(version))
                self.assertNotIn('taken', [row['key'] for row in page.context['fight_rows']])
                self.assertIn(str(note), page.context['fight_note'])
                self.assertNotIn(str(other), page.context['fight_note'])
