"""The feed names a build with a made-up name by its class and level, as the profile does."""
from chardata.models import Char, UserFollow
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class FeedNameTests(_Doors):

    def test_a_made_up_name_becomes_the_class_and_the_level(self):
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        Char.objects.filter(pk=self.live.pk).update(name='NoName', char_name='')
        Char.objects.filter(pk=self.other_live.pk).update(name='   200 copy', char_name='')
        self.client.force_login(self.stranger)
        for path, row in (('/feed/', 'feed-name'), ('/user/sharer/', 'profile-build-name')):
            with self.subTest(path=path):
                page = self.client.get(path).content.decode()
                names = [part.split('</div>')[0] for part in page.split('<div class="%s">' % row)[1:]]
                self.assertEqual(2, len(names))
                for name in names:
                    self.assertIn('Iop 200', name)
                    self.assertNotIn('NoName', name)
                    self.assertNotIn('copy', name)
