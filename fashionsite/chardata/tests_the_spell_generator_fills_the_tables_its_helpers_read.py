# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Launched as the updates launch it, the damage spell generator runs as the module ap_given_back imports: the Rogue bombs were read from an empty table otherwise."""
import runpy
import warnings
from unittest import mock

from django.test import SimpleTestCase

from itemscraper import ap_given_back, generate_damage_spells


class GeneratorLaunchTests(SimpleTestCase):

    def test_ap_given_back_reads_the_imported_generator(self):
        self.assertIs(generate_damage_spells, ap_given_back.gd.gds)

    def test_running_the_module_calls_the_imported_main(self):
        with mock.patch.object(generate_damage_spells, 'main', return_value=0) as main, \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as left:
            warnings.simplefilter('ignore', RuntimeWarning)
            runpy.run_module('itemscraper.generate_damage_spells', run_name='__main__')
        main.assert_called_once_with()
        self.assertEqual(0, left.exception.code)
