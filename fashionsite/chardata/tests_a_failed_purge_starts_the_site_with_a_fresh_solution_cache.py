import os
import subprocess
from pathlib import Path
from unittest import skipUnless
from unittest.mock import patch

from django.test import TestCase

from chardata import fashion_action, wakfu_solution
from chardata.solution_memory import DatabaseSolutionMemory
from chardata.tests_a_deploy_forgets_the_memoized_solves import ENTRYPOINT
from chardata.tests_a_search_stopped_on_time_can_go_on import _Keyed
from chardata.tests_the_wakfu_data_pack_installs_whole_or_not_at_all import BASH
from chardata.wakfu_solution_for_tests import ResultPageCase


class CachePurgeTests(TestCase):
    @skipUnless(BASH, 'the entrypoint needs a shell')
    def test_a_late_success_stops_the_retries_and_failure_still_reaches_startup(self):
        script = Path(ENTRYPOINT).read_text(encoding='utf-8')
        purge = script[script.index('echo "Forgetting memoized'):script.index('echo "Collecting')]
        stubs = """
set -e
attempts=0
date() { echo 100; }
sleep() { echo "sleep $1"; }
timeout() { shift 3; "$@"; }
python() {
    if [ "$1" = -c ]; then echo fresh; return; fi
    [ "$2" = clear_solution_cache ] || exit 80
    attempts=$((attempts + 1))
    [ "$attempts" = "$success" ]
}
success=$1
"""
        for success, calls, boot in ((1, 1, ''), (3, 3, ''), (0, 5, 'fresh')):
            with self.subTest(success=success):
                result = subprocess.run(
                    [BASH, '-c', stubs + purge + 'echo "start $attempts/$_SOLUTION_CACHE_BOOT"',
                     'entrypoint', str(success)], capture_output=True, timeout=10, text=True)
                self.assertEqual(0, result.returncode, result.stderr)
                self.assertEqual(calls - 1, result.stdout.count('sleep 15'))
                self.assertEqual('start %d/%s' % (calls, boot), result.stdout.splitlines()[-1])

    def test_only_the_new_dofus_answers_are_shared_after_a_failed_purge(self):
        asked = _Keyed()
        memory = DatabaseSolutionMemory()
        old = ('Infeasible', None, None)
        new = ('Not Solved', None, None)
        memory.get(asked)
        memory.put(asked, old)
        self.assertEqual(old, memory.get(asked))
        with patch.dict(os.environ, _SOLUTION_CACHE_BOOT='birch'):
            self.assertIsNone(memory.get(asked))
            memory.put(asked, new)
            self.assertEqual(new, DatabaseSolutionMemory().get(asked))
            with patch.object(fashion_action, 'MEMORY', memory):
                fashion_action._overwrite_memory(asked, old)
            self.assertEqual(old, memory.get(asked))
        with patch.dict(os.environ, _SOLUTION_CACHE_BOOT='ash'):
            self.assertIsNone(memory.get(asked))
        self.assertEqual(old, memory.get(asked))


class WakfuCacheTests(ResultPageCase):
    def test_a_new_boot_ignores_both_kinds_of_wakfu_answers(self):
        memory = wakfu_solution.MEMORY
        for kind in (wakfu_solution.SEARCH, wakfu_solution.CLOSEST):
            with self.subTest(kind=kind):
                memory.keep_better(self.stored.key, self.stored, kind)
                self.assertIsNotNone(memory.get(self.stored.key, kind))
                with patch.dict(os.environ, _SOLUTION_CACHE_BOOT='maple'):
                    self.assertIsNone(memory.get(self.stored.key, kind))
                    memory.keep_better(self.stored.key, self.stored, kind)
                    self.assertEqual(self.stored.key, memory.get(self.stored.key, kind).key)
