"""Publishing from the build list answers with the reason the gallery hides the build."""
from unittest import mock

from chardata.gallery_visibility import refusal_sentence
from chardata.models import Char
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _a_build, _Doors, wear_a_hat


class PublishFromTheListTests(_Doors):

    def setUp(self):
        super().setUp()
        self.client.force_login(self.owner)
        self.char = _a_build(self.owner, 'Privatebuild', shared=False)
        wear_a_hat(self.char)
        self.route = '/getsharinglink/%d/' % self.char.pk

    def _refusal(self, **meta):
        with mock.patch('chardata.shared_builds_view._get_shared_build_meta', return_value=meta):
            return self.client.post(self.route, {'gallery': 1}).json()['refusal']

    def test_a_refused_build_is_published_with_its_reason(self):
        self.assertEqual(refusal_sentence('conditions'), self._refusal(is_invalid=True, has_condition_issues=True))
        self.assertTrue(Char.objects.get(pk=self.char.pk).link_shared)

    def test_an_accepted_build_has_no_reason(self):
        self.assertEqual('', self._refusal())

    def test_the_build_page_still_gets_the_link(self):
        self.assertIn('/s/privatebuild/', self.client.post(self.route).content.decode())

    def test_the_list_asks_and_shows_the_reason(self):
        page = self.client.get('/loadprojects/').content.decode()
        self.assertRegex(page, r"csrfmiddlewaretoken: '[^']*', gallery: 1}")
        self.assertRegex(page, r"getAttribute\('data-publish-refusal'\) \|\| answer\.refusal \|\|")
