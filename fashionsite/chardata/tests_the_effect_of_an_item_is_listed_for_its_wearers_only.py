# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The spells page and the comparison list the damage an item gives only when a build wears that item."""
from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import Char
from fashionistapulp.structure import get_structure, set_current_game_version


class TheEffectOfAnItemIsListedForItsWearersOnlyTests(TestCase):

    PIECES = {'Ebony Dofus': 'Ebony Dofus', "Crocobur's Appetite": 'Crocobur 3',
              'Pestilential Fog': 'Corruption Pestilence'}

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')

    def build(self, prefix, *names, logout=True):
        if logout:
            self.client.logout()
        answer = self.client.post(prefix + '/import/text/', {
            'text': '\n'.join(('Gelano',) + names), 'confirm': '1', 'char_class': 'Cra', 'level': '200'})
        self.assertEqual(302, answer.status_code)
        return Char.objects.latest('pk')

    def listed(self, prefix, char):
        page = self.client.get('%s/spells/%d/' % (prefix, char.pk))
        self.assertEqual(200, page.status_code)
        return page.context['digests_json']

    def test_the_spells_page_lists_it_for_the_wearer_only(self):
        for prefix in ('', '/dofus2'):
            with self.subTest(prefix=prefix):
                self.assertNotIn('"Ebony Dofus"', self.listed(prefix, self.build(prefix)))
                self.assertIn('"Ebony Dofus"', self.listed(prefix, self.build(prefix, 'Ebony Dofus')))

    def test_every_effect_whose_item_is_known_follows_it(self):
        bare = self.listed('', self.build(''))
        for effect, item in self.PIECES.items():
            with self.subTest(effect=effect):
                self.assertIsNotNone(get_structure('dofus3').get_item_by_name(item))
                self.assertNotIn(effect, bare)
                self.assertIn(effect, self.listed('', self.build('', item)))

    def test_the_spells_every_class_casts_stay(self):
        for prefix in ('', '/dofus2'):
            with self.subTest(prefix=prefix):
                page = self.listed(prefix, self.build(prefix))
                for name in ('Moon Hammer', 'Weapon Skill', 'Leek Pie'):
                    self.assertIn('"%s"' % name, page)

    def test_the_comparison_lists_it_when_one_of_the_builds_wears_it(self):
        self.client.force_login(User.objects.create_user('comparer', 'c@x.test', 'pw'))
        bare, other = self.build('', logout=False), self.build('', logout=False)
        wearer = self.build('', 'Ebony Dofus', logout=False)
        for chars, listed in (((bare, other), False), ((bare, wearer), True)):
            with self.subTest(listed=listed):
                page = self.client.get('/compare_sets/%d/%d/' % tuple(char.pk for char in chars),
                                       {'spell_class': 'Cra'}, HTTP_ACCEPT_LANGUAGE='en')
                self.assertEqual(200, page.status_code)
                digests = page.content.decode('utf-8')
                self.assertIn('Moon Hammer', digests)
                self.assertEqual(listed, '"Ebony Dofus"' in digests)
