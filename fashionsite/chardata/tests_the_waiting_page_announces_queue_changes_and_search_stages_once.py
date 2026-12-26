# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The shared loading panel announces changes in the search, never its ticking clock."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class SearchProgressTests(SimpleTestCase):
    _node = scripts.FailedChangeTests._node

    def test_the_bar_has_a_name_and_the_live_region_is_outside_the_timer(self):
        page = scripts._read('templates', 'chardata', 'loading.html')
        bar = re.search(r'<div\b[^>]*role="progressbar"[^>]*>', page).group()
        self.assertIn('aria-labelledby="loading-title"', bar)
        self.assertRegex(page, r'<h3\b[^>]*id="loading-title"')
        self.assertNotIn('aria-live', bar)
        label = re.search(r'<div\b[^>]*class="loading-progress-label"[^>]*></div>', page).group()
        self.assertNotIn('aria-live', label)
        self.assertNotIn('role="status"', label)
        status = re.findall(r'<div\b[^>]*role="status"[^>]*></div>', page)
        self.assertEqual(1, len(status))
        self.assertIn('class="loading-status"', status[0])

    def test_polls_wait_estimates_and_seconds_do_not_repeat_an_announcement(self):
        page = scripts._read('templates', 'chardata', 'long_search_wait_body.html')
        functions = '\n'.join(scripts._function(page, name) for name in ('fillIn', 'show', 'draw'))
        self.assertEqual([['Ahead 2', 'Ahead 1', 'Ahead 0', 'Running', 'Almost done'], 'Time 2'], self._node("""
            var messages = [], status, label, bar, fill, line, facts, seenAt = 0, clock = 0;
            var Date = {now: () => clock}, keepText = 'Keep', shorterText = '', effortText = '';
            var queuedText = 'Ahead %(ahead)s', waitText = 'Wait %(minutes)s';
            var searchingText = 'Time %(elapsed)s', running = 'Running', almostDone = 'Almost done';
            var live = {get textContent() { return messages[messages.length - 1]; },
                        set textContent(value) { messages.push(value); }};
            var nodes = {'.loading': {style: {}}, '.loading-status': live,
                         '.loading-progress-label': {parentNode: {insertBefore() {}}}};
            var document = {querySelector: name => nodes[name], createElement: () => ({})};
        """ + functions + """
            show();
            facts = {state: 'queued', ahead: 2, wait: 150};
            draw(); draw();
            facts.wait = 60; draw();
            facts.ahead = 1; draw(); draw();
            facts.ahead = 0; draw(); draw();
            facts = {state: 'running', budget: 2, elapsed: 0};
            draw(); clock = 1000; draw(); clock = 2000; draw();
            var timer = label.textContent;
            facts = {state: 'running', budget: 2, elapsed: 2};
            seenAt = clock; draw(); clock = 3000; draw(); clock = 4000; draw();
            console.log(JSON.stringify([messages, timer]));"""))
