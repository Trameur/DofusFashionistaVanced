"""The staff card of a reported comment counts and names only the reports not reviewed yet."""
from datetime import timedelta

from django.utils import timezone

from chardata.admin_tools_view import _moderation
from chardata.models import BuildComment, CommentReport
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class PendingReportsTests(_Doors):

    def test_a_dismissed_report_is_left_out_of_the_card(self):
        comment = BuildComment.objects.create(user=self.owner, build=self.live, content='Bien')
        CommentReport.objects.create(user=self.owner, comment=comment, reason='spam', processed=True)
        CommentReport.objects.create(user=self.stranger, comment=comment, reason='other')
        [card] = _moderation(timezone.now() - timedelta(days=7))['reported_comments']
        self.assertEqual(1, card['report_count'])
        self.assertNotIn(',', card['reasons'])
