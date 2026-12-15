# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Locking a piece keeps the transcendence rune and the exo its solve put there, the player may pick another one, the locks reach the solver only when set, and they leave with the piece."""

import pickle

from chardata.dracorune_fixtures import OPTIONS, eligible_items, structure
from chardata.inclusions_view import lock_section_state
from chardata.lock_forbid import set_item_included, the_build_can_wear
from chardata.models import Char
from chardata.options import set_options
from chardata.piece_additions import fitting_exos, fitting_runes
from chardata.tests_locking_a_draconized_slot_locks_its_rune import WEARER, _Locks, key_of
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.modelresult import ModelResultMinimal


class _Additions(_Locks):

    def setUp(self):
        super().setUp()
        self.hat, self.other_hat = self.takers('Hat', 2)
        self.cloak, = self.takers('Cloak', 1)
        self.rune = fitting_runes('beta', self.hat)[0]['id']
        self.other_rune = fitting_runes('beta', self.hat)[1]['id']
        self.exo = fitting_exos('beta', self.hat)[0]

    def takers(self, type_name, count):
        found = []
        for item in eligible_items(type_name):
            if (item.level <= 200 and structure().get_item_by_name(item.name).id == item.id
                    and len(fitting_runes('beta', item)) > 1 and fitting_exos('beta', item)
                    and the_build_can_wear(WEARER, item)):
                found.append(item)
            if len(found) == count:
                return found
        self.fail('no %s takes a rune and an exo' % type_name)

    def solved(self, transcendences=None, exos=None, version='beta'):
        minimal = ModelResultMinimal(
            {'hat': self.hat.id, 'cloak': self.cloak.id},
            {'options': dict(OPTIONS), 'char_level': 200,
             'base_stats_by_attr': {name: 0 for name, _key in STATS_NAMES}}, None)
        minimal.transcendences = transcendences
        minimal.placed_exos = exos
        char = self.char(version=version)
        char.minimal_solution = pickle.dumps(minimal)
        char.save()
        return char

    def post(self, char, **fields):
        return self.client.post('/beta/setpieceadditions/%d/' % char.id, fields)


class LockingAPieceKeepsItsSolvedAdditionsTests(_Additions):

    def test_locking_a_transcended_piece_stores_its_rune(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        self.assertEqual(200, self.lock(char, 'hat', self.hat).status_code)
        self.assertEqual({'hat': self.rune}, self.blob(char)['transcendence_locks'])

    def test_locking_a_piece_with_a_placed_exo_stores_the_exo(self):
        exo = fitting_exos('beta', self.cloak)[0]
        char = self.solved(exos={'cloak': (self.cloak.id, exo)})
        self.lock(char, 'cloak', self.cloak)
        self.assertEqual({'cloak': exo}, self.blob(char)['exo_locks'])

    def test_locking_a_plain_piece_stores_nothing(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        before = char.options
        self.lock(char, 'cloak', self.cloak)
        self.assertEqual(before, Char.objects.get(id=char.id).options)

    def test_unlocking_or_changing_the_piece_drops_the_locks(self):
        char = self.solved({'hat': (self.hat.id, self.rune)})
        self.lock(char, 'hat', self.hat)
        self.lock(char, 'hat', self.hat, locked=False)
        self.assertNotIn('transcendence_locks', self.blob(char))
        self.lock(char, 'hat', self.hat)
        set_item_included(Char.objects.get(id=char.id), self.other_hat.id, 'hat', True)
        self.assertNotIn('transcendence_locks', self.blob(char))


class PickingTheAdditionOfALockedPieceTests(_Additions):

    def locked(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        return char

    def test_the_player_picks_and_clears_the_rune(self):
        char = self.locked()
        self.assertEqual(200, self.post(char, slot='hat', item_id=self.hat.id,
                                        transcendence=self.other_rune).status_code)
        self.assertEqual({'hat': self.other_rune}, self.blob(char)['transcendence_locks'])
        self.post(char, slot='hat', item_id=self.hat.id, transcendence='')
        self.assertNotIn('transcendence_locks', self.blob(char))

    def test_an_exo_replaces_the_rune_of_its_piece_and_the_rune_the_exo(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        self.post(char, slot='hat', item_id=self.hat.id, exo=self.exo)
        self.assertEqual({'hat': self.exo}, self.blob(char)['exo_locks'])
        self.assertNotIn('transcendence_locks', self.blob(char))
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        self.assertEqual({'hat': self.rune}, self.blob(char)['transcendence_locks'])
        self.assertNotIn('exo_locks', self.blob(char))

    def test_a_piece_that_is_not_locked_or_a_rune_that_does_not_fit_is_refused(self):
        char = self.locked()
        too_big = [rune for rune in fitting_runes('beta', self.cloak)
                   if rune['id'] not in {fit['id'] for fit in fitting_runes('beta', self.hat)}]
        refused = [dict(slot='cloak', item_id=self.cloak.id, transcendence=self.rune),
                   dict(slot='hat', item_id=self.other_hat.id, exo=self.exo),
                   dict(slot='hat', item_id=self.hat.id, exo='vit'),
                   dict(slot='hat', item_id=self.hat.id, transcendence='rune'),
                   dict(slot='hat', item_id='x', exo=self.exo)]
        if too_big:
            refused.append(dict(slot='hat', item_id=self.hat.id, transcendence=too_big[0]['id']))
        for fields in refused:
            with self.subTest(fields=fields):
                self.assertEqual(400, self.post(char, **fields).status_code)
        self.assertNotIn('transcendence_locks', self.blob(char))
        self.assertNotIn('exo_locks', self.blob(char))

    def test_the_locks_reach_the_solver_and_count_in_the_runes(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        options = self.solver_options(char)
        self.assertEqual({'hat': self.rune}, options['transcendence_locks'])
        self.assertEqual(1, options['transcendence'])

    def test_a_build_without_locks_sends_the_solver_the_same_options(self):
        char = self.locked()
        options = self.solver_options(char)
        for key in ('transcendence_locks', 'exo_locks', 'addition_bans'):
            self.assertNotIn(key, options)
        self.post(char, slot='hat', item_id=self.hat.id, exo=self.exo)
        self.assertNotEqual(key_of(options), key_of(self.solver_options(char)))

    def test_saving_the_options_keeps_the_locks_of_pieces_still_locked(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        char = Char.objects.get(id=char.id)
        set_options(char, dict(OPTIONS))
        self.assertEqual({'hat': self.rune}, self.blob(char)['transcendence_locks'])

    def test_a_stale_lock_is_dropped_when_the_options_are_saved(self):
        char = self.locked()
        options = self.blob(char)
        options['transcendence_locks'] = {'hat': -5, 'cloak': self.rune}
        options['exo_locks'] = {'hat': 'vit'}
        char.options = pickle.dumps(options)
        char.save()
        set_options(char, dict(OPTIONS))
        self.assertNotIn('transcendence_locks', self.blob(char))
        self.assertNotIn('exo_locks', self.blob(char))

    def test_the_lock_section_names_the_kept_rune_and_exo_under_the_piece(self):
        char = self.locked()
        self.post(char, slot='hat', item_id=self.hat.id, exo=self.exo)
        pieces = lock_section_state(Char.objects.get(id=char.id))['pieces']
        self.assertEqual(1, len(pieces['hat']['addition_labels']))
        self.assertIn('Exo', pieces['hat']['addition_labels'][0])
        self.post(char, slot='hat', item_id=self.hat.id, transcendence=self.rune)
        pieces = lock_section_state(Char.objects.get(id=char.id))['pieces']
        self.assertIn('+', pieces['hat']['addition_labels'][0])
        self.assertIsNone(pieces['cloak'])
