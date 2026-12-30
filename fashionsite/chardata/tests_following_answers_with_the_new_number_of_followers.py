"""Following and unfollowing answer with the number of followers, in words, and the profile shows it."""
from chardata.models import UserFollow
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import _Doors


class FollowerCountTests(_Doors):

    def _said(self, action, prefix=''):
        return self.client.post('%s/%s/%d/' % (prefix, action, self.owner.pk)).json()['followers']

    def test_the_answer_says_the_number_after_the_change(self):
        self.client.force_login(self.stranger)
        self.assertEqual('1 follower', self._said('follow'))
        self.assertEqual('0 followers', self._said('unfollow'))
        self.assertEqual('1 abonn\u00e9', self._said('follow', '/fr'))

    def test_the_profile_shows_the_same_words_and_takes_the_answer(self):
        UserFollow.objects.create(follower=self.stranger, followed=self.owner)
        self.client.force_login(self.stranger)
        page = self.client.get('/user/sharer/').content.decode()
        self.assertRegex(page, r'<span id="followers"[^>]*>1 follower</span>')
        self.assertIn("$('#followers').text(resp.followers)", page)
