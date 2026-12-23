# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
import io
import os
import re

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase

from chardata.models import Char

TEMPLATES = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'templates', 'chardata')


def source(name):
    with io.open(os.path.join(TEMPLATES, name), encoding='utf-8') as handle:
        return handle.read()


class ThePicturesOutOfSightWaitTests(SimpleTestCase):

    def test_every_spell_and_statistic_icon_of_the_comparison_waits(self):
        icons = re.findall(r'<img[^>]*compare-spell-icon[^>]*>', source('compare_sets.html'))
        icons += re.findall(r'<img[^>]*solution-stat-summary-icon[^>]*>', source('compare_stat_line.html'))
        self.assertEqual(3, len(icons))
        self.assertEqual([], [icon for icon in icons if 'loading="lazy"' not in icon])

    def test_the_folded_statistics_the_set_pieces_and_the_past_solutions_of_the_build_page_wait(self):
        icons = re.findall(r'<img[^>]*solution-inline-stat-icon[^>]*>', source('solution_item.html') + source('solution_set.html'))
        icons += re.findall(r'<img[^>]*solution-set-icon[^>]*>', source('solution_set.html'))
        preview = source('solution.html').split('<div class="solution-history-preview">', 1)[1].split('</div>', 1)[0]
        icons += re.findall(r'<img[^>]*>', preview)
        self.assertEqual(5, len(icons))
        self.assertEqual([], [icon for icon in icons if 'loading="lazy"' not in icon])


class TheSharingLineIsInThePageTests(TestCase):

    def setUp(self):
        self.client.force_login(User.objects.create_user('owner', 'o@x.test', 'pw'))
        self.client.post('/createproject/', {
            'project': 'p', 'charname': 'Perso', 'level': '150', 'class': 'Iop', 'where_to_go': 'wizard'})
        self.char = Char.objects.order_by('-id').first()
        self.client.get('/solution/%d/' % self.char.id, follow=True)

    def sharing_line(self, shared):
        Char.objects.filter(pk=self.char.pk).update(link_shared=shared, auto_publish=False)
        page = self.client.get('/solution/%d/' % self.char.id, follow=True).content.decode()
        button = re.search(r'<button[^>]*link_sharing_button[^>]*>([^<]*)<', page).group(1).strip()
        address = re.search(r'<input[^>]*link_sharing_url_text[^>]*>', page).group(0)
        state = re.search(r'<span[^>]*link_sharing_state[^>]*>([^<]*)<', page).group(1).strip()
        return button, address, state

    def test_a_private_build_says_so_before_any_script_runs(self):
        button, address, state = self.sharing_line(False)
        self.assertEqual('Get link to share', button)
        self.assertIn('display: none', address)
        self.assertEqual('Private: only you can open this build.', state)

    def test_a_shared_build_shows_its_address_before_any_script_runs(self):
        button, address, state = self.sharing_line(True)
        self.assertEqual('Unshare', button)
        self.assertNotIn('display: none', address)
        self.assertRegex(address, r'value="?http')
        self.assertTrue(state.startswith('Visible to everyone'))

    def test_the_actions_join_the_header_before_the_item_table_is_read(self):
        text = source('solution.html')
        self.assertLess(text.index('fmSolActions();'), text.index('class="solution-table"'))
        self.assertEqual(2, len(re.findall(r'^\s*fmSolActions\(\);', text, re.M)))
