# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""From 1280 px the header tightens only while its search box would meet the version selector."""
import json
import os
import re
import shutil
import subprocess

from django.test import SimpleTestCase

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata', 'base.html')
PAGE = """
var held = [], wide = {matches: WIDE}, GAPS = {'': FIRST, 'fm-nav-tight': SECOND,
    'fm-nav-tight fm-nav-tighter': THIRD, 'fm-nav-tight fm-nav-tighter fm-nav-tightest': 10};
var nav0 = {classList: {
    add: function(name) { held.push(name); },
    remove: function() { var gone = [].slice.call(arguments);
        held = held.filter(function(name) { return gone.indexOf(name) < 0; }); }}};
var vers = {getBoundingClientRect: function() { return {right: 500}; }};
var seek = {getBoundingClientRect: function() { return {left: 500 + GAPS[held.join(' ')]}; }};
var steps = STEPS;
"""


class TheHeaderTightensOnlyWhenNeededTests(SimpleTestCase):

    def held(self, first, second=0, third=0, wide=True):
        if not shutil.which('node'):
            self.skipTest('node is not installed')
        with open(BASE, encoding='utf-8') as handle:
            source = handle.read()
        steps = re.search(r"steps=(\['fm-nav-tight','fm-nav-tighter','fm-nav-tightest'\])", source).group(1)
        fit = re.search(r'^( *)var fit=function\(\)\{.*?^\1\};', source, re.S | re.M).group()
        page = PAGE.replace('STEPS', steps).replace('WIDE', json.dumps(wide))
        for name, gap in (('FIRST', first), ('SECOND', second), ('THIRD', third)):
            page = page.replace(name, str(gap))
        done = subprocess.run(['node', '-e', page + fit + 'fit();fit();console.log(held.join(" "));'],
                              capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return done.stdout.strip()

    def test_a_header_with_room_stays_as_it_is(self):
        self.assertEqual('', self.held(4))

    def test_a_header_that_overlaps_takes_only_the_steps_it_needs(self):
        self.assertEqual('fm-nav-tight', self.held(-60, 10))
        self.assertEqual('fm-nav-tight fm-nav-tighter', self.held(-100, -20, 10))
        self.assertEqual('fm-nav-tight fm-nav-tighter fm-nav-tightest', self.held(-160, -80, -30))

    def test_a_narrow_window_is_left_to_its_own_layout(self):
        self.assertEqual('', self.held(-300, wide=False))
