# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A shared build whose saved set cannot be read is missing from the pages that need it, never a server error."""
import logging

from django.urls import reverse

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import (
    A_READER, _a_build, _Doors)


class UnreadableSetTests(_Doors):

    def setUp(self):
        super().setUp()
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def store(self, blob):
        Char.objects.filter(pk=self.live.pk).update(minimal_solution=blob)

    def test_the_spells_page_is_not_found(self):
        for blob in (b'broken', b''):
            with self.subTest(blob=blob):
                self.store(blob)
                response = self.client.get(
                    reverse('spells_linked', args=['livebuild', self.live_code]), HTTP_USER_AGENT=A_READER)
                self.assertEqual(404, response.status_code)

    def test_a_comparison_leaves_the_build_out(self):
        third = encode_char_id(_a_build(self.owner, 'Thirdlive').pk)
        self.store(b'broken')
        for codes, status in (((self.live_code, self.other_code), 404),
                              ((self.live_code, self.other_code, third), 200)):
            with self.subTest(builds=len(codes)):
                response = self.client.get('/compare_sets/%s/' % '/'.join('s' + code for code in codes),
                                           HTTP_USER_AGENT=A_READER)
                self.assertEqual(status, response.status_code)

    def test_the_turn_panels_come_back_empty(self):
        self.store(b'broken')
        combo = self.client.post(reverse('best_combo_linked', args=[self.live_code]),
                                 HTTP_USER_AGENT=A_READER)
        self.assertEqual({'best_combo': None}, combo.json())
        defense = self.client.get(reverse('best_defense_linked', args=[self.live_code]),
                                  HTTP_USER_AGENT=A_READER)
        self.assertEqual(200, defense.status_code)
