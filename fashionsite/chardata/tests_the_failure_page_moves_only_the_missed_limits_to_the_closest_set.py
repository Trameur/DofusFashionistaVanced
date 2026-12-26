# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""One click on the failure page moves the limits the closest set breaks to what it reaches, then searches."""
from unittest import mock

from bs4 import BeautifulSoup
from django.contrib.auth.models import User
from django.http import HttpResponse
from django.test import Client, TestCase

from chardata import closest_set, wakfu_build_options, wakfu_search
from chardata.lock_forbid import get_inclusions_dict
from chardata.min_stats import get_max_stats, get_min_stats, set_max_stats, set_min_stats
from chardata.models import Char, SolutionMemory
from chardata.tests_a_build_with_no_set_is_shown_its_closest_set import (
    ASKED_VITALITY, _BuildMixin, _Clock, _ElasticModel, _solver_available)
from chardata.wakfu_solution import CLOSEST, MEMORY
from chardata.wakfu_solution_for_tests import ResultPageCase, make_char, make_solution
from fashionistapulp.model import MAXIMUM_ABSOLUTE, MAXIMUM_TRUNCATE
from fashionistapulp.structure import get_structure

BUTTON = 'Lower these minimums and search again'
LIMITS_BUTTON = 'Adjust these limits and search again'


class _ModelWithMaximums(_ElasticModel):

    def add_elastic_maximums(self):
        return []


class _ClosestMixin(_BuildMixin):

    def failed(self, minimums, maximums=None):
        char = self.build(minimums)
        if maximums:
            set_max_stats(char, maximums)
        self.fail_again(char)
        return char

    def fail_again(self, char):
        model = _ModelWithMaximums(_Clock(), [(4, 'Optimal'), (3, 'Optimal')], [self.hat.id])
        self.solve_to_failure(char, model)
        self.assertEqual('found', self.entry(char)['state'])

    def rows(self, char):
        response = self.client.get('/infeasible/%d/' % char.pk)
        return {row['stat']: row for row in response.context['rows'] if not row.get('maximum')}

    def lower(self, char, client=None, mark=None, **fields):
        mark = mark or self.mark(char)
        with mock.patch('chardata.fashion_action.fashion',
                        return_value=HttpResponse('')) as searched:
            response = (client or self.client).post(
                '/searchagain/%d/' % char.pk, dict({'lower_minimums': mark}, **fields))
        char.refresh_from_db()
        return response, searched

    def mark(self, char):
        return next((button['value'] for button in self.buttons(char)), 'none')

    def buttons(self, char):
        page = BeautifulSoup(self.page(char), 'html.parser')
        return page.find_all('button', attrs={'name': 'lower_minimums'})


class OnlyTheMissedLimitsMoveTests(_ClosestMixin, TestCase):

    def test_a_missed_minimum_takes_what_the_set_reaches_and_a_met_one_stays(self):
        char = self.failed({'Vitality': ASKED_VITALITY, 'HP': 100, 'Range': None})
        before = get_min_stats(char)
        rows = self.rows(char)
        self.assertGreater(rows['Vitality']['reached'], 0)
        self.assertTrue(rows['HP']['met'])
        locks, weights = get_inclusions_dict(char), char.stats_weight
        _response, searched = self.lower(char, Vitality='7', min_vit='7')
        after = get_min_stats(char)
        self.assertEqual(rows['Vitality']['reached'], after['Vitality'])
        self.assertEqual({name: before[name] for name in before if name not in rows
                          or rows[name]['met']},
                         {name: after[name] for name in after if name not in rows
                          or rows[name]['met']})
        self.assertEqual((locks, weights), (get_inclusions_dict(char), char.stats_weight))
        self.assertEqual({'seed': 1}, searched.call_args.kwargs)

    def test_ap_and_percent_minimums_take_the_total_with_its_base_and_cap(self):
        structure = get_structure(self.version)
        fire = structure.get_stat_by_name('% Fire Resist').id
        self.hat = next(item for item in structure.get_unique_items_by_type_and_level('Hat', 200)
                        if dict(item.stats).get(fire, 0) > 0)
        char = self.failed({'AP': 12, '% Fire Resist': 50,
                            'adv_mins': {'Sum of all % Resists': 200}})
        rows = self.rows(char)
        self.assertGreaterEqual(rows['AP']['reached'], 7)
        self.lower(char)
        after = get_min_stats(char)
        self.assertEqual(rows['AP']['reached'], after['AP'])
        self.assertEqual(rows['% Fire Resist']['reached'], after['% Fire Resist'])
        self.assertEqual(rows['Sum of all % Resists']['reached'],
                         after['adv_mins']['Sum of all % Resists'])

    def test_a_minimum_the_set_reaches_nothing_of_is_removed(self):
        char = self.failed({'Trap Damage': 40})
        self.assertEqual(0, self.rows(char)['Trap Damage']['reached'])
        self.lower(char)
        self.assertNotIn('Trap Damage', get_min_stats(char))

    def test_a_passed_maximum_rises_and_a_kept_one_stays(self):
        char = self.failed({'Vitality': 1}, {
            'Vitality': {'value': 5, 'mode': MAXIMUM_ABSOLUTE},
            'Range': {'value': 6, 'mode': MAXIMUM_ABSOLUTE},
            'AP': {'value': 1, 'mode': MAXIMUM_TRUNCATE}})
        reached = self.rows(char)['Vitality']['reached']
        self.assertEqual([LIMITS_BUTTON], [one.get_text(strip=True) for one in self.buttons(char)])
        self.lower(char)
        self.assertEqual({'Vitality': {'value': reached, 'mode': MAXIMUM_ABSOLUTE},
                          'Range': {'value': 6, 'mode': MAXIMUM_ABSOLUTE},
                          'AP': {'value': 1, 'mode': MAXIMUM_TRUNCATE}}, get_max_stats(char))
        self.assertEqual(1, get_min_stats(char)['Vitality'])


class ALimitIsRoundedToTheSideTheSetKeepsTests(_BuildMixin, TestCase):

    def limits(self, minimums, totals, maximums=None):
        char = self.build(minimums)
        if maximums:
            set_max_stats(char, maximums)
        whole = dict.fromkeys(('vit', 'wis', 'ap', 'mp', 'hp', 'agi'), 0)
        solution = mock.Mock(**{'get_stats_total.return_value': dict(whole, **totals)})
        rows = [row for row in closest_set.minimum_rows(char, solution)
                if row['stat'] in minimums] + closest_set.maximum_rows(char, solution)
        return closest_set.limits_within_reach(char, rows)

    def test_a_minimum_goes_down_and_a_maximum_goes_up(self):
        limits = self.limits({'Vitality': 100}, {'vit': 80.7, 'wis': 20.2},
                             {'Wisdom': {'value': 10, 'mode': MAXIMUM_ABSOLUTE}})
        self.assertEqual(80, limits['Vitality'])
        self.assertEqual(21, limits['maximums']['Wisdom']['value'])

    def test_a_minimum_already_below_zero_keeps_a_number(self):
        self.assertEqual(-20, self.limits({'Wisdom': -5}, {'wis': -20})['Wisdom'])
        self.assertNotIn('Wisdom', self.limits({'Wisdom': 5}, {'wis': -20}))

    def test_a_minimum_the_table_does_not_read_leaves_no_offer(self):
        self.assertIsNone(self.limits({'Vitality': 100, 'Wisdom': 9.5}, {'vit': 80}))


class TheButtonIsOfferedOnlyWhenALimitIsMissedTests(_ClosestMixin, TestCase):

    def test_it_is_the_main_action_and_the_set_can_still_be_kept(self):
        char = self.failed(None)
        self.assertEqual([BUTTON], [one.get_text(strip=True) for one in self.buttons(char)])
        self.assertIn('fm-btn-pri', self.buttons(char)[0]['class'])
        self.assertEqual('/searchagain/%d/' % char.pk, self.buttons(char)[0].find_parent('form')['action'])
        self.assertIn('/keepclosest/', self.page(char))
        self.assertIn('Baisser ces minimums et relancer la recherche', self.page(char, 'fr'))

    def test_showing_the_page_saves_nothing(self):
        char = self.failed(None)
        before = bytes(char.minimum_stats)
        self.page(char)
        char.refresh_from_db()
        self.assertEqual(before, bytes(char.minimum_stats))

    def test_a_set_meeting_everything_and_a_page_without_a_set_have_none(self):
        char = self.failed(dict(dict.fromkeys(get_min_stats(self.build())), Vitality=1))
        self.assertIn('This set meets every minimum', self.page(char))
        self.assertEqual([], self.buttons(char))
        self.assertEqual([], self.buttons(self.build()))


class ARefusedClickChangesNothingTests(_ClosestMixin, TestCase):

    def assert_refused(self, char, client=None, mark=None):
        char.refresh_from_db()
        before = bytes(char.minimum_stats)
        response, searched = self.lower(char, client, mark or self.mark(char))
        searched.assert_not_called()
        self.assertEqual(before, bytes(char.minimum_stats))
        return response

    def test_a_stranger_a_guest_and_a_forged_form_are_refused(self):
        char = self.failed(None)
        stranger = Client()
        stranger.force_login(User.objects.create_user('stranger', 's@test.local', 'pw-42-solid'))
        self.assertEqual(403, self.assert_refused(char, stranger).status_code)
        self.assertEqual(403, self.assert_refused(char, Client()).status_code)
        forged = Client(enforce_csrf_checks=True)
        forged.force_login(self.owner)
        self.assertEqual(403, self.assert_refused(char, forged).status_code)

    def test_a_get_is_refused(self):
        char = self.failed(None)
        before = bytes(char.minimum_stats)
        self.assertEqual(405, self.client.get('/searchagain/%d/?lower_minimums=1' % char.pk).status_code)
        char.refresh_from_db()
        self.assertEqual(before, bytes(char.minimum_stats))

    def test_a_closest_set_of_other_settings_is_no_longer_available(self):
        char = self.failed(None)
        mark = self.mark(char)
        set_max_stats(char, {'Range': {'value': 3, 'mode': MAXIMUM_ABSOLUTE}})
        self.assertEqual('/infeasible/%d/?gone=1' % char.pk, self.assert_refused(char, mark=mark).url)

    def test_a_page_drawn_before_another_failed_search_changes_nothing(self):
        char = self.failed({'Vitality': ASKED_VITALITY})
        mark = self.mark(char)
        set_min_stats(char, {'Vitality': ASKED_VITALITY, 'HP': 100})
        self.fail_again(char)
        self.assertNotEqual(mark, self.mark(char))
        for posted in (mark, '1'):
            with self.subTest(posted=posted):
                self.assertEqual('/infeasible/%d/?gone=1' % char.pk,
                                 self.assert_refused(char, mark=posted).url)
        self.assertEqual(1, self.lower(char)[1].call_count)

    def test_a_second_click_changes_nothing_more(self):
        char = self.failed(None)
        mark = self.mark(char)
        self.lower(char)
        self.assertEqual('/infeasible/%d/?gone=1' % char.pk, self.assert_refused(char, mark=mark).url)

    def test_the_click_waits_for_the_edit_before_it(self):
        char = self.failed(None)
        mark = self.mark(char)
        rows = type(char).objects
        lock = rows.select_for_update

        def meanwhile():
            set_max_stats(char, {'Range': {'value': 3, 'mode': MAXIMUM_ABSOLUTE}})
            return lock()

        with mock.patch.object(rows, 'select_for_update', side_effect=meanwhile):
            response, searched = self.lower(char, mark=mark)
        searched.assert_not_called()
        self.assertIn('gone=1', response.url)
        self.assertEqual(ASKED_VITALITY, get_min_stats(char)['Vitality'])


class _TheNextSearchFindsASet(_BuildMixin):
    """Every way of counting a minimum asked at once, out of reach."""
    MINIMUMS = {'HP': 99999, 'AP': 12, 'Dodge': 999, 'AP Reduction': 999, 'Initiative': 99999,
                'Prospecting': 9999, '% Fire Resist': 50, 'Critical Hits': 500,
                'adv_mins': {'Sum of all % Resists': 250, 'Power + Strength': 9999}}
    MAXIMUMS = {'Dodge': {'value': -500, 'mode': MAXIMUM_ABSOLUTE},
                'Wisdom': {'value': 1, 'mode': MAXIMUM_ABSOLUTE}}

    def test_a_set_is_found_after_the_click(self):
        if not _solver_available():
            self.skipTest('no pulp solver available')
        char = self.build(self.MINIMUMS)
        set_max_stats(char, self.MAXIMUMS)
        prefix = '' if self.version == 'dofus3' else '/' + self.version
        self.assertIn('/infeasible/', self.client.get('%s/fashion/%d/' % (prefix, char.pk)).url)
        page = self.client.get('%s/infeasible/%d/' % (prefix, char.pk))
        self.assertTrue(page.context['lower_mark'])
        response = self.client.post('%s/searchagain/%d/' % (prefix, char.pk),
                                    {'lower_minimums': page.context['lower_mark']})
        self.assertIn('/solution/%d/' % char.pk, response.url)


class Dofus3FindsASetAfterTheClickTests(_TheNextSearchFindsASet, TestCase):
    pass


class RetroFindsASetAfterTheClickTests(_TheNextSearchFindsASet, TestCase):
    version = 'retro'


class TouchFindsASetAfterTheClickTests(_TheNextSearchFindsASet, TestCase):
    version = 'touch'


class TheWakfuClosestSetLowersItsMinimumsTests(ResultPageCase):

    def failed(self, shortfalls=(('ap', 16, 11), ('range', 4, 0))):
        self.char = make_char(self.owner, minimums={'ap': 16, 'mp': 3, 'range': 4},
                              proposed=('ap', 'mp'))
        with self.solving(wakfu_search.NoSet(wakfu_search.INFEASIBLE)):
            self.client.get(self.path('fashion'))
        self.hold(shortfalls)

    def hold(self, shortfalls):
        key = wakfu_search.closest_key(wakfu_search.Search(self.char).key, self.choices())
        MEMORY.keep_better(key, make_solution(self.char, origin=CLOSEST, shortfalls=shortfalls),
                           CLOSEST)

    def mark(self):
        page = BeautifulSoup(self.text(self.path('infeasible')), 'html.parser')
        return next((button['value'] for button in
                     page.find_all('button', attrs={'name': 'lower_minimums'})), 'none')

    def lower(self, client=None, mark=None):
        mark = mark or self.mark()
        with mock.patch('chardata.wakfu_solution_view.fashion',
                        return_value=HttpResponse('')) as searched:
            (client or self.client).post(self.path('searchagain'), {'lower_minimums': mark})
        self.char.refresh_from_db()
        return searched.call_count

    def test_only_the_missed_minimums_move_and_a_second_click_does_nothing(self):
        self.failed()
        self.assertIn(BUTTON, self.text(self.path('infeasible')))
        mark = self.mark()
        self.assertEqual(1, self.lower(mark=mark))
        self.assertEqual({'ap': 11, 'mp': 3}, self.choices().minimums)
        self.assertEqual(('mp',), tuple(self.choices().proposed))
        self.assertEqual(0, self.lower(mark=mark))
        self.assertEqual({'ap': 11, 'mp': 3}, self.choices().minimums)

    def test_a_stranger_and_an_outdated_set_change_nothing(self):
        self.failed()
        mark = self.mark()
        stranger = Client()
        stranger.force_login(User.objects.create_user('stranger', password='x'))
        self.assertEqual(0, self.lower(stranger, mark))
        self.assertEqual(16, self.choices().minimums['ap'])
        wakfu_build_options.change(self.char, minimums={'ap': 15})
        self.assertEqual(0, self.lower(mark=mark))
        self.assertEqual({'ap': 15}, self.choices().minimums)

    def test_the_click_waits_for_the_edit_before_it(self):
        self.failed()
        mark = self.mark()
        lock = Char.objects.select_for_update
        edits = [{'ap': 15}]

        def meanwhile():
            if edits:
                wakfu_build_options.change(self.char, minimums=edits.pop())
            return lock()

        with mock.patch.object(Char.objects, 'select_for_update', side_effect=meanwhile):
            self.assertEqual(0, self.lower(mark=mark))
        self.assertEqual({'ap': 15}, self.choices().minimums)

    def test_a_page_drawn_with_another_closest_set_changes_nothing(self):
        self.failed()
        mark = self.mark()
        SolutionMemory.objects.all().delete()
        self.hold((('ap', 16, 12),))
        self.assertNotEqual(mark, self.mark())
        for posted in (mark, '1'):
            with self.subTest(posted=posted):
                self.assertEqual(0, self.lower(mark=posted))
        self.assertEqual({'ap': 16, 'mp': 3, 'range': 4}, self.choices().minimums)
        self.assertEqual(1, self.lower())
        self.assertEqual({'ap': 12, 'mp': 3, 'range': 4}, self.choices().minimums)

    def test_a_closest_set_missing_nothing_has_no_button(self):
        self.failed(())
        page = self.text(self.path('infeasible'))
        self.assertIn('Keep this set', page)
        self.assertNotIn(BUTTON, page)
