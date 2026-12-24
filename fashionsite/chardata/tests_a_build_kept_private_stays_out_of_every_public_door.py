# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A live build whose link is not shared shows on no list and answers no door a shared build answers."""
from django.core.cache import cache

from chardata.encoded_char_id import encode_char_id
from chardata.models import BuildComment, BuildVote
from chardata.tests_a_deleted_shared_build_is_gone_from_every_public_door import (
    A_READER, _a_build, _Doors, wear_a_hat)


class APrivateBuildStaysPrivateTests(_Doors):

    def setUp(self):
        super().setUp()
        self.private = _a_build(self.owner, 'Privatebuild', shared=False)
        self.private_code = encode_char_id(self.private.pk)
        for char in (self.live, self.private):
            wear_a_hat(char)
        self.client.force_login(self.stranger)

    def test_no_list_holds_it(self):
        for path in ('/sharedbuilds/', '/api/v1/shared-builds/', '/user/sharer/',
                     '/sitemap-pages.xml'):
            with self.subTest(path=path):
                html = self.client.get(path, HTTP_USER_AGENT=A_READER).content.decode('utf-8')
                self.assertIn(self.live_code, html)
                self.assertNotIn(self.private_code, html)

    def test_the_api_and_the_shared_page_do_not_serve_it(self):
        for path in ('/api/v1/shared-builds/%s/', '/api/v1/shared-builds/%s/fashionista-build/',
                     '/s/privatebuild/%s/'):
            with self.subTest(path=path):
                self.assertEqual(200, self.client.get(
                    (path % self.live_code).replace('private', 'live'),
                    HTTP_USER_AGENT=A_READER).status_code)
                self.assertIn(self.client.get(path % self.private_code,
                                              HTTP_USER_AGENT=A_READER).status_code, (403, 404))

    def test_a_shared_build_opens_under_its_own_version_only(self):
        for prefix, status in (('', 200), ('/beta', 404), ('/retro', 404)):
            with self.subTest(prefix=prefix):
                self.assertEqual(status, self.client.get(
                    '%s/s/livebuild/%s/' % (prefix, self.live_code),
                    HTTP_USER_AGENT=A_READER).status_code)

    def test_nobody_votes_for_it_nor_comments_it(self):
        for char, status in ((self.live, 200), (self.private, 404)):
            with self.subTest(char=char.name):
                self.assertEqual(status, self.client.post(
                    '/votebuild/%d/' % char.pk,
                    {'vote_type': 'like', 'action': 'add'}).status_code)
                self.assertEqual(status, self.client.post(
                    '/postcomment/%d/' % char.pk,
                    {'content': 'a perfectly polite comment'}).status_code)
        self.assertFalse(BuildVote.objects.filter(build=self.private).exists())
        self.assertFalse(BuildComment.objects.filter(build=self.private).exists())

    def test_its_pieces_go_to_no_other_accounts_workshop(self):
        path = '/workshop/addsolution/%d/'
        self.assertEqual(200, self.client.post(path % self.live.pk).status_code)
        self.assertEqual(404, self.client.post(path % self.private.pk).status_code)

    def test_hiding_a_shared_build_closes_its_doors(self):
        self.client.force_login(self.owner)
        self.client.post('/hidesharinglink/%d/' % self.live.pk)
        cache.clear()
        self.live.refresh_from_db()
        self.assertEqual((False, False), (self.live.link_shared, self.live.auto_publish))
        self.client.force_login(self.stranger)
        self.assertEqual(403, self.client.get('/s/livebuild/%s/' % self.live_code,
                                              HTTP_USER_AGENT=A_READER).status_code)


class AVoteTakenBackIsOnlyYoursTests(_Doors):

    def vote(self, user, action):
        self.client.force_login(user)
        return self.client.post('/votebuild/%d/' % self.live.pk,
                                {'vote_type': 'like', 'action': action}).json()['like_count']

    def test_the_votes_of_others_stay(self):
        self.vote(self.owner, 'add')
        self.assertEqual(2, self.vote(self.stranger, 'add'))
        self.assertEqual(1, self.vote(self.stranger, 'remove'))
        self.assertEqual([self.owner.pk], list(
            BuildVote.objects.filter(build=self.live).values_list('user_id', flat=True)))
