from django.contrib.auth.models import User
from django.test import TestCase

from chardata.models import BuildComment, BuildVote, CommentReport
from chardata.tests_a_supporter_badge_shows_only_for_an_active_flagged_account import _build


class HiddenBuildDiscussionTests(TestCase):

    def setUp(self):
        owner = User.objects.create_user('build-keeper')
        self.author = User.objects.create_user('comment-writer')
        self.reader = User.objects.create_user('discussion-reader')
        self.build = _build(owner)
        self.comment = BuildComment.objects.create(user=self.author, build=self.build, content='Nice set.')
        for name in ('first-reporter', 'second-reporter'):
            CommentReport.objects.create(
                user=User.objects.create_user(name), comment=self.comment, reason='spam')

    def test_a_report_cannot_hide_a_comment_on_a_build_that_is_no_longer_visible(self):
        self.client.force_login(self.reader)
        for hidden in ({'link_shared': False}, {'deleted': True}, {'game_version': 'unserved'}):
            with self.subTest(hidden=hidden):
                self.build.link_shared = True
                self.build.deleted = False
                self.build.game_version = 'dofus3'
                for field, value in hidden.items():
                    setattr(self.build, field, value)
                self.build.save(update_fields=['link_shared', 'deleted', 'game_version'])
                response = self.client.post('/reportcomment/%d/' % self.comment.pk, {'reason': 'spam'})
                self.assertEqual(404, response.status_code)
                self.assertNotIn('distinct_reports', response.json())
                self.assertEqual(2, CommentReport.objects.filter(comment=self.comment).count())
                self.comment.refresh_from_db()
                self.assertFalse(self.comment.deleted)

    def test_a_private_build_takes_no_like_or_reply(self):
        BuildVote.objects.create(user=self.reader, build=self.build, vote_type='like')
        self.build.link_shared = False
        self.build.save(update_fields=['link_shared'])
        self.client.force_login(self.reader)

        vote_url = '/votebuild/%d/' % self.build.pk
        self.assertEqual(404, self.client.post(vote_url, {'action': 'remove', 'vote_type': 'like'}).status_code)
        self.assertEqual(404, self.client.post(vote_url, {'action': 'add', 'vote_type': 'favorite'}).status_code)
        self.assertEqual(404, self.client.post('/postcomment/%d/' % self.build.pk,
                                               {'content': 'A reply.'}).status_code)
        self.assertEqual(1, BuildVote.objects.filter(build=self.build, vote_type='like').count())
        self.assertFalse(BuildVote.objects.filter(build=self.build, vote_type='favorite').exists())
        self.assertEqual(1, BuildComment.objects.filter(build=self.build).count())
