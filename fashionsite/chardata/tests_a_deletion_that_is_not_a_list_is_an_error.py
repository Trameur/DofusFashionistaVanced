# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The projects to delete come as a list; anything else is answered as an error."""

from django.test import TestCase
from django.urls import reverse


class ADeletion(TestCase):

    def test_another_shape_is_an_error(self):
        for sent in ('5', 'null', 'true', '"12"', '{"1": 2}', '[' * 100000):
            with self.subTest(sent=sent[:10]):
                answer = self.client.post(reverse('delete_projects'), {'projects': sent})
                self.assertEqual(b'error', answer.content)

    def test_an_empty_list_is_fine(self):
        answer = self.client.post(reverse('delete_projects'), {'projects': '[]'})
        self.assertEqual(b'ok', answer.content)
