"""A profile and the feed list, link and count only the shared builds whose page opens."""
from chardata.models import Char, UserFollow
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import A_READER, _a_build, _Doors


class BuildsWithoutASetTests(_Doors):

    def setUp(self):
        super().setUp()
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        empty = _a_build(self.owner, 'Emptybuild')
        Char.objects.filter(pk=empty.pk).update(minimal_solution=b'')
        self.client.force_login(self.stranger)

    def test_every_listed_build_opens(self):
        for path in ('/user/sharer/', '/feed/'):
            with self.subTest(path=path):
                links = [build['link'] for build in self.client.get(path).context['builds']]
                self.assertEqual(2, len(links))
                self.assertEqual({200}, {self.client.get(link, HTTP_USER_AGENT=A_READER).status_code
                                         for link in links})

    def test_the_total_is_the_number_of_listed_builds(self):
        self.assertEqual(2, self.client.get('/user/sharer/').context['total_builds'])
