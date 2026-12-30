"""The views of a build are grouped by thousands on the home page, a profile and the feed."""
from django.utils import timezone

from chardata.data_versions import current_data_version
from chardata.models import Char, UserFollow
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class GroupedViewsTests(_Doors):

    def test_each_page_groups_the_views_in_its_language(self):
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        Char.objects.filter(pk=self.live.pk).update(
            view_count=12345, solved_version=current_data_version('dofus3'), solved_time=timezone.now())
        self.client.force_login(self.stranger)
        for prefix, shown in (('', '12,345'), ('/fr', r'12\s345')):
            for path in ('/', '/feed/', '/user/sharer/'):
                with self.subTest(path=prefix + path):
                    page = self.client.get(prefix + path).content.decode()
                    self.assertRegex(page, shown)
