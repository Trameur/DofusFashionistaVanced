# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A profile states every public build of its owner in the version read, not only the ones it lists."""
from chardata.models import Char
from chardata.profile_view import PROFILE_BUILDS_PAGE_SIZE
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import A_READER, _Doors


class ProfileTotalTests(_Doors):

    def test_the_total_counts_public_builds_of_the_version_read(self):
        Char.objects.bulk_create([
            Char(name='Paper', char_class='Iop', level=200, owner=self.owner, link_shared=True,
                 game_version='dofus3', minimal_solution=b'x') for _ in range(PROFILE_BUILDS_PAGE_SIZE)])
        for fields in ({'link_shared': False}, {'link_shared': True, 'deleted': True},
                       {'link_shared': True, 'game_version': 'retro'}):
            Char.objects.create(name='Apart', char_class='Iop', level=200, owner=self.owner, **fields)
        response = self.client.get('/user/sharer/', HTTP_USER_AGENT=A_READER)
        self.assertEqual(PROFILE_BUILDS_PAGE_SIZE, len(response.context['builds']))
        self.assertEqual(PROFILE_BUILDS_PAGE_SIZE + 2, response.context['total_builds'])
        self.assertContains(
            response, '<span class="profile-stat-value">%d</span>' % (PROFILE_BUILDS_PAGE_SIZE + 2))
