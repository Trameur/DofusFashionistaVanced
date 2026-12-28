# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Picking a rune or an exo for a locked piece answers with the name of the other piece whose lock it removed."""

import json

from chardata.piece_additions import exo_option_label, fitting_exos, fitting_runes
from chardata.tests_a_locked_piece_keeps_the_rune_and_exo_picked_for_it import _Additions


class TheRemovedLockIsNamedTests(_Additions):

    def locked(self):
        char = self.solved()
        self.lock(char, 'hat', self.hat)
        self.lock(char, 'cloak', self.cloak)
        return char

    def exo_of_both(self):
        return next(exo for exo in fitting_exos('beta', self.hat) if exo in fitting_exos('beta', self.cloak))

    def test_an_exo_moved_to_another_piece_names_the_first_one(self):
        char, exo = self.locked(), self.exo_of_both()
        first = self.post(char, slot='hat', item_id=self.hat.id, exo=exo)
        self.assertEqual(b'ok', first.content)
        second = self.post(char, slot='cloak', item_id=self.cloak.id, exo=exo)
        self.assertEqual({'cloak': exo}, self.blob(char)['exo_locks'])
        self.assertEqual('Lock removed: %s (Exo %s)' % (self.hat.name, exo_option_label(exo)),
                         json.loads(second.content)['message'])

    def test_a_change_on_the_same_piece_or_of_another_stat_says_nothing(self):
        char, exo = self.locked(), self.exo_of_both()
        self.post(char, slot='hat', item_id=self.hat.id, exo=exo)
        for fields in (dict(slot='hat', item_id=self.hat.id, exo=''),
                       dict(slot='hat', item_id=self.hat.id, transcendence=self.rune),
                       dict(slot='cloak', item_id=self.cloak.id, exo=exo)):
            with self.subTest(fields=fields):
                self.assertEqual(b'ok', self.post(char, **fields).content)
