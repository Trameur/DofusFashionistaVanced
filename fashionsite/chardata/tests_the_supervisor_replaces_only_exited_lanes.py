from unittest.mock import call, patch

from django.test import TestCase

import supervise_web


class SupervisorTests(TestCase):
    def setUp(self):
        self.system = self.enterContext(patch.object(supervise_web, 'os'))
        self.clock = self.enterContext(patch.object(supervise_web, 'time'))
        self.signals = self.enterContext(patch.object(supervise_web, 'signal'))
        self.system.environ = {}
        self.system.posix_spawnp.return_value = 10
        self.system.posix_spawn.side_effect = [20, 21, 22]
        self.system.waitstatus_to_exitcode.side_effect = lambda value: value

    def test_a_crash_delays_only_that_lane_and_stop_waits_for_both(self):
        events = iter([(0, 0), (20, 1), (0, 0), (0, 0), (0, 0),
                       (10, 0), (0, 0), (21, 0), (22, 0)])
        self.clock.monotonic.side_effect = [0, 1, 5, 6, 7, 8]

        def wait(*args):
            event = next(events)
            if self.clock.sleep.call_count == 2:
                self.assertEqual(self.system.posix_spawn.call_count, 2)
            if self.clock.sleep.call_count == 3:
                stop = self.signals.signal.call_args_list[0].args[1]
                stop(self.signals.SIGTERM, None)
            return event

        self.system.waitpid.side_effect = wait
        self.assertEqual(supervise_web.supervise(2, ['gunicorn']), 0)
        self.assertEqual([spawn.args[1][-1] for spawn in self.system.posix_spawn.call_args_list],
                         ['0', '1', '0'])
        self.assertEqual(self.system.kill.call_args_list,
                         [call(pid, self.signals.SIGTERM) for pid in (10, 21, 22)])
        self.assertEqual(self.system.waitpid.call_count, 9)

    def test_losing_gunicorn_stops_the_lanes_and_preserves_its_exit_code(self):
        self.system.waitpid.side_effect = [(0, 0), (10, 3), (0, 0), (20, 0), (21, 0)]
        self.clock.monotonic.return_value = 15
        self.assertEqual(supervise_web.supervise(2, ['gunicorn']), 3)
        self.assertEqual(self.system.kill.call_args_list,
                         [call(pid, self.signals.SIGTERM) for pid in (20, 21)])
