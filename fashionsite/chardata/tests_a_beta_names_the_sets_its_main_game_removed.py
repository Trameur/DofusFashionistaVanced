# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A set Retro removed is as gone from the Retro beta, which has no record of its own."""
from django.test import SimpleTestCase

from chardata.retired_sets import retired_set_name, retired_sets, retired_sets_file
from fashionistapulp.structure import get_structure


class BetaRetiredSetTests(SimpleTestCase):

    def test_the_retro_beta_reads_the_retro_record(self):
        self.assertFalse(retired_sets_file('retrobeta').is_file())
        self.assertTrue(retired_sets('retro'))
        self.assertEqual(retired_sets('retro'), retired_sets('retrobeta'))
        set_id = min(retired_sets('retro'))
        self.assertEqual(retired_set_name('retro', set_id, 'fr'),
                         retired_set_name('retrobeta', set_id, 'fr'))

    def test_none_of_them_is_a_live_set_of_the_retro_beta(self):
        structure = get_structure('retrobeta')
        live = set(structure.sets_dict) | set(structure.dt_sets_dict)
        self.assertFalse(set(retired_sets('retrobeta')) & live)
