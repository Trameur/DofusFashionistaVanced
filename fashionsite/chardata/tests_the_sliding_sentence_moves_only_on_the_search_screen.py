# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The sentence of the search screen starts with the screen, runs once however often it is shown, and stops when the reader comes back."""
import re

from django.test import SimpleTestCase

from chardata import tests_a_failed_theme_or_swap_box_change_is_said as scripts


class TheSentenceFollowsTheScreenTests(SimpleTestCase):

    _node = scripts.FailedChangeTests._node

    def test_nothing_moves_before_the_screen_shows_nor_after_the_reader_comes_back(self):
        page = scripts._read('templates', 'chardata', 'loading.html')
        script = page[page.index('<script>') + len('<script>'):page.rindex('</script>')]
        script = re.sub(r'{%.*?%}', '', script)
        opener = scripts._function(scripts._read('templates', 'chardata', 'base.html'), 'loadingAndRunUnchecked')
        self.assertEqual({'hidden': 0, 'shown': 1, 'shown_twice': 1, 'back': 0, 'again': 1}, self._node("""
            var moving = new Set(), next = 0, onPageShow;
            function setInterval(_tick, wait) { next += 1; if (wait < 1000) { moving.add(next); } return next; }
            function clearInterval(id) { moving.delete(id); }
            function getRandomSentence() { return 'sentence'; }
            function interpolate(text) { return text; }
            var window = {addEventListener(name, handler) { if (name === 'pageshow') { onPageShow = handler; } }};
            var nodes = {length: 1, each(run) { run.call(nodes); return nodes; }, width: () => 100,
                         offset: () => ({top: 0})};
            ['attr', 'children', 'css', 'data', 'hide', 'scrollTop', 'show', 'text'].forEach(name => {
                nodes[name] = () => nodes;
            });
            var $ = () => nodes;
        """ + opener + script + """
            var seen = {hidden: moving.size};
            loadingAndRunUnchecked(); seen.shown = moving.size;
            loadingAndRunUnchecked(); seen.shown_twice = moving.size;
            onPageShow({persisted: true}); seen.back = moving.size;
            loadingAndRunUnchecked(); seen.again = moving.size;
            console.log(JSON.stringify(seen));"""))

    def test_the_waiting_page_of_a_search_starts_it(self):
        page = scripts._read('templates', 'chardata', 'long_search_wait_body.html')
        self.assertEqual(['show', 'draw', 'poll', 'sentence'], self._node("""
            var seen = [], window = {startMarquee() { seen.push('sentence'); }};
            function show() { seen.push('show'); }
            function draw() { seen.push('draw'); }
            function poll() { seen.push('poll'); }
            function setInterval() {}
        """ + scripts._function(page, 'start') + """
            start();
            console.log(JSON.stringify(seen));"""))

    def test_the_waiting_page_still_follows_the_search_when_the_sentence_cannot_start(self):
        page = scripts._read('templates', 'chardata', 'long_search_wait_body.html')
        self.assertEqual(['show', 'draw', 'poll'], self._node("""
            var seen = [], window = {startMarquee() { throw new TypeError('no jQuery'); }};
            function show() { seen.push('show'); }
            function draw() { seen.push('draw'); }
            function poll() { seen.push('poll'); }
            function setInterval() {}
        """ + scripts._function(page, 'start') + """
            try { start(); } catch (error) {}
            console.log(JSON.stringify(seen));"""))
