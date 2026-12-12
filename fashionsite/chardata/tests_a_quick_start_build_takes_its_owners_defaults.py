# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Quick Start build of an account starts from that account's Settings; another account and a guest get what Quick Start gave before."""
from django.test import TestCase

from chardata import user_preferences
from chardata.account_deletion_fixtures import a_password_account
from chardata.char_blobs import read_char_blob
from chardata.lock_forbid import get_all_exclusions_ids
from chardata.models import Char, CharBaseStats
from chardata.options import DOFUS_OPTIONS, get_available_options
from fashionistapulp.structure import get_structure, set_current_game_version

QUICKSTART = {'char_class': 'Iop', 'char_level': '200', 'element': 'str'}


def a_build(client, path='/quickstart/', level='200'):
    response = client.post(path, dict(QUICKSTART, char_level=level))
    assert response.status_code == 302, response.status_code
    return Char.objects.order_by('-id').first()


def stored(char):
    set_current_game_version(char.game_version)
    char = Char.objects.get(pk=char.pk)
    return {'options': read_char_blob(char.options, {}, 'options', char),
            'excluded': sorted(get_all_exclusions_ids(char)),
            'distribution': char.allow_points_distribution,
            'publish': char.auto_publish,
            'scrolls': sorted(set(CharBaseStats.objects.filter(char=char)
                                  .values_list('scrolled_value', 'total_value')))}


class _QuickStarts(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.other = a_password_account('neighbour', 'neighbour@test.local')
        set_current_game_version('dofus3')
        first = get_available_options()['dofuses'][0]['key']
        self.forbidden = get_structure().get_item_by_name(DOFUS_OPTIONS[first]).id
        dofus_fields = {entry['key']: 'on' for entry in get_available_options()['dofuses']}
        dofus_fields[first] = None
        dofus_fields.update((name, 'on') for name in ('prysmaradite', 'trophies')
                            if get_available_options().get(name))
        user_preferences.set_new_build_defaults(self.owner, 'dofus3', {
            'groups': ['exos', 'dofus', 'scrolls', 'points'],
            'fields': dict(dofus_fields, ap_exo='no', mp_exo='no', range_exo='yes',
                           scrolling='clean', choose_stats=None)})
        user_preferences.set_flag(self.owner, user_preferences.PUBLISH_NEW_BUILDS, False)

    def build_of(self, user, **kwargs):
        if user is None:
            self.client.logout()
        else:
            self.client.force_login(user)
        return stored(a_build(self.client, **kwargs))


class TheOwnersBuildTakesTheDefaultsTests(_QuickStarts):

    def test_the_stored_groups_reach_the_build(self):
        build = self.build_of(self.owner)
        self.assertEqual((False, False, True),
                         tuple(build['options'][key] for key in ('ap_exo', 'mp_exo', 'range_exo')))
        self.assertIn(self.forbidden, build['excluded'])
        self.assertEqual([(0, 0)], build['scrolls'])
        self.assertFalse(build['distribution'])
        self.assertFalse(build['publish'])

    def test_the_groups_left_at_the_site_defaults_stay_as_quick_start_sets_them(self):
        build = self.build_of(self.owner)
        plain = self.build_of(self.other)
        for key in ('dragoturkey', 'seemyool', 'rhineetle', 'prysmaradite', 'shields'):
            self.assertEqual(plain['options'].get(key), build['options'].get(key), key)

    def test_another_version_keeps_the_site_defaults(self):
        mine = self.build_of(self.owner, path='/retro/quickstart/')
        theirs = self.build_of(self.other, path='/retro/quickstart/')
        self.assertEqual(dict(theirs, publish=False), mine)


class EveryoneElseKeepsQuickStartAsItWasTests(_QuickStarts):

    def test_another_account_gets_the_site_defaults(self):
        build = self.build_of(self.other)
        self.assertNotIn(self.forbidden, build['excluded'])
        self.assertNotEqual([(0, 0)], build['scrolls'])
        self.assertTrue(build['distribution'])
        self.assertTrue(build['publish'])

    def test_a_guest_gets_the_site_defaults(self):
        guest = self.build_of(None)
        other = self.build_of(self.other)
        self.assertEqual(dict(other, publish=False), guest)


class AGroupKeepsItsLevelDefaultsBesideTheStoredFieldTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.client.force_login(self.owner)

    def test_a_range_exo_alone_gives_a_level_100_build_no_ap_or_mp_exo(self):
        from chardata.tests_the_setup_more_options_post_todays_build_until_the_player_changes_them import drawn_values
        from chardata.tests_the_setup_page_draws_the_live_weights_panel import _Page
        page = _Page(self.client.get('/settings/').content.decode('utf-8'))
        data = {name: value for name, value in drawn_values(page).items() if value is not None}
        data.update(new_builds='1', range_exo='yes')
        self.assertEqual(200, self.client.post('/settings/save/', data).status_code)
        build = stored(a_build(self.client, level='100'))
        self.assertEqual((False, False, True),
                         tuple(build['options'][key] for key in ('ap_exo', 'mp_exo', 'range_exo')))


def a_passive_above(level):
    """(field, spell id) of an offered passive whose every source is above the level."""
    from chardata.required_passives import FIELD, offered_passives
    set_current_game_version('dofus3')
    spell_id = next(spell_id for spell_id, needed, _items, _sets in offered_passives()
                    if level < needed <= 200)
    return FIELD % spell_id, spell_id


class APassiveAboveTheLevelIsNotRequiredTests(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = a_password_account()
        self.client.force_login(self.owner)

    def test_a_level_100_quick_start_build_drops_a_stored_higher_passive(self):
        from fashionistapulp.model import REQUIRED_PASSIVES_OPTION
        field, spell_id = a_passive_above(100)
        user_preferences.set_new_build_defaults(
            self.owner, 'dofus3', {'groups': ['passives'], 'fields': {field: 'on'}})
        high = stored(a_build(self.client))
        low = stored(a_build(self.client, level='100'))
        self.assertIn(spell_id, high['options'].get(REQUIRED_PASSIVES_OPTION, []))
        self.assertNotIn(spell_id, low['options'].get(REQUIRED_PASSIVES_OPTION, []))
