# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Wakfu build opens its details page, and every stat row there carries the game's own name."""
from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata import create_project_view
from chardata.coaching_view import create_build
from chardata.weights_minimums import edit_sections, minimum_keys
from fashionistapulp.dofus_constants import STAT_KEY_TO_NAME
from fashionistapulp.structure import get_structure, set_current_game_version


class AWakfuBuildOpensItsDetailsPageTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('wakfudetails', 'wakfudetails@test.local', 'pw-1234')
        self.client.force_login(self.owner)
        set_current_game_version('wakfu')
        request = RequestFactory().post('/')
        request.user = self.owner
        self.char = create_build(request, 'Iop', 200, {'str'}, 'wakfu')

    def test_the_details_page_of_a_wakfu_build_answers(self):
        request = RequestFactory().get('/wakfu/project/%d/' % self.char.id)
        request.user = self.owner
        request.session = self.client.session
        request.game_version = 'wakfu'
        page = create_project_view.setup(request, self.char.id)
        self.assertEqual(200, page.status_code)

    def test_every_wakfu_minimum_row_is_named_after_its_game_stat(self):
        structure = get_structure('wakfu')
        labels = {row['key']: row['label'] for section in edit_sections(self.char)
                  for row in section['rows'] if not row['aggregate']}
        own_stats = [key for key in minimum_keys('wakfu') if key not in STAT_KEY_TO_NAME]
        self.assertTrue(own_stats)
        for key in own_stats:
            self.assertIn(key, labels)
            self.assertEqual(structure.get_stat_by_key(key).name, str(labels[key]))
