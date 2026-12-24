# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A finished search is called a proof only while it bounds the score the page shows."""
import pickle

from django.core.cache import cache
from django.test import TestCase
from django.utils.translation import gettext, override

from chardata import presets
from chardata.encoded_char_id import encode_char_id
from chardata.fashion_action import solves_per_search
from chardata.proof import CHANGED, FIRST_SET, HOLDS, SAFEGUARD, UNKNOWN, proof_scope, shown_proof
from chardata.shared_builds_view import _get_shared_build_meta
from chardata.solution import get_solution
from chardata.solution_view import _build_share_text
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_search_stopped_on_time_can_go_on import PROVEN, _FlowMixin, _outcome

SENTENCES = {
    FIRST_SET: 'The search finished, but it counted weapon and critical hits as read on a first set, while the '
               'build score reads the weapon hits on this one. Another set may score a little higher.',
    SAFEGUARD: 'The search finished under the limits of the safeguard. A set going past them may score higher.',
    CHANGED: 'The build or the items of the game changed since this search. Tailor a new set to know whether '
             'another one scores higher now.',
}
ONE_SOLVE = ('dofus2', 'beta', 'touch', 'touchbeta', 'retro', 'retrobeta')


class _Shown(_FlowMixin):

    def shown(self, char):
        """Everything the site says of the build's proof."""
        char.link_shared = True
        char.save(update_fields=['link_shared'])
        cache.clear()
        request = self.client.get('/').wsgi_request
        request.game_version = char.game_version
        api = self.client.get('/api/v1/shared-builds/%s/' % encode_char_id(char.pk))
        return {'page': self.page(char), 'share': _build_share_text(request, char, get_solution(char)),
                'gallery': _get_shared_build_meta(char)['solver_proven'],
                'api': api.json()['solver']['proven'] if api.status_code == 200 else api.status_code}

    def assert_silent(self, char, scope):
        shown = self.shown(char)
        self.assertEqual(scope, proof_scope(char, self.minimal(char)))
        self.assertNotIn(PROVEN, shown['page'])
        self.assertNotIn('Proven optimum', shown['page'])
        self.assertNotIn('Proven optimum', shown['share'])
        self.assertIsNone(shown['gallery'])
        self.assertIsNone(shown['api'])
        self.assertEqual([SENTENCES[scope]] if scope in SENTENCES else [],
                         [one for one in SENTENCES.values() if one in shown['page']])

    def assert_proven(self, char):
        shown = self.shown(char)
        self.assertEqual(HOLDS, proof_scope(char, self.minimal(char)))
        self.assertIn(PROVEN, shown['page'])
        self.assertIn(PROVEN, shown['share'])
        self.assertIs(True, shown['gallery'])
        self.assertIs(True, shown['api'])

    def solved(self, priority=None):
        char = self.build(priority)
        self.solve(char, *[_outcome(self.hat, 1000.0, proven=True)] * 4)
        return char


class ADofus3SearchCountsHitsOnAFirstSetTests(_Shown, TestCase):

    def test_a_finished_search_is_no_proof_on_the_score(self):
        char = self.solved()
        self.assertEqual(2, solves_per_search(char))
        self.assert_silent(char, FIRST_SET)

    def test_the_gap_of_a_stopped_search_is_not_given_either(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, 1050.0), _outcome(self.hat, 1000.0, 1050.0))
        page = self.page(char)
        self.assertIn('The search stopped before proving this is the best set.', page)
        self.assertNotIn('better on your criteria', page)

    def test_a_quick_search_is_not_given_a_distance_to_the_best(self):
        char = self.solved()
        minimal = self.minimal(char)
        minimal.proven, minimal.tolerance = False, 0.03
        self.assertEqual((None, None), shown_proof(char, minimal))

    def test_a_build_on_its_weights_alone_keeps_its_proof(self):
        char = self.build()
        presets.apply_setup_choices(char, {'wis', 'pp'}, priority='balanced', set_minimums=False)
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.assertEqual(1, solves_per_search(char))
        self.assert_proven(char)


class _OneSolve(_Shown):

    def edited(self, char):
        weights = dict(get_stats_weights(char))
        weights['vit'] = weights.get('vit', 0) + 50
        set_stats_weights(char, weights)
        char.save()
        return char

    def test_the_proof_shows_until_the_weights_change_and_again_once_they_are_back(self):
        char = self.solved()
        before = bytes(char.stats_weight)
        self.assert_proven(char)
        self.assert_silent(self.edited(char), CHANGED)
        char.stats_weight = before
        char.save()
        self.assert_proven(char)

    def test_a_new_item_version_ends_the_proof(self):
        char = self.solved()
        minimal = self.minimal(char)
        minimal.data_version = 'before'
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        self.assert_silent(char, CHANGED)

    def test_a_set_from_before_its_settings_were_kept_says_nothing_once_its_build_was_saved(self):
        char = self.solved()
        minimal = self.minimal(char)
        del minimal.settings_key
        char.minimal_solution = pickle.dumps(minimal)
        self.assertEqual(HOLDS, proof_scope(char, minimal))
        char.solved_time = None
        char.save()
        self.assert_silent(char, UNKNOWN)

    def test_a_safeguard_is_named_in_place_of_the_proof(self):
        char = self.solved()
        minimal = self.minimal(char)
        minimal.guard = {'kind': 'damage', 'percent': 20, 'floors': {}, 'no_reference': False,
                         'fallback': False, 'out_of_time': False}
        self.assertEqual(SAFEGUARD, proof_scope(char, minimal))
        minimal.guard['fallback'] = True
        self.assertEqual(HOLDS, proof_scope(char, minimal))


for _version in ONE_SOLVE:
    globals()['OneSolve_%s_Tests' % _version] = type(
        'OneSolve_%s_Tests' % _version, (_OneSolve, TestCase),
        {'version': _version, 'prefix': '/' + _version, '__module__': __name__})


class TheSentencesAreTranslatedTests(TestCase):

    def test_each_reads_in_the_four_other_languages(self):
        for language in ('fr', 'de', 'es', 'pt'):
            with override(language):
                for sentence in SENTENCES.values():
                    self.assertNotEqual(sentence, gettext(sentence), language)
