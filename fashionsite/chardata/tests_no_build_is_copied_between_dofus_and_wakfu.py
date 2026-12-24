# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A build is never copied from Dofus to Wakfu, nor back."""

from django.utils import translation

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.solution import set_minimal_solution
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import ResultPageCase

REFUSED = {
    'en': 'Dofus and Wakfu are two different games: a build cannot be copied',
    'fr': 'Dofus et Wakfu sont deux jeux différents',
}


class NoBuildIsCopiedBetweenDofusAndWakfu(ResultPageCase):

    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()
        set_minimal_solution(self.char, self.stored)
        self.dofus = Char.objects.create(
            owner=self.owner, name='DofusOne', char_name='DofusOne', char_class='Iop',
            char_build='', level=110, minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'', minimal_solution=b'x',
            link_shared=True, game_version='dofus3')

    def refused(self, path, target, language='en'):
        before = set(Char.objects.values_list('pk', flat=True))
        with translation.override(language):
            answer = self.client.post(path, {'version': target}, follow=True)
        self.assertEqual(200, answer.status_code)
        self.assertIn(REFUSED[language], answer.content.decode())
        self.assertEqual(before, set(Char.objects.values_list('pk', flat=True)))

    def test_my_wakfu_build_is_not_copied_to_a_dofus_version(self):
        for target in ('dofus3', 'dofus2', 'retro', 'touch', 'beta'):
            with self.subTest(target=target):
                self.refused('/wakfu/copytoversion/%d/' % self.char.pk, target)

    def test_my_dofus_build_is_not_copied_to_wakfu(self):
        self.refused('/copytoversion/%d/' % self.dofus.pk, 'wakfu')

    def test_a_shared_build_is_not_copied_across_either_way(self):
        self.refused('/wakfu/copysharedtoversion/%s/' % encode_char_id(self.char.pk), 'dofus3')
        self.refused('/copysharedtoversion/%s/' % encode_char_id(self.dofus.pk), 'wakfu')

    def test_the_reason_is_told_in_french(self):
        self.refused('/fr/wakfu/copytoversion/%d/' % self.char.pk, 'dofus3', 'fr')

    def test_no_wakfu_page_offers_the_copy(self):
        for path in (self.path('solution'), '/wakfu/loadprojects/',
                     '/wakfu/s/shared/%s/' % encode_char_id(self.char.pk)):
            with self.subTest(path=path):
                page = self.text(path)
                self.assertNotIn('data-copy-version="', page)
                self.assertNotIn('value="dofus3"', page)

    def test_no_dofus_page_offers_wakfu_as_a_target(self):
        page = self.text('/loadprojects/')
        self.assertIn('data-copy-version="', page)
        self.assertNotIn('data-copy-version="wakfu"', page)

    def test_wakfu_is_no_target_with_the_flag_off(self):
        with wakfu_flag(False):
            answer = self.client.post('/copytoversion/%d/' % self.dofus.pk,
                                      {'version': 'wakfu'})
        self.assertEqual(404, answer.status_code)
