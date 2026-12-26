from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase

from chardata.encoded_char_id import encode_char_id
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _a_build


class SharedTurnVersionTests(TestCase):

    def setUp(self):
        self.char = _a_build(User.objects.create_user('turn-reader'), 'Lantern')
        self.path = '/best_combo_linked/%s/' % encode_char_id(self.char.pk)

    def test_a_wrong_prefix_stops_before_loading_the_solution(self):
        for version, prefix in (('dofus2', ''), ('dofus3', '/dofus2')):
            self.char.game_version = version
            self.char.save()
            with self.subTest(version=version), mock.patch('chardata.spells_view.get_solution',
                                                           return_value=None) as load:
                response = self.client.post(prefix + self.path, {'per_spell': '1'})
                self.assertEqual(404, response.status_code)
                load.assert_not_called()

    def test_a_matching_version_and_a_shared_wakfu_build_still_answer(self):
        for version, prefix in (('dofus2', '/dofus2'), ('wakfu', '')):
            self.char.game_version = version
            self.char.minimal_solution = b''
            self.char.save()
            with self.subTest(version=version):
                response = self.client.post(prefix + self.path)
                self.assertEqual(200, response.status_code)
                self.assertIsNone(response.json()['best_combo'])
