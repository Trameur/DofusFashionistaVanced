# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The page that says a recovery email was sent asks for the address when it was given none."""

from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.test import TestCase

from chardata.wakfu_flag_for_tests import wakfu_flag


class TheRecoveryPageWithoutAnAddressTests(TestCase):

    def setUp(self):
        cache.clear()

    def test_opened_directly_it_leads_to_the_form(self):
        self.assertRedirects(self.client.get('/recover_password/'), '/recover_password_email/')

    def test_an_empty_address_leads_back_to_the_form_and_sends_nothing(self):
        User.objects.create_user('blank', '', 'pw-42-solid')
        for posted in ({}, {'email': ''}, {'email': '  '}):
            self.assertRedirects(self.client.post('/recover_password/', posted), '/recover_password_email/')
        self.assertEqual([], mail.outbox)

    def test_the_way_back_to_wakfu_is_kept(self):
        with wakfu_flag(True):
            answer = self.client.get('/recover_password/?next=/fr/wakfu/setup/')
        self.assertEqual('/recover_password_email/?next=%2Ffr%2Fwakfu%2Fsetup%2F', answer.url)

    def test_a_given_address_is_still_answered(self):
        self.assertContains(self.client.post('/recover_password/', {'email': 'reader@example.test'}),
                            'reader@example.test')
