# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import TestCase

from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _function, _read
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class QueueAnnouncementTests(TestCase):

    def test_the_label_live_region_and_bar_wait_for_a_running_poll(self):
        page = _read('templates', 'chardata', 'long_search_wait_body.html')
        functions = '\n'.join(_function(page, name) for name in ('fillIn', 'draw', 'later', 'poll', 'missed'))
        steps = run_script(self, functions + """
            var label = {}, status = {}, line = {}, fill = {style: {}}, bar = {
                setAttribute(key, value) { this[key] = value; }
            };
            var facts, seenAt, misses = 0, polls = 0, fast = false, waits = [], results = [];
            var queuedText = 'Ahead %(ahead)s', keepText = 'Keep', searchingText = 'Time %(elapsed)s';
            var running = 'Running', resultUrl = '/result', stateUrl = '/state', Date = {now: () => 10};
            var setTimeout = (fn, delay) => waits.push(delay);
            window.location = {replace(url) { results.push(url); }};
            for (var [state, ahead] of [['queued', 1], ['queued', 0], ['running', 0], ['done', 0]]) {
                var data = {state: state, ahead: ahead, budget: 60, elapsed: 2};
                var fetch = window.fetch = async () => ({ok: true, json: () => data});
                poll();
                await flush();
                if (state !== 'done') {
                    results.push([label.textContent, status.textContent, bar['aria-valuetext'],
                                  bar['aria-valuenow'], waits.pop()]);
                }
            }
            return results;
        """)
        self.assertEqual([['Ahead 1', 'Ahead 1', 'Ahead 1', 0, 4000],
                          ['Ahead 0', 'Ahead 0', 'Ahead 0', 0, 1000],
                          ['Time 2', 'Running', 'Time 2', 2, 4000], '/result'], steps)
