# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A contact message that could not be sent is said for what it is and is still in the form."""
import json
import re
import shutil
import subprocess
from unittest import mock

from django.core import mail
from django.test import TestCase

PROGRAM = """
var kept = %s, listeners = [];
var sessionStorage = {getItem: function(k) { return k in kept ? kept[k] : null; },
    setItem: function(k, v) { kept[k] = v; }, removeItem: function(k) { delete kept[k]; }};
var fields = {topic: {value: ''}, message: {value: ''}, name: {value: 'Holder'}, email: {value: ''}};
var document = {getElementById: function() { return {elements: fields,
    addEventListener: function(name, done) { listeners.push(done); }}; }};
%s
var shown = fields.message.value;
fields.topic.value = 'Hello';
fields.message.value = 'Two\\nlines';
listeners[0]({});
console.log(JSON.stringify({shown: shown, kept: kept}));
"""


class TheContactPageKeepsAMessageThatDidNotLeave(TestCase):

    def refused(self, data):
        response = self.client.post('/fr/send/', data)
        self.assertEqual(302, response.status_code)
        self.assertIn('/nomessage/', response['Location'])
        return self.client.get(response['Location']).content.decode()

    def test_a_mail_failure_is_not_blamed_on_the_fields(self):
        mail.outbox = []
        with mock.patch('chardata.contact_view.recaptcha_ok', return_value=True), \
                mock.patch('chardata.contact_view.send_mail', side_effect=OSError), \
                self.assertLogs('chardata.contact_view', 'ERROR'):
            page = self.refused({'topic': 'Hello', 'message': 'Words'})
        self.assertNotIn('captcha est valid', page)
        self.assertIn('renvoie ton message plus tard', page)

    def test_a_missing_field_is_named_and_the_page_leads_back_to_the_form(self):
        page = self.refused({'topic': 'Hello', 'message': ''})
        self.assertIn('captcha est valid', page)
        self.assertRegex(page, r'<main[\s\S]*href="/fr/contact/"|class="text"[\s\S]*href="/fr/contact/"')
        self.assertNotIn('Merci', re.search(r'<title>(.*?)</title>', page, re.S).group(1))

    def run_page(self, kept):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        page = self.client.get('/contact/').content.decode()
        script = next(one for one in re.findall(r'<script>(.*?)</script>', page, re.S) if 'onSubmit' in one)
        done = subprocess.run([node, '-e', PROGRAM % (json.dumps(kept), script)],
                              capture_output=True, text=True, encoding='utf-8', timeout=60)
        self.assertEqual('', done.stderr)
        return json.loads(done.stdout)

    def test_the_form_comes_back_filled(self):
        first = self.run_page({})
        self.assertEqual('', first['shown'])
        self.assertEqual('Two\nlines', self.run_page(first['kept'])['shown'])

    def test_a_message_that_left_is_forgotten(self):
        self.assertIn("sessionStorage.removeItem('contact_draft')",
                      self.client.get('/contact/thankyou/').content.decode())
