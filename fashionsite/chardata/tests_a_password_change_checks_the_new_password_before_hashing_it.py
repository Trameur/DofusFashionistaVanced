from pathlib import Path

from django.test import TestCase

from chardata.account_deletion_fixtures import PASSWORD, a_password_account
from chardata.login_view import MIN_PASSWORD_LENGTH, _prehash_password
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class PasswordChangeTests(TestCase):

    def test_the_new_password_field_has_the_registration_minimum(self):
        self.client.force_login(a_password_account())
        page = self.client.get('/manageaccount/').content.decode()
        self.assertRegex(page, r'<input(?=[^>]*\bid="?password"?[\s>])[^>]*data-min-length="?%d\b'
                         % MIN_PASSWORD_LENGTH)

    def test_only_matching_passwords_at_least_eight_characters_long_are_hashed_and_sent(self):
        script = Path(__file__).parent / 'static/chardata/login.js'
        result = run_script(self, script.read_text(encoding='utf-8') + """
function attempt(password, confirmation) {
    var hashes = [], posts = [], message = '';
    $ = function(selector) {
        return {
            data: name => name === 'min-length' ? 8 : null,
            val: () => selector === '#password-confirm' ? confirmation : password,
            text: text => { if (selector === '#password-error') message = text; },
            empty: () => {}
        };
    };
    $.post = function(url, data) {
        posts.push(data.newPassword);
        return {fail: function() {}};
    };
    hashPassword = function(value) { hashes.push(value); return 'hash-' + value; };
    changePassword('holder', 'old', password);
    return [message, hashes, posts];
}
return [attempt('', ''), attempt('1234567', '1234567'), attempt('12345678', ''),
        attempt('12345678', '87654321'), attempt('12345678', '12345678')];
""")
        short = ['Your password must have at least 8 characters.', [], []]
        mismatch = ["The passwords don't match. Please try again.", [], []]
        self.assertEqual([short, short, mismatch, mismatch,
                          ['', ['old', '12345678'], ['hash-12345678']]], result)

    def test_the_empty_password_hash_cannot_replace_the_old_password(self):
        user = a_password_account()
        response = self.client.post('/change_password/', {
            'username': user.username, 'password': _prehash_password(PASSWORD),
            'newPassword': _prehash_password('')})
        self.assertEqual(b'invalid', response.content)
        user.refresh_from_db()
        self.assertTrue(user.check_password(_prehash_password(PASSWORD)))
