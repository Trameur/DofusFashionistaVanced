"""With no build in the version read, a profile and the feed link the versions that have some."""
from chardata.models import Char, UserAlias, UserFollow
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors
from chardata.wakfu_flag_for_tests import wakfu_flag

NOTHING = {'/user/sharer/': 'No shared builds yet.',
           '/feed/': 'The people you follow haven&#x27;t shared any builds yet.'}


class EmptyInThisVersionTests(_Doors):

    def setUp(self):
        super().setUp()
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        self.client.force_login(self.stranger)

    def _move(self, **fields):
        Char.objects.filter(owner=self.owner).update(**fields)

    def _page(self, path):
        return self.client.get(path, HTTP_ACCEPT_LANGUAGE='en').content.decode().replace("haven't", 'haven&#x27;t')

    def test_the_other_version_is_linked_with_its_count(self):
        self._move(game_version='retro')
        for path, nothing in NOTHING.items():
            with self.subTest(path=path):
                page = self._page(path)
                self.assertIn('<a href="/retro%s">Dofus Retro</a> \u00b7 2 shared builds' % path, page)
                self.assertNotIn(nothing, page)
                self.assertNotIn('Dofus Retro</a> \u00b7', self._page('/retro' + path))

    def test_the_link_keeps_the_language(self):
        self._move(game_version='retro')
        for path in NOTHING:
            with self.subTest(path=path):
                self.assertIn('<a href="/fr/retro%s">Dofus Retro</a>' % path, self._page('/fr' + path))

    def test_an_alias_with_an_accent_is_carried(self):
        self._move(game_version='retro')
        UserAlias.objects.create(user=self.owner, alias='Zo\u00e9')
        self.assertIn('<a href="/retro/user/Zo%C3%A9/">', self._page('/user/Zo\u00e9/'))

    def test_nothing_shared_anywhere_says_so(self):
        for hidden in ({'link_shared': False}, {'link_shared': True, 'deleted': True},
                       {'deleted': False, 'game_version': 'retro', 'minimal_solution': b''}):
            self._move(**hidden)
            for path, nothing in NOTHING.items():
                with self.subTest(path=path, **hidden):
                    self.assertIn(nothing, self._page(path))

    def test_a_closed_game_is_not_linked(self):
        self._move(game_version='wakfu')
        for opened in (True, False):
            with wakfu_flag(opened):
                for path in NOTHING:
                    with self.subTest(path=path, opened=opened):
                        self.assertEqual(opened, '<a href="/wakfu%s">Wakfu</a>' % path in self._page(path))
