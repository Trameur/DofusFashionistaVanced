# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The sign-up form asks for the same password twice and accepts any well-formed address."""
import io
import json
import os
import shutil
import subprocess
import tempfile

from django.test import SimpleTestCase, TestCase

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, 'static', 'chardata', 'login.js')
PROGRAM = r"""
var fields = {}, texts = {};
function $(selector) {
    return {
        val: function(value) {
            if (value === undefined) { return fields[selector]; }
            fields[selector] = value;
        },
        text: function(value) {
            if (value === undefined) { return texts[selector] || ''; }
            texts[selector] = value;
        },
        empty: function() { texts[selector] = ''; }
    };
}
function gettext(text) { return text; }
%s
hashPassword = function(password) { return 'hash of ' + password; };
minPasswordLength = function() { return 8; };
shortPasswordMessage = function() { return 'short'; };
console.log(JSON.stringify(%s.map(function(typed) {
    texts = {};
    fields = {'#register-username': 'Reader', '#password': typed[0], '#password-confirm': typed[1],
              '#email': typed[2], '#password-actual': ''};
    var stopped = false;
    registerSubmit({preventDefault: function() { stopped = true; }});
    return [stopped, texts['#password-error'] || '', texts['#email-error'] || '', fields['#password-actual']];
})));
"""
GOOD = 'solid-password'


class TheSignUpFormChecksWhatWasTypedTests(SimpleTestCase):

    def submit(self, *typed):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        with io.open(SCRIPT, encoding='utf-8') as script:
            program = PROGRAM.replace('%s', script.read(), 1).replace('%s', json.dumps(typed), 1)
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(program)
        try:
            done = subprocess.run([node, handle.name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(handle.name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_two_different_passwords_send_nothing(self):
        for stopped, password_error, _email, sent in self.submit(
                [GOOD, 'solid-passwort', 'a@test.local'], [GOOD, '', 'a@test.local']):
            self.assertTrue(stopped)
            self.assertEqual("The passwords don't match. Please try again.", password_error)
            self.assertEqual('', sent)

    def test_a_well_formed_address_goes_through(self):
        for address in ('a@test.local', 'j.doe@test.local', 'a.b@test.local', 'ab@test.local'):
            with self.subTest(address=address):
                self.assertEqual([[False, '', '', 'hash of ' + GOOD]], self.submit([GOOD, GOOD, address]))

    def test_a_malformed_address_sends_nothing(self):
        for address in ('', 'plain', 'abc@test', 'abc.def@test', 'a b@test.local', '@test.local'):
            with self.subTest(address=address):
                (stopped, _password, email_error, sent), = self.submit([GOOD, GOOD, address])
                self.assertEqual((True, 'You need to enter a valid email.', ''), (stopped, email_error, sent))


class TheCaptchaRunsTheSameChecksTests(TestCase):

    def test_the_page_calls_the_shared_checks(self):
        page = self.client.get('/login_page/').content.decode()
        body = page[page.index('function onRegisterCaptcha'):]
        self.assertIn('registrationIsValid()', body[:body.index('.submit()')])
