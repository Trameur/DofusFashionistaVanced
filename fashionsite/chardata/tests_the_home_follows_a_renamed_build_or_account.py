"""A popular build of the home page follows a new name of the build or of its author without a new ranking."""
from unittest import mock

from django.utils import timezone

from chardata import home_view
from chardata.data_versions import current_data_version
from chardata.models import BuildVote, Char, UserAlias
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class RenamedPopularBuildTests(_Doors):

    def setUp(self):
        super().setUp()
        self.alias = UserAlias.objects.create(user=self.owner, alias='Aube')
        Char.objects.filter(owner=self.owner).update(
            solved_version=current_data_version('dofus3'), solved_time=timezone.now())
        BuildVote.objects.create(user=self.stranger, build=self.live, vote_type='like')
        self.assertEqual([('livebuild', 'Aube'), ('otherlive', 'Aube')], self._shown())

    def _shown(self):
        return [(build['name'], build['creator']) for build in self.client.get('/').context['featured_builds']]

    def test_a_renamed_build_keeps_its_place_under_its_new_name(self):
        self.live.char_name = 'Brume'
        self.live.save()
        with mock.patch.object(home_view, '_score_featured_builds') as ranking:
            self.assertEqual([('Brume', 'Aube'), ('otherlive', 'Aube')], self._shown())
        ranking.assert_not_called()

    def test_a_renamed_author_is_shown_under_the_new_name(self):
        self.alias.alias = 'Soir'
        self.alias.save()
        self.assertEqual([('livebuild', 'Soir'), ('otherlive', 'Soir')], self._shown())

    def test_unchanged_builds_are_not_read_again(self):
        with mock.patch.object(home_view, '_featured_rows', return_value=[]) as reading:
            self._shown()
        reading.assert_called_once_with([])
