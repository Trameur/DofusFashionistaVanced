# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Whatever a beta channel serves, or when it does not answer, the live versions are listed, imported and checked first and alone."""
import contextlib
import io
import threading
import time
from unittest import mock

from django.test import SimpleTestCase

import update_all as updater

LIVE = ['dofus3', 'beta', 'dofus2', 'touch', 'retro']
BETAS = ['touchbeta', 'retrobeta']


def row(key, **fields):
    return dict({'key': key, 'current': '1.0.0', 'available': '1.0.1', 'official': '1.0.1', 'source': {},
                 'changed': True, 'warnings': [], 'error': None}, **fields)


BETA_STATES = {
    'older': {'changed': False, 'older': True},
    'equal': {'changed': False},
    'ahead': {},
    'silent': {'changed': False, 'available': None, 'error': 'timed out'},
}


def launched(state, choice, codes=(0, 0), extra=()):
    """The exit code, the keys of every run that main started, and the output."""
    rows = [row(key, **(BETA_STATES[state] if key in BETAS else {})) for key in updater.VERSIONS]
    output = io.StringIO()
    with mock.patch.object(updater, 'discover', return_value=rows), \
            mock.patch.object(updater, 'execute', side_effect=list(codes)) as execute, \
            contextlib.redirect_stdout(output):
        code = updater.main(['--versions', choice, '--images', 'no', '--yes'] + list(extra))
    return code, [call.args[1] for call in execute.call_args_list], output.getvalue()


class TheLiveVersionsRunFirstAndAloneTests(SimpleTestCase):

    def test_each_state_of_a_beta_leaves_the_live_run_whole(self):
        betas_taken = {('older', 'all'): False, ('older', 'changed'): False, ('equal', 'all'): True,
                       ('equal', 'changed'): False, ('ahead', 'all'): True, ('ahead', 'changed'): True,
                       ('silent', 'all'): False, ('silent', 'changed'): False}
        for (state, choice), taken in betas_taken.items():
            with self.subTest(state=state, choice=choice):
                code, runs, _output = launched(state, choice)
                self.assertEqual([LIVE, BETAS] if taken else [LIVE], runs)
                self.assertEqual(0, code)

    def test_a_beta_that_fails_asks_for_a_look_and_a_live_failure_keeps_its_code(self):
        for codes, expected in (((0, 1), 2), ((0, 2), 2), ((2, 1), 2), ((1, 0), 1), ((1, 1), 1), ((0, 130), 130)):
            with self.subTest(codes=codes):
                self.assertEqual(expected, launched('ahead', 'changed', codes)[0])

    def test_an_interrupted_live_run_starts_no_beta(self):
        self.assertEqual((130, [LIVE]), launched('ahead', 'changed', (130,))[:2])

    def test_a_beta_alone_is_one_run_with_its_own_code(self):
        self.assertEqual((1, [['touchbeta']]), launched('ahead', 'touchbeta', (1,))[:2])

    def test_the_list_fails_for_a_live_source_only(self):
        self.assertEqual(0, launched('silent', 'all', extra=['--list'])[0])
        rows = [row(key, error='timed out' if key == 'retro' else None) for key in updater.VERSIONS]
        with mock.patch.object(updater, 'discover', return_value=rows), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(1, updater.main(['--list']))


class ABetaChannelAnswersInTimeOrIsLeftOutTests(SimpleTestCase):

    def test_a_channel_that_hangs_is_an_error_row_after_the_limit(self):
        release = threading.Event()
        self.addCleanup(release.set)

        def probed(key, catalog=None):
            if key == 'touchbeta':
                release.wait(60)
            return row(key)

        started = time.monotonic()
        with mock.patch.object(updater, 'fetch_json', return_value={}), \
                mock.patch.object(updater, 'probe', side_effect=probed), \
                mock.patch.object(updater, 'PROBE_SECONDS', 0.2), contextlib.redirect_stdout(io.StringIO()):
            rows = {found['key']: found for found in updater.discover()}
        self.assertLess(time.monotonic() - started, 30)
        self.assertIn('No answer', rows['touchbeta']['error'])
        self.assertEqual([], [key for key, found in rows.items() if found['error'] and key != 'touchbeta'])
        self.assertEqual(LIVE + ['retrobeta'], updater.selection('changed', list(rows.values())))
