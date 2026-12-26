from unittest.mock import call

from django.test import TestCase

import supervise_web
from chardata import tests_the_supervisor_replaces_only_exited_lanes as lanes


class LaneCleanupTests(TestCase):
    setUp = lanes.SupervisorTests.setUp

    def test_group_cleanup_follows_exit_and_precedes_replacement(self):
        self.system.waitpid.side_effect = [(0, 0), (20, 9), (0, 0), (10, 0), (0, 0), (21, 0)]
        self.clock.monotonic.side_effect = [0, 1, 6, 7]
        self.system.killpg.side_effect = [None, ProcessLookupError()]
        self.assertEqual(0, supervise_web.supervise(1, ['gunicorn']))
        spawns = self.system.posix_spawn.call_args_list
        self.assertEqual([0, 0], [spawn.kwargs['setpgroup'] for spawn in spawns])
        self.assertEqual([call(20, self.signals.SIGKILL), call(21, self.signals.SIGKILL)],
                         self.system.killpg.call_args_list)
        self.system.kill.assert_called_once_with(21, self.signals.SIGTERM)
        events = [name for name, args, kwargs in self.system.method_calls
                  if name in ('posix_spawn', 'killpg', 'kill')]
        self.assertEqual(['posix_spawn', 'killpg', 'posix_spawn', 'kill', 'killpg'], events)
