# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""A shared build copied from an address of another game opens at the address of its own game."""
import pickle

from django.contrib.auth import get_user_model

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.wakfu_solution_for_tests import ResultPageCase


class ACopyOpensAtTheAddressOfItsOwnGame(ResultPageCase):

    def test_each_game_opens_the_copy_at_its_own_address(self):
        self.char.link_shared = True
        self.char.save()
        dofus = Char.objects.create(
            owner=get_user_model().objects.create_user('other'), name='Sram', char_name='Sram',
            char_class='Sram', char_build='', level=110, minimum_stats=pickle.dumps({}),
            minimum_crits=b'', stats_weight=pickle.dumps({}), options=pickle.dumps({}),
            inclusions=b'', exclusions=b'', minimal_solution=b'', link_shared=True,
            game_version='retro')
        for prefix, char, home in (('', self.char, '/wakfu'),
                                   ('/wakfu', self.char, '/wakfu'),
                                   ('/wakfu', dofus, '/retro'),
                                   ('', dofus, '')):
            with self.subTest(prefix=prefix, version=char.game_version):
                answer = self.client.post('%s/duplicatesomeonesproject/%s/' % (prefix, encode_char_id(char.pk)))
                copy = Char.objects.latest('pk')
                self.assertNotIn(copy.pk, (self.char.pk, dofus.pk))
                self.assertEqual(char.game_version, copy.game_version)
                self.assertRedirects(answer, '%s/loadproject/%d/' % (home, copy.pk), fetch_redirect_response=False)
