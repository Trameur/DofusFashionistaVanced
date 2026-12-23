# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A failed inventory change on the Smithmagic page is named, and a failed weights preview stops the save."""

import re

from django.contrib.auth.models import User
from django.template.loader import get_template
from django.test import SimpleTestCase, TestCase

from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class SmithmagicNoticeTests(TestCase):

    def test_a_signed_in_reader_gets_the_hidden_notice_and_its_owner(self):
        user = User.objects.create_user('unsaved', 'unsaved@test.local', 'pw-unsaved-1')
        self.client.force_login(user)
        html = self.client.get('/forgemagie/').content.decode('utf-8')
        notice = re.search(r'<div [^>]*id="?fm-unsaved"?[^>]*>', html).group(0)
        self.assertIn('hidden', notice)
        self.assertRegex(notice, 'role="?alert')
        self.assertRegex(re.search(r'<div [^>]*id="?fm-page"?[^>]*>', html).group(0),
                         r'data-user="?%d\b' % user.id)

    def test_a_guest_gets_no_notice(self):
        html = self.client.get('/forgemagie/').content.decode('utf-8')
        self.assertNotRegex(html, r'<div [^>]*id="?fm-unsaved')


class SmithmagicSaveCallsTests(SimpleTestCase):

    def test_both_changes_go_through_the_checked_save(self):
        source = get_template('chardata/forgemagie.html').template.source
        self.assertEqual(3, len(re.findall(r'\bsaveInv\(', source)))
        self.assertEqual(1, len(re.findall(r'\bfetch\([^)]*, options\)', source)))


class WeightsPreviewFailureTests(SimpleTestCase):

    def test_the_page_learns_why_the_preview_failed_and_can_ask_again(self):
        self.assertEqual([['status 503'], 2], run_script(self, """
            var env = fakeEnv(), reasons = [];
            env.failed = function(error) { reasons.push(error.message); };
            env.next = 'a';
            var loop = setupPreviewLoop(env);
            loop.refresh();
            env.loads[0].reject(new Error('status 503'));
            await flush();
            loop.refresh();
            return [reasons, env.loads.length];"""))
