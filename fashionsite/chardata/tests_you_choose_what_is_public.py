# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Only the author publishes or hides a build, by POST with a token."""

import pickle

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.models import Char


def un_build(owner, **champs):
    defauts = {'name': 'Essai', 'char_name': 'Essai', 'char_class': 'Iop',
               'char_build': '', 'level': 200, 'link_shared': False,
               'owner': owner,
               'minimum_stats': pickle.dumps({}),
               'minimum_crits': pickle.dumps({}),
               'stats_weight': pickle.dumps({}),
               'options': pickle.dumps({}),
               'inclusions': pickle.dumps({}),
               'exclusions': pickle.dumps({}),
               'game_version': 'dofus3'}
    defauts.update(champs)
    return Char.objects.create(**defauts)


class NobodyPublishesYourBuildForYouTests(TestCase):

    def setUp(self):
        self.auteur = User.objects.create_user('auteur', 'a@x.test', 'pw')
        self.char = un_build(self.auteur)

    def test_a_get_can_no_longer_publish_a_build(self):
        self.client.force_login(self.auteur)
        reponse = self.client.get('/getsharinglink/%d/' % self.char.pk)
        self.assertEqual(405, reponse.status_code)
        self.assertFalse(Char.objects.get(pk=self.char.pk).link_shared)

    def test_a_get_can_no_longer_hide_one_either(self):
        self.char.link_shared = True
        self.char.save()
        self.client.force_login(self.auteur)
        reponse = self.client.get('/hidesharinglink/%d/' % self.char.pk)
        self.assertEqual(405, reponse.status_code)
        self.assertTrue(Char.objects.get(pk=self.char.pk).link_shared)

    def test_a_post_without_the_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.auteur)
        reponse = client.post('/getsharinglink/%d/' % self.char.pk)
        self.assertEqual(403, reponse.status_code)
        self.assertFalse(Char.objects.get(pk=self.char.pk).link_shared)

    def test_the_author_still_publishes_and_hides_with_a_post(self):
        self.client.force_login(self.auteur)
        reponse = self.client.post('/getsharinglink/%d/' % self.char.pk)
        self.assertEqual(200, reponse.status_code)
        self.assertIn('http', reponse.content.decode('utf-8'))
        self.assertTrue(Char.objects.get(pk=self.char.pk).link_shared)
        self.client.post('/hidesharinglink/%d/' % self.char.pk)
        self.assertFalse(Char.objects.get(pk=self.char.pk).link_shared)

    def test_a_stranger_is_refused_whatever_the_method(self):
        etranger = User.objects.create_user('etranger', 'e@x.test', 'pw')
        self.client.force_login(etranger)
        reponse = self.client.post('/getsharinglink/%d/' % self.char.pk)
        self.assertIn(reponse.status_code, (403, 404))
        self.assertFalse(Char.objects.get(pk=self.char.pk).link_shared)


class YourProjectsSayWhichOnesArePublicTests(TestCase):

    def setUp(self):
        self.auteur = User.objects.create_user('auteur', 'a@x.test', 'pw')
        self.client.force_login(self.auteur)

    def _page(self, langue='en'):
        return self.client.get('/loadprojects/',
                               HTTP_ACCEPT_LANGUAGE=langue
                               ).content.decode('utf-8')

    def test_a_public_build_says_so(self):
        un_build(self.auteur, name='Publie', link_shared=True)
        page = self._page()
        self.assertIn('In the gallery', page)
        self.assertIn('Make private', page)

    def test_a_build_waiting_for_gear_says_what_will_happen(self):
        un_build(self.auteur, name='En attente', auto_publish=True)
        page = self._page()
        self.assertIn('Public once it has gear', page)
        self.assertIn('Make private', page)

    def test_a_dressed_copy_does_not_promise_to_be_public_once_it_has_gear(self):
        un_build(self.auteur, name='Copie', auto_publish=True, minimal_solution=pickle.dumps(1))
        page = self._page()
        self.assertNotIn('Public once it has gear', page)
        self.assertIn('Public at its next gear change', page)

    def test_a_private_build_says_so_and_offers_to_publish(self):
        un_build(self.auteur, name='Prive')
        page = self._page()
        self.assertIn('Private', page)
        self.assertIn('Publish', page)
        # The state is read on the cell, not on the page text: the script carries all four labels
        self.assertIn('data-visibility-state="private"', page)
        self.assertNotIn('data-visibility-state="public"', page)

    def test_the_column_is_there_in_french_too(self):
        un_build(self.auteur, name='Publie', link_shared=True)
        page = self._page('fr')
        self.assertIn('Dans la galerie', page)
        self.assertIn('Rendre priv', page)

    def test_each_row_carries_its_own_build(self):
        prive = un_build(self.auteur, name='Prive')
        public = un_build(self.auteur, name='Publie', link_shared=True)
        page = self._page()
        for char in (prive, public):
            self.assertIn('data-visibility-build="%d"' % char.pk, page)
        self.assertIn('data-visibility-state="public"', page)
        self.assertIn('data-visibility-state="private"', page)

    def test_publishing_an_empty_build_uses_its_gallery_refusal(self):
        from chardata.gallery_visibility import refusal_sentence
        from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
        from chardata.wakfu_flag_for_tests import wakfu_flag
        from chardata.wakfu_solution_for_tests import make_char, make_solution

        with wakfu_flag(True):
            empty = make_char(self.auteur)
            dressed = make_char(self.auteur)
            dressed.minimal_solution = pickle.dumps(make_solution(dressed))
            dressed.save()
            for path, bare, worn in (('/wakfu/loadprojects/', empty, dressed),
                                     ('/loadprojects/', un_build(self.auteur, minimal_solution=b''),
                                      un_build(self.auteur, minimal_solution=pickle.dumps(1)))):
                with self.subTest(path=path):
                    html = self.client.get(path, HTTP_ACCEPT_LANGUAGE='en').content.decode()
                    page = _Page(html)
                    [(cell, _)] = page.find('td', data_visibility_build=str(bare.pk))
                    self.assertEqual(refusal_sentence('no_solution'), cell.get('data-publish-refusal'))
                    [(other, _)] = page.find('td', data_visibility_build=str(worn.pk))
                    self.assertNotIn('data-publish-refusal', other)
                    self.assertRegex(html, r"etat\.textContent\s*=\s*publier\s*\?\s*\("
                                     r"cell\.getAttribute\('data-publish-refusal'\)\s*\|\|")

    def test_a_guest_sees_no_switch(self):
        self.client.logout()
        page = self._page()
        self.assertNotIn('data-visibility-build="', page)
        self.assertNotIn('>Visibility<', page)


class TheWordsAreTranslatedTests(TestCase):

    CHAINES = ('In the gallery', 'Public once it has gear', 'Public at its next gear change',
               'Private',
               'Make private', 'Publish', 'Visibility')

    def test_every_word_of_the_column_speaks_four_more_languages(self):
        from django.utils.translation import gettext, override
        muettes = []
        for langue in ('fr', 'es', 'pt', 'de'):
            with override(langue):
                for chaine in self.CHAINES:
                    if gettext(chaine) == chaine:
                        muettes.append((langue, chaine))
        self.assertEqual([], muettes)
