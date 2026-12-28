from pathlib import Path

from bs4 import BeautifulSoup
from django.test import TestCase

from chardata.account_deletion_fixtures import a_password_account
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class PasswordMessageTests(TestCase):

    def test_a_new_attempt_clears_the_refusal_of_the_last_one(self):
        script = Path(__file__).parent / 'static/chardata/login.js'
        self.assertEqual([['refused', ''], ['', 'short']], run_script(
            self, script.read_text(encoding='utf-8') + """
var shown = {}, typed = {'#password-confirm': 'long-enough'}, answer;
$ = function(selector) {
    return {
        data: () => 8,
        val: () => typed[selector] || '',
        text: text => { shown[selector] = text; },
        empty: () => { shown[selector] = ''; }
    };
};
$.post = function(url, data, then) { then('invalid'); return {fail: function() {}}; };
hashPassword = value => value;
gettext = () => 'refused';
shortPasswordMessage = () => 'short';
function messages() { return [shown['#wrong-password-error'], shown['#password-error']]; }
changePassword('holder', 'old', 'long-enough');
var first = messages();
changePassword('holder', 'old', 'abc');
return [first, messages()];
"""))

    def test_the_message_is_not_held_in_a_narrow_box(self):
        self.client.force_login(a_password_account())
        page = BeautifulSoup(self.client.get('/manageaccount/').content, 'html.parser')
        for name in ('password-error', 'wrong-password-error'):
            self.assertEqual('td', page.find(id=name).parent.name)
