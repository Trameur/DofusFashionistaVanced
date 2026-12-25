# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The random link skips builds the gallery cannot open."""
from chardata.encoded_char_id import encode_char_id
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _a_build
from chardata.wakfu_solution_for_tests import ResultPageCase


class OnlyReadableBuildsAreFoundByChanceTests(ResultPageCase):
    def setUp(self):
        super().setUp()
        self.char.link_shared = True
        self.char.save()
        self.dofus = _a_build(self.owner, 'Lanterne')
        self.client.logout()

    def test_random_returns_to_the_right_gallery_without_a_readable_set(self):
        for prefix, char in (('', self.dofus), ('/wakfu', self.char)):
            for blob in (b'', b'unreadable'):
                with self.subTest(prefix=prefix, blob=blob):
                    char.minimal_solution = blob
                    char.save()
                    response = self.client.get(prefix + '/random/', HTTP_ACCEPT_LANGUAGE='en')
                    self.assertEqual(302, response.status_code)
                    self.assertEqual(prefix + '/sharedbuilds/', response['Location'])

    def test_a_readable_build_is_still_found_among_unreadable_ones(self):
        self.dofus.char_name = '..'
        self.dofus.save()
        broken = _a_build(self.owner, 'Unreadable')
        broken.minimal_solution = b'unreadable'
        broken.save()
        response = self.client.get('/fr/random/')
        self.assertEqual('/fr/s/iop-200/%s/' % encode_char_id(self.dofus.pk), response['Location'])
        self.assertEqual(200, self.client.get(response['Location']).status_code)
