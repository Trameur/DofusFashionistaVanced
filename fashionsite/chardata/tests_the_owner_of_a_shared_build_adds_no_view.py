"""The owner reading their own shared page is not counted among its views."""
import pickle

from chardata.models import Char
from chardata.page_seen_view import read_seen_token
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import A_READER, _Doors
from chardata.util import shared_build_path
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_solution_for_tests import make_char, make_solution


class OwnViewTests(_Doors):

    def _views_after(self, char, user):
        if user is None:
            self.client.logout()
        else:
            self.client.force_login(user)
        page = self.client.get(shared_build_path(char), HTTP_USER_AGENT=A_READER)
        self.assertEqual(200, page.status_code)
        token = page.content.decode().split('data-seen="')[1].split('"')[0]
        return bool(read_seen_token(token).get('b'))

    def test_only_the_owner_is_left_out(self):
        with wakfu_flag(True):
            wakfu = make_char(self.owner)
            wakfu.link_shared = True
            wakfu.minimal_solution = pickle.dumps(make_solution(wakfu))
            wakfu.save()
            for char in (self.live, wakfu):
                with self.subTest(game=char.game_version):
                    self.assertFalse(self._views_after(char, self.owner))
                    self.assertTrue(self._views_after(char, self.stranger))
                    self.assertTrue(self._views_after(char, None))

    def test_a_guest_build_counts_every_reader(self):
        Char.objects.filter(pk=self.live.pk).update(owner=None)
        self.assertTrue(self._views_after(self.live, None))
