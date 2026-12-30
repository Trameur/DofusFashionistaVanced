# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The monster a search aims at: what the setup form stores, what the build page says of its fight, and who keeps it."""
import json
import pickle
import re
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata import aim_choice, fashion_action, long_search
from chardata.aim_choice import aim_offered, aim_report, aim_state
from chardata.char_blobs import read_char_blob
from chardata.encoded_char_id import encode_char_id
from chardata.fight_value import AIM_OPTION, Fight, read_aim, read_fight
from chardata.models import Char
from chardata.options import set_setup_choices
from chardata.presets import WEIGHTS_ONLY_OPTION
from chardata.solution import get_solution
from chardata.solution_memory import DatabaseSolutionMemory
from chardata.tests_a_search_aims_at_one_monster_grade import _ABuild
from fashionistapulp.model import SOLVER_RULES_REVISION
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure

KEPT = 'This set fights this monster better than the one the usual search finds.'
PLAIN = 'No better set was found against this monster: this is the one the usual search finds.'
TIME = 'Time ran out before the searches against this monster ended, so a better set may exist.'
AIMED_LINE = 'This set was chosen for how it fights one monster.'
PROVEN_LINE = 'Proven optimum.'
FINISHED_LINE = 'The search finished'
NOTE = re.compile(r'class="?[^">]*solution-aim')


class _AnAimedBuild(_ABuild):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.request.user)
        self.token, self.other = self.tokens(2)[:2]

    def stored(self, char=None):
        char = Char.objects.get(pk=(char or self.char).pk)
        return read_char_blob(char.options, {}, 'options', char).get(AIM_OPTION)

    def aim_and_save(self, token):
        self.aim_at(token)
        self.char.save()

    def wear(self, kept=0, finished=True, proven=True, other=None, aim=True, **lost):
        """Stores a one hat set whose search kept the fight of index kept; other holds what the other set fights like."""
        hat = next(item.id for item in get_structure('dofus3').get_unique_items_by_type_and_level('Hat', 50)
                   if not item.removed)
        result = ModelResultMinimal({'hat': hat}, {
            'options': {'ap_exo': False, 'mp_exo': False}, 'origin': 'generated', 'char_level': 60,
            'base_stats_by_attr': {}, 'locked_equips': {}}, {})
        result.proven, result.solve_seconds = proven, 4.0
        result.candidate_pool, result.data_version = {'hat': 12}, fashion_action.current_data_version('dofus3')
        result.settings_key = fashion_action.settings_key(self.char)
        result.rules = SOLVER_RULES_REVISION
        self.char.minimal_solution = pickle.dumps(result)
        self.char.save()
        if not aim:
            return None
        shown = read_fight(self.char, get_solution(self.char), read_aim(self.char)[0])._asdict()
        fights = [shown, dict(shown, **(other or {}))] if not kept else [dict(shown, **(other or {})), shown]
        result.aim = {'target': self.token, 'kept': kept, 'solves': 2, 'finished': finished, 'proven': False,
                      'trade': {'hp': 0, 'taken': 0}, 'fights': fights, 'other_seconds': 7.5}
        if kept:
            result.proven = None
        self.char.minimal_solution = pickle.dumps(result)
        self.char.save()
        return shown

    def page(self, client=None, url=None):
        answer = (client or self.client).get(url or '/solution/%d/' % self.char.pk)
        self.assertEqual(200, answer.status_code)
        return answer


class TheSetupFormStoresTheMonsterTests(_AnAimedBuild):

    def post(self, **fields):
        form = {'charname': 'Aimer', 'project': 'aimed', 'level': '60', 'class': 'Iop', 'check_str': 'on',
                'priority': 'balanced'}
        return self.client.post('/saveproject/%d/' % self.char.pk, dict(form, **fields))

    def test_a_monster_grade_is_stored_with_its_version_and_given_back_by_name(self):
        state = self.post(aim=self.token).json()['aim']
        self.assertEqual({'version': 'dofus3', 'target': self.token}, self.stored())
        self.assertEqual((self.token, '', ''), (state['target'], state['refusal'], state['note']))
        self.assertTrue(state['label'].endswith(', grade %s' % self.token.split('.')[1]))

    def test_an_empty_field_removes_the_monster_and_a_missing_one_leaves_it(self):
        self.post(aim=self.token)
        self.post()
        self.assertEqual(self.token, self.stored()['target'])
        self.assertEqual('', self.post(aim='').json()['aim']['target'])
        self.assertIsNone(self.stored())

    def test_anything_but_a_monster_of_the_version_changes_nothing_and_is_never_echoed(self):
        self.post(aim=self.token)
        for posted in ('<b>raw</b>', 'm999999999.1', self.token.split('.')[0] + '.99', 'b%d' % self.char.pk,
                       'c0.0.0.0.0_0.0.0.0.0_0_0_0_m', self.token + '"x'):
            answer = self.post(aim=posted)
            with self.subTest(posted=posted):
                self.assertEqual(200, answer.status_code)
                self.assertNotIn(posted, json.dumps(answer.json()['aim'], ensure_ascii=False))
                self.assertEqual({'version': 'dofus3', 'target': self.token}, self.stored())

    def test_nobody_else_can_aim_the_build(self):
        self.client.force_login(User.objects.create_user('passer', 'passer@test.local', 'pw-passer-1'))
        self.assertNotEqual(200, self.post(aim=self.token).status_code)
        self.assertIsNone(self.stored())

    def test_a_new_build_starts_with_the_monster_chosen_on_its_page(self):
        with mock.patch.object(fashion_action, '_fashion'):
            self.client.post('/createproject/', {'charname': 'Fresh', 'project': 'fresh', 'level': '60', 'class': 'Iop',
                                                 'check_str': 'on', 'priority': 'balanced', 'aim': self.token,
                                                 'byhand': 'x'})
        fresh = Char.objects.exclude(pk=self.char.pk).get()
        self.assertEqual({'version': 'dofus3', 'target': self.token}, self.stored(fresh))


class AnIgnoredMonsterSaysWhyTests(_AnAimedBuild):

    def test_each_refusal_has_its_sentence(self):
        self.aim_at(self.token)
        self.assertEqual('', aim_state(self.char)['note'])
        with mock.patch('chardata.fight_value.read_attacker', return_value=None):
            self.assertIn('do not give all its characteristics', aim_state(self.char)['note'])
        set_setup_choices(self.char, {WEIGHTS_ONLY_OPTION: True})
        self.assertIn("does not count its best turn's damage", aim_state(self.char)['note'])
        for token, version in (('m999999999.1', 'dofus3'), (self.token, 'beta'), ('nonsense', 'dofus3')):
            self.aim_at(token, version)
            with self.subTest(token=token, version=version):
                self.assertIn('not in this version of the game', aim_state(self.char)['note'])

    def test_the_build_page_tells_its_owner_and_nobody_else(self):
        self.aim_at(self.token)
        self.wear()
        set_setup_choices(self.char, {WEIGHTS_ONLY_OPTION: True})
        self.char.link_shared = True
        self.char.save()
        self.assertContains(self.page(), 'This monster is ignored')
        shared = '/s/%s/%s/' % (self.char.char_name, encode_char_id(self.char.pk))
        self.assertNotContains(self.page(self.client_class(), shared), 'This monster is ignored')


class VersionsWithoutTheFeatureShowNothingTests(_AnAimedBuild):

    def test_only_dofus_3_and_its_beta_offer_the_choice(self):
        self.assertEqual({'dofus3': True, 'beta': True, 'dofus2': False, 'touch': False, 'retro': False},
                         {version: aim_offered(version) for version in ('dofus3', 'beta', 'dofus2', 'touch', 'retro')})
        for prefix, shown in (('', True), ('/beta', True), ('/dofus2', False), ('/touch', False), ('/retro', False)):
            body = self.client.get(prefix + '/setup/').content.decode('utf-8')
            with self.subTest(prefix=prefix):
                self.assertEqual(shown, 'id="aim-target"' in body)
                self.assertEqual(shown, 'compare_target.js' in body)

    def test_a_build_of_another_version_stores_no_monster(self):
        for version in ('dofus2', 'touch', 'retro'):
            self.char.game_version = version
            aim_choice.store_posted_aim(self.char, {'aim': self.token})
            with self.subTest(version=version):
                self.assertNotIn(AIM_OPTION, read_char_blob(self.char.options, {}, 'options', self.char))
                self.assertEqual('', aim_state(self.char)['note'])


class TheBuildPageReportsTheFightTests(_AnAimedBuild):

    def setUp(self):
        super().setUp()
        self.aim_and_save(self.token)

    def test_an_aimed_set_shows_its_gain_and_its_losses_against_the_usual_one(self):
        shown = self.wear(kept=1, other={'dealt': 10, 'dealt_shown': 10, 'hp': 900000, 'range': 9})
        answer = self.page()
        lines = {line['name']: line for line in answer.context['aimed_fight']['lines']}
        self.assertEqual((10, shown['dealt'], 'better'), tuple(
            lines['Your best turn on it'][key] for key in ('plain', 'kept', 'verdict')))
        self.assertEqual('worse', lines['Share of your HP its strongest turn takes']['verdict'])
        self.assertEqual((shown['hp'] - 900000, 'worse'), (lines['HP']['gain'], lines['HP']['verdict']))
        self.assertEqual(shown['range'] - 9, lines['Range']['gain'])
        self.assertContains(answer, KEPT)
        self.assertNotContains(answer, TIME)
        self.assertContains(answer, '?target=%s"' % self.token)

    def test_hp_and_range_are_left_out_when_nothing_was_lost(self):
        self.wear(kept=1, other={'dealt': 10})
        answer = self.page()
        self.assertEqual(2, len(answer.context['aimed_fight']['lines']))
        self.assertRegex(answer.content.decode(), NOTE)

    def test_the_plain_set_kept_says_no_better_one_was_found(self):
        self.wear(kept=0, other={'dealt': 10})
        answer = self.page()
        self.assertContains(answer, PLAIN)
        self.assertNotContains(answer, KEPT)
        self.assertNotContains(answer, 'Usual search')

    def test_an_unfinished_search_says_the_time_ran_out_whichever_set_is_kept(self):
        for kept in (0, 1):
            self.wear(kept=kept, finished=False, other={'dealt': 10})
            with self.subTest(kept=kept):
                self.assertContains(self.page(), TIME)

    def test_another_monster_or_none_hides_the_block(self):
        self.wear(kept=1, other={'dealt': 10})
        for token in (self.other, None):
            self.aim_and_save(token)
            with self.subTest(token=token):
                answer = self.page()
                self.assertIsNone(answer.context['aimed_fight'])
                self.assertNotRegex(answer.content.decode(), NOTE)

    def test_a_fight_the_set_no_longer_fights_is_not_reported(self):
        self.wear(kept=1, other={'dealt': 10})
        minimal, solution = read_char_blob(self.char.minimal_solution, None, 'm', self.char), get_solution(self.char)
        self.assertIsNotNone(aim_report(self.char, minimal, solution))
        with mock.patch.object(aim_choice, 'read_fight', return_value=Fight(1, 1, 1, 1)):
            self.assertIsNone(aim_report(self.char, minimal, solution))

    def test_the_solve_time_counts_every_solve(self):
        self.wear(kept=1, other={'dealt': 10})
        self.assertEqual(11.5, self.page().context['solver_seconds'])


class TheBlockGivesTheFiguresOfTheSpellsPageTests(_AnAimedBuild):

    WORN = {'permedam': 30, 'perrandam': 20, 'respermee': 25, 'resperran': 15}

    def setUp(self):
        super().setUp()
        self.aim_and_save(self.token)
        self.wear()
        kind = type(get_solution(self.char))
        plain = kind.get_stats_total
        patched = mock.patch.object(kind, 'get_stats_total', lambda one: dict(plain(one), **self.WORN))
        patched.start()
        self.addCleanup(patched.stop)

    def at(self, reach):
        set_setup_choices(self.char, {'turn_reach': reach})
        self.char.save()

    def block(self):
        lines = {line['name']: line for line in self.page().context['aimed_fight']['lines']}
        return [lines[name] for name in ('Your best turn on it', 'Share of your HP its strongest turn takes')]

    def test_a_turn_at_one_reach_reads_the_same_on_both_pages(self):
        priced = {}
        for reach in ('mixed', 'melee', 'ranged'):
            self.at(reach)
            fight = self.wear()
            answer = self.client.post('/best_combo/%d/' % self.char.pk, {'target': self.token}).json()
            with self.subTest(reach=reach):
                self.assertEqual([answer['best_combo']['total'], answer['their_turn']['hp_share']],
                                 [line['kept'] for line in self.block()])
            priced[reach] = fight
        self.assertEqual(priced['mixed']['dealt'], priced['mixed']['dealt_shown'])
        self.assertGreater(priced['melee']['dealt_shown'], priced['melee']['dealt'])
        self.assertLess(priced['melee']['taken_shown'], priced['melee']['taken'])

    def test_a_search_stored_without_the_shown_figures_compares_what_it_priced(self):
        self.at('melee')
        fight = self.wear(kept=1, other={'dealt': 10})
        minimal = read_char_blob(self.char.minimal_solution, None, 'm', self.char)
        for one in minimal.aim['fights']:
            del one['dealt_shown'], one['taken_shown']
        report = aim_report(self.char, minimal, get_solution(self.char))
        self.assertEqual((10, fight['dealt']), (report['lines'][0]['plain'], report['lines'][0]['kept']))

    def test_figures_shown_at_another_reach_are_not_reported(self):
        self.at('melee')
        fight = self.wear(kept=1, other={'dealt': 10})
        minimal, solution = read_char_blob(self.char.minimal_solution, None, 'm', self.char), get_solution(self.char)
        self.assertIsNotNone(aim_report(self.char, minimal, solution))
        with mock.patch.object(aim_choice, 'read_fight', return_value=Fight(**dict(fight, dealt_shown=fight['dealt']))):
            self.assertIsNone(aim_report(self.char, minimal, solution))

    def test_a_turn_that_leaves_some_hp_never_takes_all_of_them(self):
        shares = [aim_choice._shown({'dealt': 1, 'taken': taken, 'hp': 1000})[1] for taken in (996, 1000)]
        self.assertEqual([99, 100], shares)


class NoOptimumIsClaimedForAnAimedSetTests(_AnAimedBuild):

    def test_an_aimed_set_claims_neither_a_proof_nor_a_time_out_nor_a_longer_search(self):
        self.aim_and_save(self.token)
        self.wear(kept=1, other={'dealt': 10})
        answer = self.page()
        self.assertContains(answer, AIMED_LINE)
        self.assertNotContains(answer, PROVEN_LINE)
        self.assertNotContains(answer, FINISHED_LINE)
        self.assertNotContains(answer, 'ran out of time')
        self.assertFalse(answer.context['continue_search_url'] or answer.context['search_longer'])
        self.assertNotIn('optimum', answer.context['share_text'].lower())

    def test_the_plain_set_kept_still_tells_its_own_proof(self):
        self.aim_and_save(self.token)
        self.wear(kept=0, other={'dealt': 10})
        answer = self.page()
        self.assertContains(answer, FINISHED_LINE)
        self.assertNotContains(answer, AIMED_LINE)


class ABuildWithoutAMonsterKeepsItsPageTests(_AnAimedBuild):

    def test_its_page_holds_nothing_of_the_feature_and_reads_no_fight(self):
        self.wear(aim=False)
        with mock.patch.object(aim_choice, 'read_fight', side_effect=AssertionError('read a fight')):
            answer = self.page()
        self.assertNotRegex(answer.content.decode(), NOTE)
        self.assertNotContains(answer, AIMED_LINE)
        self.assertContains(answer, FINISHED_LINE)
        self.assertEqual(4.0, answer.context['solver_seconds'])


class ACopyOfSomeoneElsesBuildHasNoMonsterTests(_AnAimedBuild):

    def test_my_own_copy_keeps_the_monster_and_another_players_does_not(self):
        self.aim_and_save(self.token)
        self.char.link_shared = True
        self.char.save()
        self.client.post('/duplicatemyproject/%d/' % self.char.pk)
        mine = Char.objects.exclude(pk=self.char.pk).get()
        self.assertEqual(self.token, self.stored(mine)['target'])
        for signed_in in (True, False):
            visitor = self.client_class()
            if signed_in:
                visitor.force_login(User.objects.create_user('copier', 'copier@test.local', 'pw-copier-1'))
            before = set(Char.objects.values_list('pk', flat=True))
            visitor.post('/duplicatesomeonesproject/%s/' % encode_char_id(self.char.pk))
            copied = Char.objects.exclude(pk__in=before).get()
            with self.subTest(signed_in=signed_in):
                self.assertIsNone(self.stored(copied))
                self.assertIn('ap_exo', read_char_blob(copied.options, {}, 'options', copied))
        self.assertEqual(self.token, self.stored()['target'])


class AnAimedSearchRememberedInFullIsNotQueuedAgainTests(_AnAimedBuild):

    def answered(self, proven=True, forget=None, scale=4):
        """Whether a long search is answered by a memory that holds the plain solve and the aimed ones but for forget."""
        result = ModelResultMinimal({'hat': 1}, {}, None)
        result.proven = proven

        class Memory(DatabaseSolutionMemory):
            def get(self, asked):
                return None if asked.aim is not None and forget else ('Optimal', {}, pickle.loads(pickle.dumps(result)))

        def aimed(_char, solve_input, _result, aim):
            return SimpleNamespace(**dict(vars(solve_input), aim=aim))

        self.aim_at(self.token)
        with mock.patch.object(fashion_action, 'MEMORY', Memory()), \
                mock.patch.object(fashion_action, 'aimed_input', side_effect=aimed), \
                mock.patch.object(fashion_action, 'best_fight', side_effect=lambda _c, _w, tried, *_rest: tried[0]), \
                mock.patch.object(fashion_action, '_priced_solve', side_effect=lambda _c, _i, unpriced, *_rest: unpriced), \
                mock.patch.object(fashion_action, 'store_weapon_hits'), \
                mock.patch.object(fashion_action, 'solve_with_weapon_hits',
                                  side_effect=lambda _c, solve_once, asked, *_rest: solve_once(asked)), \
                mock.patch.object(fashion_action, '_store_set', side_effect=AssertionError('stored')):
            return long_search.answered_at_once(self.request, self.char, scale)

    def test_only_a_search_remembered_whole_and_searched_that_long_answers_at_once(self):
        self.assertTrue(self.answered())
        self.assertFalse(self.answered(forget=True))
        self.assertFalse(self.answered(proven=False))
