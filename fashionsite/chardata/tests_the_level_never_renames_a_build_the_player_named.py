# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A new level or class renames a build only when its name is one the site proposed, never one the player typed."""
import io
import json
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.template.loader import get_template

from chardata.build_name import named_by_the_site
from chardata.models import Char
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


def _build(name, char_name='', char_class='Iop', level=200):
    return Char(name=name, char_name=char_name, char_class=char_class, level=level)


class TheSiteKnowsTheNamesItProposesTests(SimpleTestCase):

    def test_a_proposed_name_is_known_in_every_language(self):
        for name in ('Iop 200', 'Démarrage rapide Iop niv 200', 'Quick Start Iop lvl 200',
                     'Démarrage rapide Iop niv 200 copie', 'Iop 200 copy', '', ' 200'):
            with self.subTest(name=name):
                self.assertTrue(named_by_the_site(_build(name)))
        self.assertTrue(named_by_the_site(_build('Bob 200', 'Bob')))

    def test_a_typed_name_is_the_players(self):
        for name in ('Mon Iop', 'Iop 199', 'Iop 200 PvP', 'Bob 200'):
            with self.subTest(name=name):
                self.assertFalse(named_by_the_site(_build(name)))


class ThePageKeepsTheTypedNameTests(TestCase):

    def _state(self, name):
        owner = User.objects.create_user('named', password='x')
        self.client.force_login(owner)
        self.client.post('/createproject/', {'project': name, 'charname': '', 'level': '200',
                                             'class': 'Iop', 'byhand': 'x'})
        page = self.client.get('/project/%d/' % Char.objects.latest('id').id).content.decode()
        return re.search(r'"named_by_us": ?(true|false)', page).group(1)

    def test_the_page_says_who_named_the_build(self):
        self.assertEqual('false', self._state('Mon Iop'))

    def test_the_page_says_when_the_site_named_the_build(self):
        self.assertEqual('true', self._state('Iop 200'))

    def _after_the_level(self, typed, ours):
        source = io.open(get_template('chardata/projdetails.html').origin.name, encoding='utf-8').read()
        rule = re.search(r'    function proposeProjectName\(\) \{.*?\n    \}\n', source.replace('\r\n', '\n'),
                         re.S).group(0)
        return run_script(self, """
            var value = %s, ourProjectName = %s;
            var field = {val: function(next) {
                if (next === undefined) { return value; }
                value = next; return field;
            }, change: function() { return field; }};
            var $ = function() { return field; };
            $.trim = function(text) { return text.trim(); };
            function proposedProjectName() { return 'Iop 195'; }
            %s
            proposeProjectName();
            return value;""" % (json.dumps(typed), json.dumps(ours), rule))

    def test_a_typed_name_survives_a_new_level(self):
        self.assertEqual('Mon Iop', self._after_the_level('Mon Iop', None))
        self.assertEqual('Mon Iop', self._after_the_level('Mon Iop', 'Iop 200'))

    def test_a_proposed_or_empty_name_follows_the_level(self):
        self.assertEqual('Iop 195', self._after_the_level('Iop 200', 'Iop 200'))
        self.assertEqual('Iop 195', self._after_the_level('', None))
