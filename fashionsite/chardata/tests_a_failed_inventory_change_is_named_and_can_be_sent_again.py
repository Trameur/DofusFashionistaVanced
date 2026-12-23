# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A failed inventory change names the item and can be sent again."""

import re

from django.contrib.auth.models import User
from django.template.loader import get_template
from django.test import SimpleTestCase, TestCase


class InventoryNoticeTests(TestCase):

    def test_the_page_carries_the_hidden_notice_and_its_owner(self):
        user = User.objects.create_user('unsaved', 'unsaved@test.local', 'pw-unsaved-1')
        self.client.force_login(user)
        html = self.client.get('/inventory/').content.decode('utf-8')
        notice = re.search(r'<div [^>]*id="?inv-unsaved"?[^>]*>', html).group(0)
        self.assertIn('hidden', notice)
        self.assertRegex(notice, 'role="?alert')
        self.assertIn('inv-unsaved-retry', html)
        wrapper = re.search(r'<div [^>]*inv-page[^>]*>', html).group(0)
        self.assertRegex(wrapper, r'data-user="?%d\b' % user.id)


class InventorySaveCallsTests(SimpleTestCase):

    def test_every_change_goes_through_the_checked_save(self):
        source = get_template('chardata/inventory.html').template.source
        calls = re.findall(r'\bsave\(\{(.*?)data:', source, re.S)
        self.assertEqual(
            ['addUrl', 'addUrl', 'removeUrl', 'updateUrl'],
            sorted(re.search(r'url: (\w+)', call).group(1) for call in calls))
        self.assertNotIn('postForm', source)
