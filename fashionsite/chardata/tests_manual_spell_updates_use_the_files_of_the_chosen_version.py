# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
import sys
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from chardata.tests import itemscraper_module


class ManualSpellUpdateTests(SimpleTestCase):

    def test_the_default_constants_belong_to_the_selected_game(self):
        generator = itemscraper_module('generate_damage_spells')
        for game, suffix in (('dofus3', ''), ('beta', '_beta'), ('dofus2', '_dofus2')):
            with self.subTest(game=game):
                args = generator.parse_args(['--game-version', game,
                                             '--class-json', 'transformed_class_spells%s.json' % suffix,
                                             '--spells-json', 'transformed_spells%s.json' % suffix])
                expected = Path('fashionistapulp/fashionistapulp/dofus_constants%s.py' % suffix)
                self.assertEqual(expected, args.constants)
                self.assertIsNone(generator._paths_match_version(args))

    def test_beta_cannot_write_live_constants_even_with_both_beta_inputs(self):
        generator = itemscraper_module('generate_damage_spells')
        args = generator.parse_args(['--game-version', 'beta', '--class-json', 'transformed_class_spells_beta.json',
                                     '--spells-json', 'transformed_spells_beta.json',
                                     '--constants', 'dofus_constants.py'])
        self.assertIn('--constants', generator._paths_match_version(args))

    def test_the_spell_extractor_requires_a_tag(self):
        reader = itemscraper_module('get_spells')
        errors = io.StringIO()
        with redirect_stderr(errors), self.assertRaises(SystemExit) as stopped:
            reader.parse_args([])
        self.assertEqual(2, stopped.exception.code)
        self.assertIn('--tag', errors.getvalue())
        self.assertEqual('3.6.10.10', reader.parse_args(['--tag', '3.6.10.10']).tag)

    def test_a_monster_update_without_a_tag_stops_before_reading_any_dump(self):
        reader = itemscraper_module('store_monster_spells')
        errors = io.StringIO()
        with mock.patch.object(sys, 'argv', ['store_monster_spells.py', '--game-version', 'dofus2']), \
                mock.patch.object(reader.os, 'listdir', return_value=[]), redirect_stderr(errors), \
                self.assertRaises(SystemExit) as stopped:
            reader.main()
        self.assertEqual(2, stopped.exception.code)
        self.assertIn('--tag', errors.getvalue())
