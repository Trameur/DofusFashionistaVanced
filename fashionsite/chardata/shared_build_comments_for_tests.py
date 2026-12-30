# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A shared build, its owner and a reader who comments, for the tests of the comments."""
from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase

from chardata.account_deletion_fixtures import a_build
from chardata.models import BuildComment, UserAlias


class SharedBuildCase(TestCase):

    def setUp(self):
        mail.outbox = []
        self.owner = User.objects.create_user('owner', 'owner@x.test', 'pw')
        UserAlias.objects.create(user=self.owner, alias='owner', notify_comments=True)
        self.writer = User.objects.create_user('writer', 'writer@x.test', 'pw')
        self.build = a_build(self.owner, shared=True)
        self.client.force_login(self.writer)

    def comment(self, text):
        return self.client.post('/postcomment/%d/' % self.build.id, {'content': text})

    def a_comment(self, text='a fine build'):
        return BuildComment.objects.create(user=self.writer, build=self.build, content=text)
