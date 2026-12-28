from django.core import mail
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.tests_a_failed_theme_or_swap_box_change_is_said import _read
from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import _PAGE_STUB
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script


class AccountQueueTests(TestCase):

    def setUp(self):
        self.user = a_password_account()
        self.client.force_login(self.user)

    def saves(self, clicks):
        page = self.client.get('/manageaccount/').content.decode()
        functions = page[page.index('function manageInit'):].split('$(document).ready', 1)[0]
        setup = page[page.index('setupStateEngine(manageInit,'):].split(');', 1)[0] + ');'
        engine = _read('static', 'chardata', 'stateengine.js')
        return run_script(self, _PAGE_STUB + engine + functions + """
            var state = {}, fields = new URLSearchParams('alias=Holder&email_shown=holder@test.local'
                + '&email=new@test.local&email_language_shown=&email_language=');
            var stub = $, post = $.post, sent = [], saved = 0;
            $ = function(selector) {
                if (selector === '#main_form') return {serialize: function() { return fields.toString(); }};
                if (selector === '#email-language-shown') {
                    return {val: function(value) { fields.set('email_language_shown', value); }};
                }
                return stub(selector);
            };
            $.post = function(request) { sent.push(request.data); return post(request); };
            setLoggedUserAlias = function() { saved++; };
            function save() { handlers['#button-save'](); }
        """ + setup + clicks + """
            while (savesStateEngine.length) pendingPost({});
            return [sent, saved];
        """)

    def test_a_double_click_sends_one_link_and_keeps_the_callback(self):
        requests, saved = self.saves('save(); save();')
        for data in requests:
            self.client.post('/saveaccount/', data, content_type='application/x-www-form-urlencoded')
        self.assertEqual([['new@test.local']], [message.to for message in mail.outbox])
        self.assertEqual(1, saved)

    def test_a_new_address_while_waiting_is_sent_once(self):
        requests, saved = self.saves("""
            save();
            fields.set('email', 'later@test.local');
            setChangesPendingStateEngine(true);
            save();
            save();
        """)
        for data in requests:
            self.client.post('/saveaccount/', data, content_type='application/x-www-form-urlencoded')
        self.assertEqual([['new@test.local'], ['later@test.local']], [message.to for message in mail.outbox])
        self.assertEqual(1, saved)

    def test_a_failed_request_can_be_retried(self):
        requests, saved = self.saves('save(); pendingTimeout(); save();')
        self.assertEqual((2, 1), (len(requests), saved))

    def test_an_edit_made_during_a_save_starts_from_the_saved_language(self):
        requests, saved = self.saves("""
            fields.set('email', '');
            fields.set('email_language', 'de');
            save();
            fields.set('email_language', '');
            setChangesPendingStateEngine(true);
            pendingPost({email_language: 'de'});
            save();
        """)
        self.assertEqual(2, len(requests))
        for data, language in zip(requests, ('de', '')):
            self.client.post('/saveaccount/', data, content_type='application/x-www-form-urlencoded')
            self.assertEqual(language, user_preferences.email_language(self.user))

    def test_a_queued_return_to_automatic_is_an_edit(self):
        requests, saved = self.saves("""
            fields.set('email', '');
            fields.set('email_language', 'de');
            save();
            fields.set('email_language', '');
            save();
        """)
        self.assertEqual(2, len(requests))
        for data, language in zip(requests, ('de', '')):
            self.client.post('/saveaccount/', data, content_type='application/x-www-form-urlencoded')
            self.assertEqual(language, user_preferences.email_language(self.user))
