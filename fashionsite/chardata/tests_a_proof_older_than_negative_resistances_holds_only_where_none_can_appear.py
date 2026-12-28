# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set stored before % resistances could end below zero stays proven, among the sets without a negative one wherever the build may wear a loss."""
import pickle
import re
from unittest import mock

from django.core.cache import cache
from django.test import TestCase
from django.utils.translation import gettext, override

from chardata.encoded_char_id import encode_char_id

from chardata.lock_forbid import set_exclusions_list_and_check_inclusions
from chardata.min_stats import set_max_stats, set_min_stats
from chardata.options import get_options, set_options
from chardata.presets import PERCENT_RESIST_KEYS
from chardata.proof import ABOVE_ZERO, HOLDS, UNKNOWN, proof_scope
from chardata.shared_builds_view import _get_shared_build_meta
from chardata.solution import get_solution
from chardata.solution_view import (_build_og_description, _build_share_text,
                                    shared_build_path)
from chardata.solver_rules import (_resist_losses, rules_are_current, rules_widened,
                                   set_may_be_refused)
from chardata.stats_weights import get_stats_weights, set_stats_weights
from chardata.tests_a_search_stopped_on_time_can_go_on import PROVEN, _FlowMixin, _outcome
from chardata.tests_the_gallery_shows_the_proof import _carte
from chardata.text_build_import import _PROOF_SENTENCE
from fashionistapulp.structure import get_structure

AMONG = ('Proven optimum among sets without a negative % resistance: the solver checked that none of '
         'them scores higher on your criteria.')
LEFT_OUT = 'This search left out sets with a negative % resistance. Tailor a new set to compare them too.'
WITHIN = ('within 3% of the best one without a negative % resistance on your criteria. '
          'A better set may exist, so this is not a proof.')
BADGE_WITHIN = 'Within 3% of the best without a negative % resistance, not a proof'
LIMIT = 'This limit only counts sets without a negative % resistance.'
QUALIFIED = 'without a negative %'


class _Worn(object):
    rules = 1

    def __init__(self, *item_ids):
        self.item_per_slot = dict(enumerate(item_ids))


class ASetOlderThanNegativeResistancesTests(_FlowMixin, TestCase):
    version = 'dofus2'
    prefix = '/dofus2'

    def build(self, priority=None):
        char = super().build(priority)
        set_options(char, dict(get_options(char), ap_exo=False, mp_exo=False, range_exo=False))
        char.save()
        return char

    def stored(self, char, *outcome, **more):
        self.solve(char, _outcome(self.hat, *outcome, **more))
        minimal = self.minimal(char)
        minimal.rules = 1
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        return minimal

    def floors(self, char, but=()):
        structure = get_structure(self.version)
        set_min_stats(char, {structure.get_stat_by_key(key).name: 0
                             for key in PERCENT_RESIST_KEYS if key not in but})

    def shown(self, char):
        """Everything the site says of the build's proof."""
        char.link_shared = True
        char.name = char.char_name = 'OlderSet'
        char.save(update_fields=['link_shared', 'name', 'char_name'])
        cache.clear()
        request = self.client.get('/').wsgi_request
        request.game_version = char.game_version
        meta = _get_shared_build_meta(char)
        gallery = self.client.get('%s/sharedbuilds/' % self.prefix).content.decode('utf-8')
        return {'page': self.page(char), 'share': _build_share_text(request, char, get_solution(char)),
                'meta': (meta['solver_proven'], meta['solver_tolerance'], meta['solver_above_zero']),
                'card': _carte(gallery, 'OlderSet'),
                'api': self.client.get('/api/v1/shared-builds/%s/' % encode_char_id(char.pk)
                                       ).json()['solver']['proven']}

    def assert_plain(self, char):
        self.assertEqual(HOLDS, proof_scope(char, self.minimal(char)))
        shown = self.shown(char)
        self.assertEqual(((True, None, False), True), (shown['meta'], shown['api']))
        for place in ('page', 'share', 'card'):
            with self.subTest(place=place):
                self.assertIn(PROVEN, shown[place])
                self.assertNotIn(QUALIFIED, shown[place])

    def test_an_open_resistance_qualifies_the_proof_wherever_it_shows(self):
        char = self.build()
        minimal = self.stored(char, 1000.0, proven=True)
        self.assertEqual(ABOVE_ZERO, proof_scope(char, minimal))
        shown = self.shown(char)
        self.assertEqual(((True, None, True), None), (shown['meta'], shown['api']))
        for place in ('page', 'share', 'card'):
            with self.subTest(place=place):
                self.assertIn(AMONG, shown[place])
                self.assertNotIn(PROVEN, shown[place])
        self.assertIn(LEFT_OUT, shown['page'])
        badge = re.search(r'<span class="build-proof-badge"[^>]*>([^<]*)</span>', shown['card'])
        self.assertEqual('Proven optimum', badge.group(1))

    def test_the_link_preview_qualifies_it_too(self):
        char = self.build()
        self.stored(char, 1000.0, proven=True)
        solution = get_solution(char)
        self.assertTrue(_build_og_description(char, solution, True, None, True).endswith(' ' + AMONG))
        self.assertTrue(_build_og_description(char, solution, False, '3', True).endswith(
            ' %s.' % BADGE_WITHIN))
        self.shown(char)
        shared = self.client.get(shared_build_path(char), follow=True).content.decode('utf-8')
        self.assertIn(AMONG, re.search(r'<meta[^>]*og:description[^>]*>', shared).group(0))

    def test_a_distance_to_the_best_is_qualified_the_same_way(self):
        char = self.build()
        minimal = self.stored(char, 1000.0, proven=True)
        minimal.proven, minimal.tolerance = False, 0.03
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        shown = self.shown(char)
        self.assertEqual(((False, 0.03, True), False), (shown['meta'], shown['api']))
        self.assertIn(WITHIN, shown['page'])
        self.assertIn(LEFT_OUT, shown['page'])
        self.assertIn(WITHIN, shown['share'])
        self.assertIn('title="%s"' % BADGE_WITHIN, shown['card'])
        self.assertIn('>Within 3% of the best, not a proof<', shown['card'])

    def test_the_room_left_by_a_stopped_search_is_qualified(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 100.0, 105.0))
        today = self.page(char)
        self.assertIn('at most 5.0% better on your criteria.', today)
        self.assertNotIn(LIMIT, today)
        self.stored(char, 100.0, 105.0)
        older = self.page(char)
        self.assertIn('at most 5.0% better on your criteria.', older)
        self.assertIn(LIMIT, older)

    def test_a_minimum_of_zero_on_the_five_leaves_it_plain(self):
        char = self.build()
        self.floors(char)
        self.stored(char, 1000.0, proven=True)
        self.assert_plain(char)
        self.floors(char, but=('fireresper',))
        self.assertTrue(rules_widened(char, 1))

    def test_a_search_of_today_is_plain(self):
        char = self.build()
        self.solve(char, _outcome(self.hat, 1000.0, proven=True))
        self.assertTrue(rules_are_current(self.minimal(char)))
        self.assert_plain(char)

    def test_a_reason_of_the_first_rules_still_withdraws_it(self):
        char = self.build()
        set_max_stats(char, {'Lock': {'value': 5, 'mode': 'absolute'}})
        minimal = self.stored(char, 1000.0, proven=True)
        self.assertEqual(ABOVE_ZERO, proof_scope(char, minimal))
        minimal.rules = 0
        self.assertEqual(UNKNOWN, proof_scope(char, minimal))
        char.minimal_solution = pickle.dumps(minimal)
        char.save(update_fields=['minimal_solution'])
        shown = self.shown(char)
        self.assertEqual(((None, None, False), None), (shown['meta'], shown['api']))
        for place in ('page', 'share', 'card'):
            with self.subTest(place=place):
                self.assertNotIn('Proven optimum', shown[place])

    def test_a_set_that_may_be_refused_is_still_no_proof(self):
        char = self.build()
        minimal = self.stored(char, 1000.0, proven=True)
        with mock.patch('chardata.solver_rules.set_may_be_refused', return_value=True):
            self.assertEqual(UNKNOWN, proof_scope(char, minimal))

    def test_a_copied_build_with_the_sentence_is_read_back_in_every_language(self):
        for language in ('en', 'fr', 'es', 'pt', 'de'):
            with self.subTest(language=language), override(language):
                among = gettext(AMONG.replace('%', '%%')) % {}
                within = gettext('Quick search: the solver stopped as soon as it knew this set is '
                                 + WITHIN.replace('%', '%%').replace('3%%', '%(gap)s%%')) % {'gap': '3'}
                self.assertEqual(language == 'en', among == AMONG)
                self.assertEqual(language == 'en', WITHIN in within)
                for sentence in (among, within):
                    self.assertTrue(_PROOF_SENTENCE.match(' '.join(sentence.split())), sentence)

    def test_a_level_under_every_loss_keeps_it(self):
        char = self.build()
        char.level = 1
        self.assertFalse(rules_widened(char, 1))

    def test_forbidding_every_piece_that_lowers_one_keeps_it(self):
        char = self.build()
        lowering = {item_id for _stat, _number, pieces in _resist_losses(get_structure(self.version))
                    for item_id, _level in pieces}
        set_exclusions_list_and_check_inclusions(char, sorted(lowering))
        self.assertFalse(rules_widened(char, 1))

    def test_the_bound_of_a_stopped_search_is_dropped(self):
        char = self.build()
        self.stored(char, 100.0, 105.0)
        self.search_on(char, _outcome(self.other_hat, 110.0, 120.0, start=100.0))
        found = self.minimal(char)
        self.assertEqual((self.other_hat, 120.0), (found.item_per_slot['hat'], found.search['bound']))
        self.assertTrue(rules_are_current(found))

    def test_the_exo_gelano_beside_a_recorded_mp_exo_may_be_refused(self):
        char = self.build()
        structure = get_structure(self.version)
        gelano = structure.get_item_by_name('Gelano (#1)').id
        mp = structure.get_stat_by_key('mp').id
        for worn, rolls, expected in (((gelano, self.hat), {self.hat: {mp: 1}}, True),
                                      ((self.hat,), {self.hat: {mp: 1}}, False),
                                      ((gelano, self.hat), {}, False)):
            with self.subTest(worn=worn, rolls=rolls), mock.patch(
                    'chardata.inventory_solver.get_effective_stat_overrides', return_value=rolls):
                self.assertIs(expected, set_may_be_refused(char, _Worn(*worn)))

    def test_a_worn_cap_on_a_stat_weighed_below_zero_may_be_refused(self):
        char = self.build()
        structure = get_structure(self.version)
        item_set = next(one for one in structure.get_sets_list() if one.max_caps)
        pieces, stat_id, _cap = item_set.max_caps[0]
        members = [item.id for item in structure.get_available_items_list() if item.set == item_set.id]
        key = structure.get_stat_by_id(stat_id).key
        for weight, count, expected in ((-5, pieces, True), (5, pieces, False), (-5, pieces - 1, False)):
            with self.subTest(weight=weight, count=count):
                set_stats_weights(char, dict(get_stats_weights(char), **{key: weight}))
                self.assertIs(expected, set_may_be_refused(char, _Worn(*members[:count])))
