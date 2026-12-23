# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A turn search that reaches the limit all pages share ends with the best turn found by then, and each page says a better one may exist."""
import shutil
import tempfile
from unittest import mock

from django.core.cache import cache, caches
from django.test import SimpleTestCase, override_settings

from chardata import build_card_view, spell_combo, turn_limits
from chardata.compare_fight_search import FightSearches
from chardata.solution import get_solution
from chardata.spells_view import _best_combo, _best_defense
from chardata.tests_a_piece_its_build_cannot_wear_is_refused_at_every_door import _Build
from fashionistapulp.structure import set_current_game_version

NOTE = 'The search stopped at its time limit: a better turn may exist.'
SLOWEST, SLOW, QUICK = 2.0, 0.2, 0.0
BROWSER = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0'
VERSION = 'retro'


class ATurnTooLongToFindShowsTheBestOneFoundInTimeTests(_Build):

    def setUp(self):
        super().setUp()
        cache.clear()
        for name in ('best_turn', 'fights'):
            caches[name].clear()
            self.addCleanup(caches[name].clear)
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        slots = override_settings(SOLVER_SLOTS=3, SOLVER_SLOT_DIR=folder)
        slots.enable()
        self.addCleanup(slots.disable)
        self.char = self._char(VERSION)
        self.solution = get_solution(self.char)
        self.client.defaults['HTTP_USER_AGENT'] = BROWSER
        self.now, self.read = 0.0, SLOW
        clock = mock.patch.object(turn_limits, 'cpu_clock', self._clock)
        clock.start()
        self.addCleanup(clock.stop)

    def _clock(self):
        """Each reading of the clock takes time: the search runs into its limit after a few dozen steps."""
        self.now += self.read
        return self.now

    def _whole(self, panel):
        with mock.patch.object(turn_limits, 'cpu_clock', lambda: 0.0):
            whole = panel(self.char, self.solution, VERSION)
        caches['best_turn'].clear()
        return whole

    def _checked(self, turn, whole):
        self.assertEqual(NOTE, turn['unfinished_note'])
        self.assertEqual('', whole['unfinished_note'])
        self.assertTrue(turn['casts'])
        self.assertLessEqual(turn['ap_used'] - turn['ap_given_back'], turn['ap_available'])
        self.assertLessEqual(turn['total'], whole['total'])
        self.assertGreater(turn['total'], whole['total'] / 2)

    def test_the_answer_of_the_spells_page(self):
        whole = self._whole(_best_combo)
        answer = self.client.post('/retro/best_combo/%d/' % self.char.pk, {})
        self.assertEqual(200, answer.status_code)
        self._checked(answer.json()['best_combo'], whole)

    def test_the_defensive_turn(self):
        self.char.char_class = 'Eniripsa'
        whole = self._whole(_best_defense)
        self.read = SLOWEST
        with turn_limits.until(turn_limits.REQUEST_CPU_SECONDS):
            self._checked(_best_defense(self.char, self.solution, VERSION), whole)

    def test_the_build_page(self):
        page = self.client.get('/retro/solution/%d/' % self.char.pk, follow=True)
        self.assertEqual(200, page.status_code)
        self.assertGreater(page.context['best_turn'], 0)
        self.assertIn(NOTE, page.context['best_turn_note'])

    def test_the_build_card(self):
        drawing = build_card_view.build_card
        self.char.link_shared = True
        self.char.save()
        with mock.patch.object(drawing, 'card_facts', return_value=None) as facts, \
                mock.patch.object(drawing, 'store') as store, \
                mock.patch.object(drawing, 'render_bounded', side_effect=lambda facts, *size: facts() or b'png'):
            answer = self.client.get(build_card_view.card_urls(self.char, '', False)['large'])
        self.assertEqual(200, answer.status_code)
        self.assertGreater(facts.call_args.args[3], 0)
        self.assertTrue(facts.call_args.args[6])
        store.assert_called_once()
        self.assertEqual('987+', drawing._turn_text({'best_turn': 987, 'best_turn_at_least': True}))

    def test_the_compare_page(self):
        build = mock.Mock(id=self.char.pk, char=self.char, solution=self.solution)
        fights = FightSearches([build], VERSION)
        fights.run()
        self.assertEqual(NOTE, fights.of('turn')[self.char.pk]['unfinished_note'])
        self.assertGreater(fights.of('turn')[self.char.pk]['total'], 0)

    def test_a_search_within_the_limit_says_nothing(self):
        self.read = QUICK
        answer = self.client.post('/retro/best_combo/%d/' % self.char.pk, {})
        self.assertEqual('', answer.json()['best_combo']['unfinished_note'])


class ACutTurnStaysMarkedAndIsNeverUsedWithoutALimitTests(SimpleTestCase):

    def setUp(self):
        for name in ('best_turn', 'fights'):
            caches[name].clear()
            self.addCleanup(caches[name].clear)

    def test_a_search_without_a_limit_searches_again_and_keeps_the_whole_turn(self):
        cut, whole = turn_limits.UnfinishedTurn([('Pressure', 10)]), [('Pressure', 10), ('Wrath', 90)]
        for kept, found in (((10, cut), (100, whole)), ({'unfinished': True}, {'unfinished': False})):
            with self.subTest(kept=kept):
                key = 'a turn %s' % type(kept).__name__
                with turn_limits.until(turn_limits.REQUEST_CPU_SECONDS):
                    self.assertEqual(kept, turn_limits.kept_answer(key, lambda: kept, 60))
                    self.assertEqual(kept, turn_limits.kept_answer(key, self.fail, 60))
                self.assertEqual(found, turn_limits.kept_answer(key, lambda: found, 60))
                self.assertEqual(found, turn_limits.kept_answer(key, self.fail, 60))

    def test_a_turn_is_marked_when_only_one_of_its_two_searches_was_cut(self):
        primer = mock.Mock(limit=1, cost=1)
        primer.name = 'Primer'
        whole, cut = [('Hit', 50)], turn_limits.UnfinishedTurn([('Hit', 40)])
        for answers in (((50, whole), (40, cut)), ((40, cut), (50, whole)), ((40, cut), (30, whole))):
            with self.subTest(answers=answers), \
                    mock.patch.object(spell_combo, 'ap_primer', return_value=(primer, [], 13)), \
                    mock.patch.object(spell_combo, '_search_best_turn', side_effect=answers):
                total, order = spell_combo._primed_turn({}, [primer], 12, False, None, VERSION, False, 200, None, None)
                self.assertEqual(max(answer[0] for answer in answers), total)
                self.assertIsInstance(order, turn_limits.UnfinishedTurn)

    def test_a_stopped_search_only_climbs_back_to_its_first_cast(self):
        from chardata.tests_a_boost_on_a_later_cast_is_held_out_of_the_turn import _STATS
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version('dofus3')
        spells, ap = spell_combo.castable_spells('Xelor', 200, 'dofus3'), 12
        stats = dict(_STATS, ap=ap, str=300, int=300, cha=300, agi=300)
        for steps in (100, 300, 1000):
            read = []

            def checkpoint():
                read.append(1)
                return len(read) > steps

            with self.subTest(steps=steps), mock.patch.object(spell_combo, 'checkpoint', checkpoint):
                total, order = spell_combo._search_best_turn(stats, spells, ap, False, None, 'dofus3', False, 200, None, None)
                self.assertGreater(total, 0)
                self.assertTrue(order)
                self.assertLessEqual(len(read) - steps, 2 * ap)
