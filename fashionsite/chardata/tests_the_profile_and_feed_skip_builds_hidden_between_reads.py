from unittest import mock

from django.db.models import QuerySet

from chardata.models import Char
from chardata.profile_view import _latest_builds
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class ProfileVisibilityTests(_Doors):

    def test_a_build_hidden_after_the_id_lookup_is_skipped(self):
        in_bulk = QuerySet.in_bulk

        def hide_then_read(rows):
            Char.objects.filter(pk=self.live.pk).update(link_shared=False)
            return in_bulk(rows)

        with mock.patch.object(QuerySet, 'in_bulk', hide_then_read):
            latest = _latest_builds([self.owner.pk], 'dofus3', 20)
        self.assertEqual([self.other_live], latest)
