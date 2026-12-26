import contextlib
import io
from pathlib import Path
import sys
import tempfile
from unittest import mock

from django.test import TestCase

from chardata import tests_an_import_from_the_client_asks_no_other_source as imports


TAG = '9.4.3.2'
PIPELINES = ((imports.update_data, 'set_version'), (imports.update_data_beta, 'set_beta_version'),
             (imports.update_data_dofus2, 'set_dofus2_version'))


class DataVersionTests(TestCase):
    steps = imports.AnImportFromTheClientTests.steps

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        data = self.root / 'fashionistapulp' / 'fashionistapulp'
        data.mkdir(parents=True)
        for version in ('beta', 'dofus2'):
            (data / ('dofus_constants_%s.py' % version)).touch()

    def pipeline(self, module, setter, *flags, failure=None):
        events = []
        commands = {}

        def step(label, command, cwd=None):
            events.append(label)
            commands[label] = command
            return label != failure, []

        def publish(version):
            events.append(('published', version))
            return version

        argv = ['pipeline', '--community-sources', '--version', TAG, *flags]
        with mock.patch.multiple(module, ROOT=self.root, ITEMSCRAPER=self.root / 'itemscraper',
                                 run_step=step), mock.patch.object(module, setter, publish), \
                mock.patch.object(sys, 'argv', argv), contextlib.redirect_stdout(io.StringIO()):
            if failure:
                with self.assertRaises(SystemExit) as stopped:
                    module.main()
                self.assertEqual(1, stopped.exception.code)
            else:
                module.main()
        return commands, events

    def test_only_a_verified_data_run_calls_the_setter_and_it_calls_it_last(self):
        for module, setter in PIPELINES:
            with self.subTest(script=module.__name__):
                for flag, failure in (('--images-only', None), ('--skip-images', 'verify/rebuild')):
                    commands, events = self.pipeline(module, setter, flag, failure=failure)
                    self.assertEqual(list(commands), events)
                commands, events = self.pipeline(module, setter, '--skip-images')
                self.assertEqual([*commands, ('published', TAG)], events)

    def test_the_live_equipment_dump_reads_the_characteristics_of_the_requested_patch(self):
        import max_effects

        commands = self.steps(*PIPELINES[0], '--community-sources', '--version', TAG, '--skip-images')
        self.assertIn('characteristics.json', commands['data/download'])
        dump = commands['items/dump']
        raw = self.root / 'itemscraper' / 'raw' / TAG
        raw.mkdir(parents=True)
        (raw / 'characteristics.json').write_text(
            '{"references":{"RefIds":[{"data":{"id":5,"keyword":"actionPoints"}}]}}', encoding='utf-8')
        self.assertEqual(str(raw), dump[dump.index('--raw-dir') + 1])
        mapping = max_effects.load_cap_stats(dump[dump.index('--raw-dir') + 1])
        self.assertEqual([('AP', 7)], max_effects.max_caps([[5, 7, 'Max.']], *mapping))

    def test_the_spell_generators_receive_the_tag_before_it_is_installed(self):
        import generate_damage_spells as damage

        raw = self.root / 'itemscraper' / 'raw' / TAG
        raw.mkdir(parents=True)
        (raw / 'bomb_spells.json').write_text('[{"id":91,"explodSpellId":32}]', encoding='utf-8')
        for module, setter in PIPELINES[1:]:
            with self.subTest(script=module.__name__), mock.patch.object(module, 'ROOT', self.root), \
                    mock.patch.object(sys, 'path', list(sys.path)), \
                    mock.patch.object(damage, '__file__', str(self.root / 'itemscraper' / 'damage.py')):
                commands = self.steps(module, setter, '--community-sources', '--version', TAG, '--skip-images')
                for label in ('spells/constants', 'spells/reference'):
                    command = commands[label]
                    self.assertEqual(TAG, command[command.index('--tag') + 1])
                command = commands['spells/constants']
                key = command[command.index('--game-version') + 1]
                self.assertEqual({91: 32}, damage._bomb_spells(key, command[command.index('--tag') + 1]))

    def test_the_dofus2_effect_rows_come_from_the_requested_patch(self):
        import generate_damage_spells as damage

        raw = self.root / 'itemscraper' / 'raw' / TAG
        raw.mkdir(parents=True)
        (raw / 'spell_levels.json').write_text('[{"effects":[{"effectUid":17}]}]', encoding='utf-8')
        with mock.patch.object(sys, 'path', list(sys.path)), \
                mock.patch.object(damage, '__file__', str(self.root / 'itemscraper' / 'damage.py')):
            self.assertEqual([{'effectUid': 17}], damage._dofus2_effect_rows('dofus2', TAG))
