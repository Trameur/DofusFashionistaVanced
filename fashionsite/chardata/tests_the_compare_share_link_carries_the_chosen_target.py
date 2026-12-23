# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The link of a comparison keeps its ?target=, shares no build its owner did not share, and drops a token that does not read."""
from urllib.parse import parse_qs, urlsplit

from django.contrib.auth.models import User
from django.test import Client, TestCase

from chardata.encoded_char_id import encode_char_id
from chardata.models import Char
from chardata.targets import TARGET_VERSIONS, _monster_index
from chardata.tests_the_character_tab_of_the_target_picker import _make_build, _prefix
from chardata.tests_the_scripts_and_the_server_accept_the_same_target_tokens import GOOD
from fashionistapulp.structure import set_current_game_version


class TheSharedComparisonTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('sharer', 's@x.test', 'pw-42-solid')
        self.client.force_login(self.owner)

    def _pair(self, version='dofus3'):
        set_current_game_version(version)
        return [_make_build(self.owner, version, name) for name in ('Left', 'Right')]

    def _page(self, version, builds):
        return '%s/compare_sets/%s/' % (_prefix(version), '/'.join(str(build.pk) for build in builds))

    def _shared(self, version, builds, **asked):
        """(link, its target) after a click on the page's own share button."""
        url = '%s/get_compare_sharing_link/%s/' % (_prefix(version), '/'.join(str(build.pk) for build in builds))
        response = self.client.post(url + '?' + '&'.join('%s=%s' % each for each in asked.items()))
        self.assertEqual(200, response.status_code)
        link = response.content.decode('utf-8')
        return link, parse_qs(urlsplit(link).query).get('target', [None])[0]

    def _open(self, link):
        """The comparison as a visitor with no account opens it."""
        parts = urlsplit(link)
        response = Client().get('%s?%s' % (parts.path, parts.query))
        self.assertEqual(200, response.status_code)
        return response

    def test_a_monster_reaches_the_visitor_in_every_version(self):
        for version in TARGET_VERSIONS:
            with self.subTest(version=version):
                pair = self._pair(version)
                monster_id, _names, grades = _monster_index(version)[0][0]
                token = 'm%d.%d' % (monster_id, grades[0][0])
                link, carried = self._shared(version, pair, target=token)
                self.assertEqual(token, carried)
                self.assertEqual(token, self._open(link).context['best_turn_target']['token'])

    def test_typed_resistances_are_carried_as_typed(self):
        pair = self._pair()
        link, carried = self._shared('dofus3', pair, target=GOOD)
        self.assertEqual(GOOD, carried)
        self.assertEqual(GOOD, self._open(link).context['best_turn_target']['token'])

    def test_the_box_of_an_already_shared_comparison_holds_it_with_the_spell(self):
        pair = self._pair()
        Char.objects.filter(owner=self.owner).update(link_shared=True)
        response = self.client.get(self._page('dofus3', pair), {'target': 'm3384.5', 'spell_class': 'Iop'})
        link = response.context['compare_link_shared']
        self.assertTrue(link.endswith('?spell_class=Iop&target=m3384.5'), link)
        self.assertIn('?spell_class\\u003DIop\\u0026target\\u003Dm3384.5"', response.content.decode('utf-8'))

    def test_a_compared_build_as_target_is_carried_by_its_public_link(self):
        pair = self._pair()
        link, carried = self._shared('dofus3', pair, target='b%d' % pair[1].pk)
        self.assertEqual('bs%s' % encode_char_id(pair[1].pk), carried)
        self.assertIn('best_turn_target', self._open(link).context)

    def test_another_build_the_owner_has_not_shared_stays_private_and_out_of_the_link(self):
        pair = self._pair()
        third = _make_build(self.owner, 'dofus3', 'Private')
        _link, carried = self._shared('dofus3', pair, target='b%d' % third.pk)
        self.assertIsNone(carried)
        third.refresh_from_db()
        self.assertFalse(third.link_shared)
        Char.objects.filter(pk=third.pk).update(link_shared=True)
        self.assertEqual('bs%s' % encode_char_id(third.pk),
                         self._shared('dofus3', pair, target='b%d' % third.pk)[1])

    def test_a_token_that_does_not_read_is_dropped_and_the_link_is_still_given(self):
        pair = self._pair()
        stranger = _make_build(User.objects.create_user('other', 'o@x.test', 'pw-42-solid'), 'dofus3', 'Theirs')
        for token in ('nope', 'm999999999.1', 'm3384.99', 'b%d' % stranger.pk, 'bsAAAA', '%3Cscript%3E', 'x' * 300):
            with self.subTest(token=token[:20]):
                link, carried = self._shared('dofus3', pair, target=token)
                self.assertIsNone(carried)
                self.assertNotIn('?', link)
                self.assertNotIn('best_turn_target', self._open(link + '?target=' + token).context)
