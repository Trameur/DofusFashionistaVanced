# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The build score is the weights objective of the set plus what the hits of the worn weapon add to the best turn, for every set of a build whose priority is Damage."""
import pickle
import re
from types import SimpleNamespace
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import caches
from django.test import Client, RequestFactory, TestCase
from django.utils import translation
from django.utils.formats import number_format

from chardata import solution_scores
from chardata.coaching_view import create_build
from chardata.lock_forbid import set_excluded, set_item_included
from chardata.models import SolutionGeneration
from chardata.options import set_setup_choices
from chardata.own_value import objective_of, weights_input
from chardata.presets import PRIORITIES, WEIGHTS_ONLY_OPTION
from chardata.solution import get_solution, get_solution_from_minimal
from chardata.solution_history import get_generation_solution, record_solution_generation
from chardata.solution_scores import project_build_score
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.weapon_terms import weapon_hit_terms
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import set_current_game_version

CHAOTIC_SCYTHE = 26011
GALLOWS_OF_EPHEDRYA = 27545
WEIGHTS = {'str': 10, 'int': 0, 'cha': 0, 'agi': 0, 'ch': 20, 'cridam': 5, 'range': 50, 'vit': 1}
HITS = 'chardata.solution_scores.worn_weapon_hits'
TILE = re.compile(r'<span[^>]*class="fm-sol-num-later"[^>]*>([^<]*weapon hits|dont [^<]*)</span>')
PENDING = re.compile(r'data-score-url="([^"]+)"')
CLASSIC = re.compile(r'<span[^>]*class="solution-turn-later"[^>]*>([^<]*weapon hits|dont [^<]*)</span>')


def _minimal(weapon_id, strength=995):
    given = {'options': {'ap_exo': False, 'mp_exo': False, 'range_exo': False},
             'base_stats_by_attr': dict({name: 0 for name, _key in STATS_NAMES}, AP=12, MP=3),
             'char_level': 200, 'origin': 'generated'}
    return ModelResultMinimal({'weapon': weapon_id}, given,
                              {'str': strength, 'int': 0, 'cha': 0, 'agi': 0, 'vit': 0, 'wis': 0})


class _AnIop(TestCase):

    def setUp(self):
        set_current_game_version('dofus3')
        self.addCleanup(set_current_game_version, 'dofus3')
        caches['best_turn'].clear()
        self.addCleanup(caches['best_turn'].clear)
        self.owner = User.objects.create_user('scorer', 'scorer@test.local', 'pw-42-solid')
        self.client.force_login(self.owner)
        request = RequestFactory().get('/')
        request.user = self.owner
        self.char = create_build(request, 'Iop', 200, {'str'}, 'dofus3')
        set_stats_weights(self.char, dict(get_stats_weights(self.char), **WEIGHTS))
        set_setup_choices(self.char, {'priority': 'damage'})
        self.wear(GALLOWS_OF_EPHEDRYA)

    def wear(self, weapon_id):
        self.char.minimal_solution = pickle.dumps(_minimal(weapon_id))
        self.char.save()

    def weights_alone(self, solution):
        return int(round(objective_of(solution, weights_input(self.char, solution))))

    def page(self, language='', path='solution/%d/'):
        response = self.client.get('%s/%s' % (language, path % self.char.pk), HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, response.status_code)
        return response, response.content.decode('utf-8').replace('&#x27;', "'").replace('&#39;', "'")

    def fill(self, page):
        """What the script of the page is answered for each score it lacks."""
        return [self.client.get(url).json()['html'] for url in PENDING.findall(page)]


class TheScoreOfASetTests(_AnIop):

    def solver_terms(self, **fields):
        model_input = SimpleNamespace(**dict({'empty_slot_types': [], 'locked_equips': {}, 'forbidden_equips': set(),
                                              'objective_values': get_stats_weights(self.char)}, **fields))
        return weapon_hit_terms(self.char, _minimal(GALLOWS_OF_EPHEDRYA), model_input, worn_only=True)

    def solved(self):
        return get_solution_from_minimal(self.char, _minimal(GALLOWS_OF_EPHEDRYA), refresh_base_stats=False)

    def test_the_hits_are_the_term_the_solver_adds_for_the_worn_weapon(self):
        solution = self.solved()
        score = project_build_score(self.char, solution)
        self.assertGreater(score.weapon_hits, 0)
        self.assertEqual(int(round(self.solver_terms()[GALLOWS_OF_EPHEDRYA])), score.weapon_hits)
        self.assertEqual(self.weights_alone(solution) + score.weapon_hits, score.total)

    def test_a_locked_or_forbidden_weapon_counts_the_same_while_the_solver_gets_no_term(self):
        free = project_build_score(self.char, self.solved())
        self.assertGreater(free.weapon_hits, 0)
        self.assertEqual({}, self.solver_terms(locked_equips={'weapon': GALLOWS_OF_EPHEDRYA}))
        self.assertEqual({}, self.solver_terms(forbidden_equips={GALLOWS_OF_EPHEDRYA}))
        for change in (set_item_included, set_excluded):
            with self.subTest(change=change.__name__):
                args = (('weapon', True) if change is set_item_included else (True,))
                change(self.char, GALLOWS_OF_EPHEDRYA, *args)
                caches['best_turn'].clear()
                self.assertEqual(free, project_build_score(self.char, self.solved()))

    def test_a_set_without_a_weapon_or_a_played_element_or_on_another_version_has_no_hits(self):
        self.wear(None)
        self.assertEqual(0, project_build_score(self.char, get_solution(self.char)).weapon_hits)
        self.wear(GALLOWS_OF_EPHEDRYA)
        solution = get_solution(self.char)
        with mock.patch(HITS, side_effect=AssertionError('read')):
            other = SimpleNamespace(stats_weight=self.char.stats_weight, game_version='beta', level=200,
                                    char_class='Iop', minimum_stats=b'', options=b'', aspects=b'')
            self.assertEqual(0, project_build_score(other, solution).weapon_hits)
        self.char.stats_weight = pickle.dumps({'vit': 1, 'ap': 10})
        score = project_build_score(self.char, solution)
        self.assertEqual((0, self.weights_alone(solution)), (score.weapon_hits, score.total))


class TheHitsAreReadOnceTests(_AnIop):

    def reads(self, change=None):
        """How many times the hits are read for the set after change, once they are kept."""
        with mock.patch(HITS, return_value=7.0) as read:
            project_build_score(self.char, get_solution(self.char))
            read.reset_mock()
            if change is not None:
                change()
            project_build_score(self.char, get_solution(self.char))
        return read.call_count

    def test_the_same_set_is_read_once(self):
        self.assertEqual(0, self.reads())

    def test_no_hits_are_kept_too(self):
        with mock.patch(HITS, return_value=0.0) as read:
            for _view in range(2):
                project_build_score(self.char, get_solution(self.char))
        self.assertEqual(1, read.call_count)

    def test_whatever_the_hits_depend_on_asks_a_new_reading(self):
        def options(**values):
            self.char.options = pickle.dumps(dict(values, priority='damage'))

        changes = {
            'weights': lambda: set_stats_weights(self.char, dict(get_stats_weights(self.char), str=11)),
            'weapon': lambda: self.wear(CHAOTIC_SCYTHE),
            'class': lambda: setattr(self.char, 'char_class', 'Cra'),
            'level': lambda: setattr(self.char, 'level', 199),
            'reach': lambda: options(turn_reach='melee'),
            'distance': lambda: options(turn_reach='ranged', turn_distance=4),
            'forge': lambda: setattr(self.char, 'weapon_forge', 'fire'),
        }
        for name, change in changes.items():
            with self.subTest(change=name):
                self.assertEqual(1, self.reads(change))

    def test_a_new_data_version_or_revision_asks_a_new_reading(self):
        for patch in (mock.patch.object(solution_scores, 'current_data_version', return_value='9.9.9'),
                      mock.patch.object(solution_scores, 'WEAPON_HITS_REVISION',
                                        solution_scores.WEAPON_HITS_REVISION + 1)):
            self.addCleanup(patch.stop)
            self.assertEqual(1, self.reads(patch.start))


class ThePageTests(_AnIop):

    def test_the_total_shows_in_both_designs_with_the_hits_below(self):
        with mock.patch(HITS, return_value=3238.4):
            response, page = self.page()
        solution = get_solution(self.char)
        self.assertEqual(self.weights_alone(solution) + 3238, response.context['build_score'])
        self.assertEqual(['of which 3,238 from weapon hits'], TILE.findall(page))
        self.assertEqual(['of which 3,238 from weapon hits'], CLASSIC.findall(page))
        self.assertIn('Weapon hits count for what they add to the best turn.', page)

    def test_the_line_speaks_french(self):
        with mock.patch(HITS, return_value=3238.4):
            page = self.page('/fr')[1]
        line, = TILE.findall(page)
        self.assertEqual("dont 3 238 grâce aux coups d'arme", re.sub(r'\s', ' ', line))

    def test_every_priority_reads_the_hits_for_the_set_and_its_history_and_a_ticked_box_none(self):
        record_solution_generation(self.char, _minimal(CHAOTIC_SCYTHE))
        alone = self.weights_alone(get_solution(self.char))
        for key, ticked in [(key, ticked) for key in [priority.key for priority in PRIORITIES] + [None]
                            for ticked in (None, True)]:
            with self.subTest(priority=key, ticked=ticked), mock.patch(HITS, return_value=3238.4) as read, \
                    mock.patch.object(solution_scores, '_weapon_hits_key',
                                      side_effect=solution_scores._weapon_hits_key) as keyed:
                caches['best_turn'].clear()
                set_setup_choices(self.char, {'priority': key, WEIGHTS_ONLY_OPTION: ticked})
                self.fill(self.page()[1])
                response, page = self.page()
                hits = 0 if ticked else 3238
                self.assertEqual(alone + hits, response.context['build_score'])
                self.assertEqual((bool(hits), bool(hits)), (bool(TILE.findall(page)), bool(CLASSIC.findall(page))))
                self.assertEqual((bool(hits), bool(hits)), (read.called, keyed.called))
                entry, = response.context['generation_history']
                other = get_solution_from_minimal(self.char, _minimal(CHAOTIC_SCYTHE), refresh_base_stats=False)
                self.assertEqual(self.weights_alone(other) + hits, entry['score'])
                self.assertEqual(self.weights_alone(other) - alone, entry['score_delta'])

    def test_no_line_shows_when_the_hits_are_worth_nothing(self):
        with mock.patch(HITS, return_value=0.0):
            response, page = self.page()
        self.assertEqual(self.weights_alone(get_solution(self.char)), response.context['build_score'])
        self.assertEqual([], TILE.findall(page) + CLASSIC.findall(page))
        self.assertNotIn('Weapon hits count', page)

    def test_hits_that_cannot_be_read_leave_the_weights_alone(self):
        record_solution_generation(self.char, _minimal(GALLOWS_OF_EPHEDRYA))
        with mock.patch(HITS, side_effect=ValueError('unreadable')), \
                self.assertLogs('chardata.solution_scores', 'ERROR'):
            response, page = self.page()
            answers = self.fill(page)
        self.assertEqual([''], [answer.strip() for answer in answers])
        self.assertEqual(self.weights_alone(get_solution(self.char)), response.context['build_score'])
        self.assertEqual([], TILE.findall(page) + CLASSIC.findall(page))
        self.assertEqual([(False, False)], [(entry['has_score'], entry['has_score_delta'])
                                           for entry in response.context['generation_history']])

    def test_hits_that_could_not_be_read_are_read_again_on_the_next_view(self):
        with mock.patch(HITS, side_effect=ValueError('unreadable')), \
                self.assertLogs('chardata.solution_scores', 'ERROR'):
            self.page()
        with mock.patch(HITS, return_value=3238.4):
            self.assertEqual(3238, self.page()[0].context['build_score_hits'])


class TheHistoryTests(_AnIop):

    def setUp(self):
        super().setUp()
        self.same = record_solution_generation(
            self.char, ModelResultMinimal.from_model_result(get_solution(self.char)))
        self.other = record_solution_generation(self.char, _minimal(CHAOTIC_SCYTHE))

    def history(self, hits, path='solution/%d/'):
        def worn_hits(char, solution, weights):
            value = hits[solution.items['Weapon'][0].id]
            if isinstance(value, Exception):
                raise value
            return value
        with mock.patch(HITS, side_effect=worn_hits):
            self.fill(self.page(path=path)[1])
            response = self.page(path=path)[0]
        return response, {entry['id']: entry for entry in response.context['generation_history']}

    def test_the_differences_compare_totals_with_totals(self):
        response, history = self.history({GALLOWS_OF_EPHEDRYA: 100.0, CHAOTIC_SCYTHE: 4000.0})
        weights = {row.id: self.weights_alone(get_generation_solution(self.char, row))
                   for row in (self.same, self.other)}
        self.assertEqual(weights[self.same.id] + 100, response.context['build_score'])
        self.assertEqual(0, history[self.same.id]['score_delta'])
        self.assertEqual(weights[self.other.id] + 4000, history[self.other.id]['score'])
        self.assertEqual(weights[self.other.id] + 4000 - weights[self.same.id] - 100,
                         history[self.other.id]['score_delta'])

    def test_an_opened_generation_compares_with_the_total_of_the_current_set(self):
        hits = {GALLOWS_OF_EPHEDRYA: 100.0, CHAOTIC_SCYTHE: 4000.0}
        response, history = self.history(hits, 'solutiongeneration/%%d/%d/' % self.other.id)
        self.assertEqual(4000, response.context['build_score_hits'])
        self.assertEqual(0, history[self.same.id]['score_delta'])
        self.assertEqual(response.context['build_score'] - history[self.same.id]['score'],
                         history[self.other.id]['score_delta'])

    def test_a_generation_whose_hits_are_missing_shows_no_difference(self):
        with self.assertLogs('chardata.solution_scores', 'ERROR'):
            _response, history = self.history({GALLOWS_OF_EPHEDRYA: 100.0, CHAOTIC_SCYTHE: ValueError('unreadable')})
        for field in ('has_score', 'has_score_delta'):
            self.assertEqual((True, False), (history[self.same.id][field], history[self.other.id][field]))

    def test_a_view_reads_the_current_set_alone_and_the_page_asks_for_the_others(self):
        with mock.patch(HITS, return_value=100.0) as read:
            for _view in range(2):
                response, page = self.page()
                entries = {entry['id']: entry for entry in response.context['generation_history']}
                self.assertEqual([(True, False), (False, True)],
                                 [(entries[row.id]['has_score'], entries[row.id]['score_pending'])
                                  for row in (self.same, self.other)])
                self.assertEqual([entries[self.other.id]['score_url']], PENDING.findall(page))
            self.assertEqual(1, read.call_count)

    def test_the_answer_is_the_line_the_next_view_shows(self):
        for language in ('', '/fr'):
            with self.subTest(language=language), mock.patch(HITS, return_value=4000.0):
                caches['best_turn'].clear()
                answer, = self.fill(self.page(language)[1])
                shown, page = self.page(language)
                entry, = (entry for entry in shown.context['generation_history'] if entry['id'] == self.other.id)
                with translation.override(language.strip('/') or 'en'):
                    figure = number_format(entry['score'], 0, force_grouping=True)
                self.assertIn('<strong>%s</strong>' % figure, answer)
                self.assertIn(entry['score_delta_text'], answer)
                self.assertIn(('vs current', 'vs actuel')[bool(language)], answer)
                self.assertEqual(''.join(answer.split()) in ''.join(page.split()), True)
                self.assertEqual([], PENDING.findall(page))

    def test_the_score_of_a_past_set_is_for_the_owner_of_its_build(self):
        url = '/generationscore/%d/%d/' % (self.char.pk, self.other.id)
        stranger = Client()
        stranger.force_login(User.objects.create_user('passerby', 'passerby@test.local', 'pw-42-solid'))
        with mock.patch(HITS, return_value=100.0) as read:
            self.assertEqual([403, 403], [client.get(url).status_code for client in (Client(), stranger)])
            self.assertEqual(404, self.client.get(url.replace('/%d/' % self.other.id, '/99999999/')).status_code)
        self.assertFalse(read.called)

    def test_showing_the_scores_writes_nothing(self):
        before = (type(self.char).objects.values().get(pk=self.char.pk),
                  list(SolutionGeneration.objects.values()))
        self.assertEqual(1, len(self.fill(self.page()[1])))
        self.assertEqual(before, (type(self.char).objects.values().get(pk=self.char.pk),
                                  list(SolutionGeneration.objects.values())))
