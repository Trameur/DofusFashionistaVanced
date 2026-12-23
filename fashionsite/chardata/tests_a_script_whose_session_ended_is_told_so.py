# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A script whose session has ended gets an error it can show, and an edit made during a save stays unsaved."""

from django.test import TestCase

from chardata.tests_tailor_saves_the_pending_edits_of_the_weights_page_first import (
    TailorSavesThePendingEditsFirstTests as Engine)

ROUTES = ('/votebuild/1/', '/postcomment/1/', '/addtag/1/', '/follow/1/', '/inventory/add/', '/workshop/add/')


class EndedSessionTests(TestCase):

    def test_a_script_gets_a_401_with_the_reason(self):
        for route in ROUTES:
            with self.subTest(route=route):
                answer = self.client.post(route, headers={'X-Requested-With': 'XMLHttpRequest'})
                self.assertEqual(401, answer.status_code)
                self.assertFalse(answer.json()['ok'])
                self.assertIn('session', answer.json()['error'])

    def test_the_reason_is_in_the_language_of_the_page(self):
        answer = self.client.post('/fr/inventory/add/', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(401, answer.status_code)
        self.assertNotIn('Your session', answer.json()['error'])

    def test_a_page_still_goes_to_the_login_page(self):
        self.assertEqual(302, self.client.get('/inventory/').status_code)

    def test_another_redirect_is_left_alone(self):
        answer = self.client.get('/about', headers={'X-Requested-With': 'XMLHttpRequest'})
        self.assertEqual(301, answer.status_code)


class EditDuringASaveTests(TestCase):

    def test_an_edit_made_during_the_save_is_still_to_save(self):
        self.assertEqual([True, False], Engine.run_script(self, """
            setupStateEngine(function() {}, '/optionspost/7/', {}, null, null);
            setChangesPendingStateEngine(true);
            $('#button-save').trigger('click');
            setChangesPendingStateEngine(true);
            pendingPost({});
            var edited = changesPendingStateEngine;
            $('#button-save').trigger('click');
            pendingPost({});
            return [edited, changesPendingStateEngine];"""))
