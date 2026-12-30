# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The staff tiles count the versions of their charts, recent comments leave out the hidden ones, classes have their shown name."""

import datetime

from django.contrib.auth.models import User
from django.core.cache import cache
from django.template.loader import render_to_string
from django.test import TestCase
from django.utils import timezone, translation

from chardata import admin_stats
from chardata.models import BuildComment, BuildVote, Char
from chardata.wakfu_flag_for_tests import wakfu_flag


class TheStaffFiguresTests(TestCase):

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.boss = User.objects.create_superuser('boss', 'b@x.test', 'pw-42-solid')
        for version in ('wakfu', 'dofus3'):
            build = Char.objects.create(
                owner=self.boss, name=version, char_name=version, char_class='Iop', char_build='', level=110,
                minimum_stats=b'', minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
                exclusions=b'', minimal_solution=b'x', game_version=version, link_shared=True)
            BuildComment.objects.create(user=self.boss, build=build, content='Words')
            BuildVote.objects.create(user=self.boss, build=build, vote_type='like')
        yesterday = timezone.now() - datetime.timedelta(days=1)
        for model in (Char, BuildComment, BuildVote):
            model.objects.update(created_time=yesterday)

    def test_the_tiles_count_the_versions_of_the_chart(self):
        period = admin_stats.resolve_period()
        for on, expected in ((True, 2), (False, 1)):
            with self.subTest(wakfu=on), wakfu_flag(on):
                tiles = dict(admin_stats.overview(period, None)['tiles'])
                self.assertEqual([expected] * 3, [
                    tiles[name]['recent'] for name in ('Builds created', 'Comments', 'Votes')])
                community = admin_stats.community(period, None)
                self.assertEqual([expected] * 2, [
                    sum(count for _label, count in community[name]) for name in ('comments', 'votes')])

    def test_a_hidden_comment_is_not_a_recent_one(self):
        BuildComment.objects.filter(build__game_version='wakfu').update(deleted=True)
        self.client.force_login(self.boss)
        page = self.client.get('/admin-tools/', {'tab': 'moderation'}).content.decode()
        self.assertRegex(page, r'>1</span>\s*<span class="?admin-stat-label"?>comments \(7d\)')

    def test_the_class_table_writes_the_name_players_read(self):
        dash = {'versions': {'rows': [], 'classes': {'dofus3': [('Masqueraider', 3, 100)]}}, 'filters': {}}
        with translation.override('fr'):
            page = render_to_string('chardata/admin/panel_versions.html', {'dash': dash, 'charts': {}})
        self.assertIn('<td>Zobal</td>', page)
        self.assertNotIn('Masqueraider', page)
