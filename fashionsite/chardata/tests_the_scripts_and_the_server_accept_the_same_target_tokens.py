# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The token regex of the spells page script accepts and refuses exactly the monster, build and typed-target tokens the server reads; the compare page takes a typed target from its link."""
import itertools
import json
import re
import shutil
import subprocess
from pathlib import Path

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.targets import BUILD_TOKEN, CUSTOM_TOKEN, TOKEN, TARGET_VERSIONS, read_target
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix

TEMPLATE = Path(__file__).parent / 'templates' / 'chardata' / 'spells.html'
LITERAL = re.compile(r'var TARGET_TOKEN = /(.*)/;')
GOOD = 'c15.-20.35.60.0_0.0.0.0.0_0_0_6000_m'
VALID = [
    'm1.1', 'm4294967295.999', 'b1', 'b9999999999', 'bsabc', 'bsA-b_c.d',
    GOOD, 'c0.0.0.0.0_0.0.0.0.0_0_0_0_p', 'c-999.999.-1.1.0_-9999.9999.0.-1.5_-9999_9999_99999999_p',
    'c0.0.0.0.0_0.0.0.0.0_-5_-5_1_m',
]
INVALID = [
    '', 'c', 'x1.1', 'm0.1', 'm1.0', 'm1', 'b0', 'bs', 'b01', 'c15', GOOD + '\n', '\n' + GOOD, ' ' + GOOD,
    GOOD + ' ', GOOD + 'x', GOOD.upper(), GOOD[:-2], GOOD[:-1], GOOD[:-1] + 'x', GOOD[:-1] + 'M',
    'c15.-20.35.60_0.0.0.0.0_0_0_6000_m', 'c15.-20.35.60.0.1_0.0.0.0.0_0_0_6000_m',
    'c15.-20.35.60.0_0.0.0.0_0_0_6000_m', 'c15.-20.35.60.0_0.0.0.0.0.0_0_0_6000_m',
    'c015.-20.35.60.0_0.0.0.0.0_0_0_6000_m', 'c-0.0.0.0.0_0.0.0.0.0_0_0_0_m',
    'c1000.0.0.0.0_0.0.0.0.0_0_0_0_m', 'c-1000.0.0.0.0_0.0.0.0.0_0_0_0_m',
    'c0.0.0.0.0_10000.0.0.0.0_0_0_0_m', 'c0.0.0.0.0_-10000.0.0.0.0_0_0_0_m',
    'c0.0.0.0.0_0.0.0.0.0_10000_0_0_m', 'c0.0.0.0.0_0.0.0.0.0_0_-10000_0_m',
    'c0.0.0.0.0_0.0.0.0.0_0_0_100000000_m', 'c0.0.0.0.0_0.0.0.0.0_0_0_-1_m',
    'c0.0.0.0.0_0.0.0.0.0_0_0_01_m', 'c0.0.0.0.0_0.0.0.0.0_0_0_0_',
    'c0.0.0.0.0_0.0.0.0.0_0_0_0_mp', 'c0.0.0.0.0_0.0.0.0.0_0_0_0', 'c+1.0.0.0.0_0.0.0.0.0_0_0_0_m',
    'c1.5.0.0_0.0.0.0.0_0_0_0_m', 'c0.0.0.0.0__0.0.0.0.0_0_0_0_m', 'c0.0.0.0.0_0.0.0.0.0_0_0_0_m_',
]


def _script_pattern():
    found = LITERAL.search(TEMPLATE.read_text(encoding='utf-8'))
    assert found, 'TARGET_TOKEN is not in the template'
    return found.group(1)


def _server_accepts(value):
    return any(pattern.fullmatch(value) for pattern in (TOKEN, BUILD_TOKEN, CUSTOM_TOKEN))


class TheTokenRegexTests(SimpleTestCase):

    def setUp(self):
        self.script = re.compile(_script_pattern())

    def _corpus(self):
        mixed = [first + second for first, second in itertools.product(VALID[:4], ('', '\n'))]
        return VALID + INVALID + mixed

    def test_the_script_accepts_and_refuses_what_the_server_does(self):
        for value in self._corpus():
            with self.subTest(token=value):
                self.assertEqual(_server_accepts(value), bool(self.script.fullmatch(value)))

    def test_every_valid_sample_is_read_by_the_script_and_every_invalid_one_is_not(self):
        for value in VALID:
            with self.subTest(token=value):
                self.assertTrue(self.script.fullmatch(value))
        for value in INVALID:
            with self.subTest(token=value):
                self.assertFalse(self.script.fullmatch(value))

    def test_the_javascript_engine_reads_the_literal_the_same_way(self):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        program = ('const re = new RegExp(process.argv[1]);'
                   'const values = JSON.parse(process.argv[2]);'
                   'process.stdout.write(JSON.stringify(values.map(v => re.test(v))));')
        values = self._corpus()
        done = subprocess.run([node, '-e', program, _script_pattern(), json.dumps(values)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(0, done.returncode, done.stderr)
        for value, answer in zip(values, json.loads(done.stdout)):
            with self.subTest(token=value):
                self.assertEqual(_server_accepts(value), answer)

    def test_the_typed_alternative_is_the_servers_own_pattern(self):
        rows = r'(?:0|-?[1-9][0-9]{0,2})(?:\.(?:0|-?[1-9][0-9]{0,2})){4}'
        self.assertIn(rows, _script_pattern())
        self.assertIn(rows.replace('{0,2}', '{0,3}'), _script_pattern())
        self.assertIn('_(?:0|[1-9][0-9]{0,7})_[mp]', _script_pattern())

    def test_the_build_token_is_still_the_second_group_of_the_script(self):
        self.assertIn('|' + BUILD_TOKEN.pattern[1:-1] + ')$', _script_pattern() + '$')


class TheCompareLinkTests(TestCase):

    def setUp(self):
        self.owner = User.objects.create_user('comparecustom', 'cc@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _compare(self, version, token):
        first = _make_build(self.owner, version, 'First-%s' % version)
        second = _make_build(self.owner, version, 'Second-%s' % version, 'Cra')
        return self.client.get('%s/compare_sets/%d/%d/?target=%s' % (
            _prefix(version), first.pk, second.pk, token))

    def test_every_version_with_targets_casts_both_sets_on_a_typed_target_from_the_link(self):
        for version in TARGET_VERSIONS:
            response = self._compare(version, GOOD)
            body = response.content.decode('utf-8')
            with self.subTest(version=version):
                self.assertEqual(200, response.status_code)
                self.assertEqual({'name': 'Custom target', 'token': GOOD},
                                 response.context['best_turn_target'])
                self.assertEqual(2, len(response.context['best_turn_by_char']))
                self.assertIn('<b>Best turn (Custom target)</b>', body)
                self.assertIn('>Target: Custom target<', body)
                self.assertRegex(body, r'<input[^>]*name="target"[^>]*value="%s"' % GOOD)

    def test_a_malformed_typed_target_is_dropped_like_any_other_bad_token(self):
        response = self._compare('dofus3', GOOD[:-2])
        body = response.content.decode('utf-8')
        self.assertEqual(200, response.status_code)
        self.assertNotIn('best_turn_target', response.context)
        self.assertIn('>Target: none (raw damage)<', body)
        self.assertIn('<b>Best turn</b>', body)

    def test_the_link_reads_what_the_server_reads_for_each_version(self):
        for version in TARGET_VERSIONS:
            target, refused = read_target(version, GOOD)
            with self.subTest(version=version):
                self.assertEqual('', refused)
                self.assertEqual('custom', target.kind)
