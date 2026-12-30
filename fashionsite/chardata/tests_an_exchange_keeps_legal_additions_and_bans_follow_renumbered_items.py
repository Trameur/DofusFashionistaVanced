import pickle
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase

from chardata import fashion_action, piece_additions
from chardata.dracorune_fixtures import OPTIONS, element_key, element_move, piece
from chardata.item_exchange import _get_difference
from chardata.solution import get_solution, set_minimal_solution
from chardata.tests_the_swap_list_ranks_the_best_dracorune_copy_that_scores_higher import a_char
from chardata.transcendence_card_fixtures import minimal_with, piece_in, rune_of_stat
from fashionistapulp.model import ADDITION_BANS, BANNED_DRACORUNE, BANNED_TRANSCENDENCE
from fashionistapulp.structure import get_structure, set_current_game_version


class WornAdditionTests(TestCase):

    def setUp(self):
        set_current_game_version('beta')
        self.addCleanup(set_current_game_version, 'dofus3')
        user = get_user_model().objects.create_user('basil', password='workshop')
        self.client.force_login(user)
        self.char = a_char(user, {})
        self.source, self.target = element_move()
        self.hat = piece('Hat', {'vit': 10, self.source: 1})
        self.cloak = piece('Cloak', {'vit': 20})
        self.hat.id, self.cloak.id = 910010, 910011
        for item, name in ((self.hat, 'Basil hat'), (self.cloak, 'Basil cloak')):
            item.name = item.or_name = name
            item.localized_names = {language: name for language in item.localized_names}
        self.structure = get_structure('beta')
        catalogue = patch.dict(self.structure.items_dict,
                               {self.hat.id: self.hat, self.cloak.id: self.cloak})
        catalogue.start()
        self.addCleanup(catalogue.stop)

    def wear(self, rune, exo='ap'):
        minimal = minimal_with(
            {'hat': self.hat.id, 'cloak': self.cloak.id},
            {'hat': (self.hat.id, rune['id'])},
            options=dict(OPTIONS, ap_exo=True, transcendence=1))
        minimal.placed_exos = {'cloak': (self.cloak.id, exo)}
        set_minimal_solution(self.char, minimal)

    def swap(self, slot, item, **fields):
        answer = self.client.post('/beta/exchange/%d/' % self.char.pk,
                                  {'slot': slot, 'itemName': item.id, **fields})
        self.assertEqual(200, answer.status_code)
        self.char.refresh_from_db()
        return get_solution(self.char)

    def test_the_same_piece_in_the_same_slot_keeps_its_addition(self):
        vit = rune_of_stat('vit')
        self.wear(vit)
        locked = self.swap('hat', self.hat)
        self.assertEqual(vit['id'], piece_in(locked, 'hat').transcendence_rune['id'])
        placed = self.swap('cloak', self.cloak)
        self.assertEqual({'cloak': (self.cloak.id, 'ap')}, placed.placed_exos)
        self.assertEqual(locked.get_stats_total(), placed.get_stats_total())

    def test_the_list_shows_no_loss_for_the_piece_already_worn(self):
        self.wear(rune_of_stat('vit'))
        for slot, item in (('hat', self.hat), ('cloak', self.cloak)):
            with self.subTest(slot=slot):
                self.assertEqual([], [line.text for line in _get_difference(item, slot, self.char)])

    def test_another_piece_or_a_banned_one_takes_no_rune(self):
        self.wear(rune_of_stat('vit'))
        other = piece('Hat', {'vit': 10}, number=1)
        other.id = 910013
        with patch.dict(self.structure.items_dict, {other.id: other}):
            self.assertIsNone(piece_in(self.swap('hat', other), 'hat').transcendence_rune)
        self.wear(rune_of_stat('vit'))
        self.char.options = pickle.dumps({ADDITION_BANS: {self.hat.id: [BANNED_TRANSCENDENCE]}})
        self.char.save(update_fields=['options'])
        self.assertIsNone(piece_in(self.swap('hat', self.hat), 'hat').transcendence_rune)

    def test_an_explicit_dracorune_keeps_only_a_compatible_transcendence(self):
        key = element_key(self.source, self.target)
        for stat, compatible in (('vit', True), (self.source, False)):
            with self.subTest(stat=stat):
                rune = rune_of_stat(stat)
                self.wear(rune)
                result = self.swap('hat', self.hat, dracorune=key)
                hat = piece_in(result, 'hat')
                self.assertEqual(key, hat.dracorune['key'])
                self.assertEqual(rune['id'] if compatible else None,
                                 (hat.transcendence_rune or {}).get('id'))

    def test_an_over_on_the_same_piece_leaves_no_room_for_its_placed_exo(self):
        self.wear(rune_of_stat('vit'))
        vit = self.structure.get_stat_by_key('vit').id
        self.char.stat_overrides = pickle.dumps({self.cloak.id: {vit: 25}})
        self.char.save(update_fields=['stat_overrides'])
        result = self.swap('cloak', self.cloak)
        self.assertEqual({}, result.placed_exos)

    def test_a_legacy_ban_reads_on_the_card_and_the_solver_and_can_be_cleared(self):
        old, unknown = 910009, 910012
        bans = {old: [BANNED_TRANSCENDENCE], self.hat.id: [BANNED_DRACORUNE],
                unknown: [BANNED_TRANSCENDENCE]}
        self.char.options = pickle.dumps({ADDITION_BANS: bans})
        self.char.save(update_fields=['options'])
        with patch.dict(self.structure.legacy_item_ids, {old: self.hat.id}):
            self.wear(rune_of_stat('vit'))
            result = get_solution(self.char)
            piece_additions.card_controls(self.char, result.item_list)
            hat = piece_in(result, 'hat')
            self.assertEqual({BANNED_TRANSCENDENCE, BANNED_DRACORUNE},
                             {key for key, _label, barred in hat.addition_controls['bans']
                              if barred})
            solved_bans = fashion_action._options_for(self.char)[ADDITION_BANS]
            self.assertEqual({self.hat.id: [BANNED_DRACORUNE, BANNED_TRANSCENDENCE]}, solved_bans)
            self.assertEqual(bans, piece_additions.stored(self.char, ADDITION_BANS))
            self.assertTrue(piece_additions.bar_addition(
                self.char, self.hat.id, BANNED_TRANSCENDENCE, False))
            self.assertEqual({self.hat.id: [BANNED_DRACORUNE]},
                             piece_additions.stored(self.char, ADDITION_BANS))

    def test_a_lock_can_lift_a_ban_stored_under_the_old_id(self):
        old = 910009
        self.char.options = pickle.dumps({ADDITION_BANS: {old: [BANNED_TRANSCENDENCE]}})
        self.char.save(update_fields=['options'])
        with patch.dict(self.structure.legacy_item_ids, {old: self.hat.id}):
            piece_additions.lift_bar(self.char, self.hat.id, BANNED_TRANSCENDENCE)
        self.assertEqual({}, piece_additions.stored(self.char, ADDITION_BANS))
