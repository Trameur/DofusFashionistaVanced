# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build always has a readable name; a fabricated one shows class and level."""

import pickle

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.build_name import (cleaned_at_creation, display_name,
                                 is_placeholder)
from chardata.models import Char


class WhatCountsAsNoNameAtAllTests(SimpleTestCase):

    # The forms the creation page fabricates on its own
    FABRIQUES = (' 199', ' 160', ' 60', ' 80', ' 150', 'NoName', '', '   ',
                 ' 199 copy', ' 80 copy copy', ' 200 copie', ' 200 copia',
                 ' 200 cópia', ' 200 Kopie', ' 200 copy copie')

    # Names someone typed, read in the same column
    TAPES = ('200 sadi 200', '117', '2', ' 110cha int handmade',
             ' Travitas 130', ' 150 pvp', ' 1999', ' sin', 'Iop 200')

    def test_what_the_page_wrote_alone_is_recognised(self):
        for nom in self.FABRIQUES:
            with self.subTest(nom=nom):
                self.assertTrue(is_placeholder(nom))

    def test_what_a_player_typed_is_left_alone(self):
        for nom in self.TAPES:
            with self.subTest(nom=nom):
                self.assertFalse(is_placeholder(nom))

    def test_the_fallback_is_two_facts_the_build_carries(self):
        from django.utils.translation import override
        with override('en'):
            self.assertEqual('Iop 199',
                             display_name(_Faux(' 199', 'Iop', 199)))
        with override('fr'):
            self.assertEqual('Crâ 60', display_name(_Faux('NoName', 'Cra', 60)))

    def test_a_real_name_is_never_replaced(self):
        self.assertEqual('200 sadi 200',
                         display_name(_Faux('200 sadi 200', 'Sadida', 200)))

    def test_creation_stops_writing_them(self):
        from django.utils.translation import override
        with override('en'):
            self.assertEqual('Iop 199', cleaned_at_creation(' 199', 'Iop', 199))
            self.assertEqual('Iop 199', cleaned_at_creation('NoName', 'Iop', 199))
            self.assertEqual('Mon build',
                             cleaned_at_creation('Mon build', 'Iop', 199))


class _Faux(object):
    def __init__(self, name, char_class, level):
        self.name = name
        self.char_class = char_class
        self.level = level


class TheGalleryNeverShowsANamelessCardTests(TestCase):

    def _build(self, nom, char_class='Iop', level=199):
        from fashionistapulp.structure import (get_structure,
                                               set_current_game_version)
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        item = next(i for i in structure.types[200]['Hat']
                    if not i.removed and i.ankama_id)
        self.client.post('/import/text/', {
            'text': structure.get_item_name_in_language(item, 'en'),
            'confirm': '1', 'char_class': char_class, 'level': str(level)})
        char = Char.objects.order_by('-id').first()
        char.name = nom
        char.char_name = ''
        char.link_shared = True
        char.save()
        return char

    def test_a_card_whose_build_was_never_named_says_the_class_and_level(self):
        self._build(' 199')
        page = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en'
                               ).content.decode('utf-8')
        self.assertIn('Iop 199', page)
        self.assertNotIn('<h3 class="build-title"> 199</h3>', page)

    def test_the_same_card_speaks_french(self):
        self._build('NoName', char_class='Cra', level=60)
        page = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='fr'
                               ).content.decode('utf-8')
        self.assertIn('Crâ 60', page)
        self.assertNotIn('NoName', page)

    def test_a_named_build_keeps_its_name_on_the_card(self):
        self._build('Mon Iop terre')
        page = self.client.get('/sharedbuilds/', HTTP_ACCEPT_LANGUAGE='en'
                               ).content.decode('utf-8')
        self.assertIn('Mon Iop terre', page)

    def test_the_public_api_never_hands_out_an_empty_name(self):
        from chardata.encoded_char_id import encode_char_id
        char = self._build(' 199')
        reponse = self.client.get('/api/v1/shared-builds/%s/'
                                  % encode_char_id(char.id),
                                  HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, reponse.status_code)
        self.assertEqual('Iop 199', reponse.json()['name'])

    def test_the_api_listing_names_them_too(self):
        self._build(' 199')
        reponse = self.client.get('/api/v1/shared-builds/',
                                  HTTP_ACCEPT_LANGUAGE='en')
        self.assertEqual(200, reponse.status_code)
        charge = reponse.json()
        noms = [b.get('name') for b in (charge.get('builds')
                                        or charge.get('results') or [])]
        self.assertIn('Iop 199', noms)


class TheCreationPageProposesSomethingReadableTests(TestCase):

    def test_a_project_created_with_no_name_gets_one(self):
        self.client.force_login(User.objects.create_user('a', password='x'))
        self.client.post('/createproject/', {
            'project': ' 199', 'charname': '', 'level': '199',
            'class': 'Iop', 'byhand': 'x'}, HTTP_ACCEPT_LANGUAGE='en')
        char = Char.objects.order_by('-id').first()
        self.assertEqual('Iop 199', char.name)

    def test_a_project_the_author_named_keeps_its_name(self):
        self.client.force_login(User.objects.create_user('b', password='x'))
        self.client.post('/createproject/', {
            'project': 'Mon build', 'charname': 'Moi', 'level': '199',
            'class': 'Iop', 'byhand': 'x'})
        self.assertEqual('Mon build', Char.objects.order_by('-id').first().name)

    def test_the_page_offers_the_class_when_the_character_has_no_name(self):
        page = self.client.get('/setup/').content.decode('utf-8')
        self.assertIn('proposedProjectName', page)
        self.assertIn('select-char-class option:selected', page)
