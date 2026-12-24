# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search itself obeys the caps of a worn set: MP above the cap earn nothing, so they are never paid for."""
from chardata.tests_the_solver_dresses_a_build_only_in_what_it_can_wear import _Solve

SET_NAME = "Cire Momore's Curse"
PIECES = (('amulet', 'Heavy Burden'), ('hat', "Cire's Sorrow"), ('cloak', 'Howling Souls'),
          ('belt', 'Eternal Chase'), ('ring1', 'Signet of Fate'), ('weapon', 'Claymomore'))


class ACappedStatIsCountedUpToItsCapTests(_Solve):

    def test_mp_counts_up_to_the_cap_of_the_pieces_worn(self):
        mp = self.structure.get_stat_by_key('mp').id
        caps = {pieces: cap for pieces, stat, cap in self.structure.get_set_by_name(SET_NAME).max_caps
                if stat == mp}
        for pieces in (2, 6):
            with self.subTest(pieces=pieces):
                locked = {slot: self.structure.get_item_by_name(name).id for slot, name in PIECES[:pieces]}
                model = self.solve(200, {'mp': 1000, 'vit': 1}, locked=locked)
                self.assertLessEqual(set(locked.values()), self.worn(model))
                self.assertEqual(caps[pieces], self.stat(model, 'MP'))
