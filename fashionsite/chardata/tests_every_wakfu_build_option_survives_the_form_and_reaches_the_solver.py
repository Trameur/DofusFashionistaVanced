# Copyright (C) 2026 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.

"""Each choice of the Wakfu setup form is stored, shown again and handed to the solver."""

import dataclasses
import json
import pickle
import re
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase

from chardata import wakfu_build_options as options
from chardata import wakfu_create_view, wakfu_encyclopedia_data
from chardata.models import Char
from chardata.wakfu_flag_for_tests import wakfu_flag
from chardata.wakfu_form_for_tests import wakfu_form
from fashionistapulp.structure import get_structure

GOBBALL_AMULET = 2021
STRENGTH_CATEGORY = 3

# {fields posted: (fields of WakfuChoices, arguments of solve_build)} that they must change
CHANGES = (
    ({'class': '9'}, {'class_id': 9}, {'class_id': 9}),
    ({'level': '200'}, {}, {'level': 200}),
    ({'element': ['earth', 'fire']}, {'elements': ('fire', 'earth')},
     {'elements': ('fire', 'earth')}),
    ({'reach': 'mixed', 'target': 'area'}, {'preset': 'damage_mixed_area'},
     {'preset': 'damage_mixed_area'}),
    ({'role': 'tank'}, {'preset': 'tank'}, {'preset': 'tank', 'reach': None}),
    ({'content': 'pvp'}, {'content': 'pvp'}, {'content': 'pvp'}),
    ({'movement': '50'}, {'movement': 0.5}, {'movement': 0.5}),
    ({'battleground': 'on'}, {'battleground': True}, {'battleground': True}),
    ({'min_ap': '12', 'min_range': '0'}, {'minimums': {'ap': 12, 'range': 0}},
     {'minimums': {'ap': 12, 'range': 0}}),
    ({'locked': [str(GOBBALL_AMULET)]}, {'locked': ((GOBBALL_AMULET, None),)},
     {'locked': ((GOBBALL_AMULET, None),)}),
    ({'forbidden': [str(GOBBALL_AMULET)]}, {'forbidden': (GOBBALL_AMULET,)},
     {'forbidden': (GOBBALL_AMULET,)}),
    ({'aptitudes': 'none'}, {'aptitudes': 'none'}, {'aptitudes': None}),
    ({'runes': None}, {'runes': 'none'}, {'runes': 'none'}),
    ({'rune_tier': '5'}, {'rune_tier': 5}, {'rune_tier': 5}),
    ({'sublimations': None}, {'sublimations': 'none'}, {'sublimations': 'none'}),
    ({'passives': None}, {'passives': 'none'}, {'passives': 'none'}),
    ({'pet_level': '0'}, {'pet_level': 0}, {'pet_level': 0}),
    ({'mount_level': '25'}, {'mount_level': 25}, {'mount_level': 25}),
)


class EveryWakfuBuildOptionSurvivesTheFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user('setter')

    def setUp(self):
        cache.clear()
        flag = wakfu_flag(True)
        flag.__enter__()
        self.addCleanup(flag.__exit__, None, None, None)
        self.client.force_login(self.user)
        self.structure = get_structure('wakfu')
        self.char = self.created(wakfu_form())
        self.plain = options.read(self.char)

    def created(self, form):
        self.assertEqual(302, self.client.post('/wakfu/createproject/', form).status_code)
        return Char.objects.latest('pk')

    def saved(self, **fields):
        response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk,
                                    wakfu_form(**fields))
        self.assertEqual(302, response.status_code)
        self.char.refresh_from_db()
        return options.read(self.char)

    def arguments(self, choices):
        return options.solve_arguments(self.structure, self.char.level, choices)

    def shown_form(self):
        """What a browser would post back from the setup page."""
        html = self.client.get('/wakfu/project/%d/' % self.char.pk).content.decode('utf-8')
        html = html[html.index('id="wakfu-form"'):]
        found = {}
        for tag in re.findall(r'<input[^>]*>', html):
            name = re.search(r'name="([^"]*)"', tag)
            kind = re.search(r'type="([^"]*)"', tag).group(1)
            value = re.search(r'value="([^"]*)"', tag)
            if name and (kind not in ('radio', 'checkbox') or ' checked' in tag):
                found.setdefault(name.group(1), []).append(value.group(1) if value else '')
        for name, body in re.findall(r'<select[^>]*name="([^"]*)"[^>]*>(.*?)</select>', html,
                                     re.S):
            choices = re.findall(r'<option[^>]*>', body)
            chosen = next((one for one in choices if ' selected' in one), choices[0])
            found[name] = [re.search(r'value="([^"]*)"', chosen).group(1)]
        found.pop('csrfmiddlewaretoken', None)
        return found

    def assert_shown_again(self, choices):
        level = self.char.level
        response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk, self.shown_form())
        self.assertEqual(302, response.status_code)
        self.char.refresh_from_db()
        self.assertEqual((level, choices), (self.char.level, options.read(self.char)))

    def test_a_plain_form_stores_the_defaults(self):
        self.assertEqual(options.WakfuChoices(
            class_id=8, preset='damage_melee_single', elements=('fire',)), self.plain)

    def test_each_option_changes_its_own_field_and_its_argument(self):
        plain_arguments = self.arguments(self.plain)
        plain_key = options.solve_key(plain_arguments)
        for fields, stored, expected in CHANGES:
            with self.subTest(fields=fields):
                choices = self.saved(**fields)
                self.assertEqual(dataclasses.replace(self.plain, **stored), choices)
                arguments = self.arguments(choices)
                self.assertEqual(dict(plain_arguments, **expected), arguments)
                self.assertNotEqual(plain_key, options.solve_key(arguments))
                self.assert_shown_again(choices)

    def test_the_player_state_reaches_the_solver(self):
        nation = self.structure.get_nation_ids()[1]
        choices = self.saved(wakfu_gauge='40', stasis_gauge='60', nation=str(nation),
                             citizenship='350', company_rank='3')
        state = self.arguments(choices)['state']
        self.assertEqual((40, 60, nation, 3, ((nation, 350),)), (
            state.wakfu_gauge, state.stasis_gauge, state.nation, state.company_rank,
            state.citizenship))
        self.assert_shown_again(choices)

    def test_points_by_hand_reach_the_solver_and_stay_in_the_budget(self):
        strength = min(ident for ident, (category, _cap)
                       in self.structure.aptitude_abilities.items()
                       if category == STRENGTH_CATEGORY)
        choices = self.saved(aptitudes='hand', **{'apt_%d' % strength: '7'})
        self.assertEqual({strength: 7}, self.arguments(choices)['aptitudes'])
        self.assert_shown_again(choices)
        response = self.client.post(
            '/wakfu/saveproject/%d/' % self.char.pk,
            wakfu_form(aptitudes='hand', **{'apt_%d' % strength: '9999'}))
        self.assertEqual(400, response.status_code)
        self.assertEqual({options.APTITUDES}, set(response.context['refusals']))

    def test_the_rarities_and_the_lowest_level_become_forbidden_items(self):
        items = {item.id: item for item in self.structure.get_items_list()}
        plain = self.arguments(self.plain)
        self.assertEqual((False, ()), (plain['allow_legacy'], plain['forbidden']))
        with_old = self.arguments(self.saved(rarity=[str(one) for one in range(8)]))
        self.assertTrue(with_old['allow_legacy'])
        choices = self.saved(rarity=['1', '2', '3'], min_item_level='90')
        self.assert_shown_again(choices)
        kept = set(items) - set(self.arguments(choices)['forbidden'])
        worn = [items[ident] for ident in kept
                if items[ident].type not in self.companion_types()]
        self.assertTrue(worn)
        self.assertLessEqual({item.rarity for item in worn}, {0, 1, 2, 3})
        self.assertGreaterEqual(min(item.level for item in worn), 90)

    def companion_types(self):
        return {type_id for type_id, position in self.structure.get_type_positions()
                if position in options.COMPANION_SLOTS}

    def test_a_budget_leaves_out_relics_epics_and_dear_runes(self):
        cheap = self.arguments(self.saved(budget='accessible'))
        middle = self.arguments(self.saved(budget='realistic'))
        items = self.structure.get_items_list()
        dear = {item.id for item in items if {'relic', 'epic'} & set(item.flags or ())
                or item.rarity in (5, 7)}
        self.assertTrue(dear)
        self.assertEqual(dear, set(cheap['forbidden']))
        self.assertEqual((), middle['forbidden'])
        self.assertLess(cheap['rune_tier'], middle['rune_tier'])
        self.assertLess(middle['rune_tier'], options.top_rune_tier(self.structure))

    def test_a_locked_item_outranks_its_rarity_and_never_sits_in_both_lists(self):
        relic = next(item.id for item in self.structure.get_items_list()
                     if 'relic' in (item.flags or ()))
        choices = self.saved(budget='accessible', locked=[str(relic)])
        self.assertNotIn(relic, self.arguments(choices)['forbidden'])
        moved = options.forbid(choices, relic)
        self.assertEqual(((), (relic,)), (moved.locked, moved.forbidden))
        back = options.lock(moved, relic, 'NECK')
        self.assertEqual((((relic, 'NECK'),), ()), (back.locked, back.forbidden))
        self.assertEqual((), options.allow(options.forbid(back, relic), relic).forbidden)

    def test_a_save_keeps_the_choices_the_form_does_not_show(self):
        pet = next(item.id for item in self.structure.get_items_list()
                   if item.type in self.companion_types())
        options.change(self.char, item_levels={pet: 0},
                       locked=((GOBBALL_AMULET, 'NECK'),))
        choices = self.saved(locked=[str(GOBBALL_AMULET)])
        self.assertEqual({pet: 0}, choices.item_levels)
        self.assertEqual(((GOBBALL_AMULET, 'NECK'),), choices.locked)

    def test_the_other_options_of_the_char_are_kept(self):
        from chardata.options import set_setup_choices
        set_setup_choices(self.char, {'another': 1})
        self.saved(budget='accessible')
        from chardata.char_blobs import read_char_blob
        held = read_char_blob(self.char.options, {}, 'options', self.char)
        self.assertEqual({'another', options.KEY}, set(held))

    def test_out_of_range_values_are_refused_by_name(self):
        for fields, code in (({'pet_level': '51'}, options.COMPANION),
                             ({'mount_level': '-1'}, options.COMPANION),
                             ({'rune_tier': '40'}, options.RUNES),
                             ({'wakfu_gauge': '101'}, options.STATE),
                             ({'company_rank': '-1'}, options.STATE),
                             ({'nation': '7'}, options.STATE),
                             ({'min_ap': '-1'}, options.MINIMUMS),
                             ({'min_ap': 'x'}, options.MINIMUMS),
                             ({'min_hp': '100000'}, options.MINIMUMS),
                             ({'min_item_level': str(self.char.level + 1)},
                              options.LOWEST_LEVEL),
                             ({'rarity': None}, options.RARITY)):
            with self.subTest(fields=fields):
                response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk,
                                            wakfu_form(**fields))
                self.assertEqual(400, response.status_code)
                self.assertEqual({code}, set(response.context['refusals']))
        self.char.refresh_from_db()
        self.assertEqual(self.plain, options.read(self.char))

    def test_citizen_points_without_a_nation_are_refused_and_shown_again(self):
        response = self.client.post('/wakfu/saveproject/%d/' % self.char.pk,
                                    wakfu_form(citizenship='350'))
        self.assertEqual(400, response.status_code)
        self.assertEqual({options.STATE}, set(response.context['refusals']))
        self.assertRegex(response.content.decode('utf-8'),
                         r'name="citizenship"[^>]*value="350"')

    def test_damaged_choices_read_as_the_defaults(self):
        held = options.as_stored(self.plain)
        for damage in ('text', {'class_id': 8}, dict(held, minimums=None),
                       dict(held, locked=None), dict(held, state='text'),
                       dict(held, preset='gone'), dict(held, locked=((999999999, None),)),
                       dict(held, a_later_field=1)):
            with self.subTest(damage=damage):
                self.char.options = pickle.dumps({options.KEY: damage})
                self.char.save()
                page = self.client.get('/wakfu/project/%d/' % self.char.pk)
                self.assertEqual(200, page.status_code)
                self.assertEqual(self.plain, self.saved())

    def test_the_stat_names_are_read_once_for_every_page(self):
        self.client.get('/wakfu/setup/')
        wakfu_create_view._stat_names.cache_clear()
        with mock.patch.object(wakfu_encyclopedia_data, 'stat_labels',
                               wraps=wakfu_encyclopedia_data.stat_labels) as read:
            self.client.get('/wakfu/setup/')
            self.client.get('/wakfu/project/%d/' % self.char.pk)
        self.assertEqual(1, read.call_count)

    def test_the_german_page_says_its_game_texts_are_english(self):
        for prefix, shown in (('/de', True), ('/fr', False), ('', False)):
            html = self.client.get(prefix + '/wakfu/setup/').content.decode('utf-8')
            self.assertEqual(shown, 'wakfu-game-text-notice' in html, prefix)

    def test_the_item_search_answers_ids_the_solver_knows(self):
        answer = json.loads(self.client.get(
            '/wakfu/setup/items/?q=gobball+amulet&level=110').content)
        self.assertIn(GOBBALL_AMULET, [item['id'] for item in answer['items']])
        self.assertIsNotNone(self.structure.get_item_by_id(GOBBALL_AMULET))
        self.assertEqual({'items': []},
                         self.client.get('/wakfu/setup/items/?q=g').json())
