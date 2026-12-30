# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Sharing a build shows its comments on the owner's page without a reload, and stopping hides them."""
import json
import re
import subprocess

from django.test import Client

from chardata.node_for_tests import NODE
from chardata.shared_build_comments_for_tests import SharedBuildCase
from chardata.tests_the_actions_of_the_wakfu_result_page_change_only_their_build import SHARING_HARNESS
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.wakfu_solution_for_tests import ResultPageCase

SECTION = re.compile(r'<(?:div|section)[^>]*id="comments(?:_section)?"[^>]*>')


class DofusSharingTests(SharedBuildCase):

    def page_of(self, client, shared):
        self.build.link_shared = shared
        self.build.save(update_fields=['link_shared'])
        return client.get('/solution/%d/' % self.build.id).content.decode()

    def test_the_private_page_holds_the_hidden_comments_for_the_owner(self):
        self.a_comment()
        owner = Client()
        owner.force_login(self.owner)
        shared, private = (self.page_of(owner, value) for value in (True, False))
        self.assertNotIn('display: none', SECTION.search(shared).group())
        self.assertIn('display: none', SECTION.search(private).group())
        self.assertIn('a fine build', private)
        self.assertNotIn('a fine build', self.page_of(self.client, False))

    def test_the_section_follows_the_sharing(self):
        owner = Client()
        owner.force_login(self.owner)
        page = self.page_of(owner, True)
        code = re.search(r'function initLinkSharing\(\).*?(?=function updateCopiedLink)', page, re.S).group()
        self.assertEqual([True, False], run_script(self, """
            var sharing, link = '', shown = {};
            function sayLinkSharingState() {}
            var $ = function(selector) { return {
                html() {}, val() {}, show() { shown[selector] = true; }, hide() { shown[selector] = false; }}; };
            %s
            return [true, false].map(function(value) {
                sharing = value; initLinkSharing(); return shown['#comments_section'];
            });""" % code))


class WakfuSharingTests(ResultPageCase):

    def test_the_section_follows_the_sharing(self):
        page = self.text()
        self.assertRegex(SECTION.search(page).group(), r'\shidden[ =>]')
        script = next(one for one in re.findall(r'<script>(.*?)</script>', page, re.S) if "'wakfu-share'" in one)
        self.assertEqual([False, True], json.loads(self.run_node(SHARING_HARNESS + script + """
            nodes['wakfu-share'].press(); answer(); var shared = nodes.comments.hidden;
            nodes['wakfu-unshare'].press(); answer();
            process.stdout.write(JSON.stringify([shared, nodes.comments.hidden]));""")))

    def run_node(self, program):
        if NODE is None:
            self.skipTest('node is not installed')
        return subprocess.run([NODE, '-e', program], capture_output=True, text=True, timeout=60, check=True).stdout
