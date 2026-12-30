# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The weapon rows of the replace window name their forge item as plain, escaped text."""
import json
from types import SimpleNamespace
from unittest import mock

import jsonpickle
from django.test import SimpleTestCase

from chardata import item_exchange
from fashionistapulp.dofus_constants import FIRE


class TheForgeItemIsPlainTextTests(SimpleTestCase):

    def test_the_name_is_encoded_as_a_string(self):
        worn = SimpleNamespace(is_mageable=False, conversions={'damage': (FIRE, 'strong')})
        patched = {'get_structure': SimpleNamespace(game_version='dofus3'),
                   'get_solution': SimpleNamespace(stats_total={}), '_switch': worn,
                   '_weapon_of': object(), '_swung': (FIRE, {FIRE: []}, {FIRE: []}),
                   '_weapon_can_crit': False, '_weapon_crit_odds': 0.0, '_get_weapon_rate': 0}
        for name, value in patched.items():
            patcher = mock.patch.object(item_exchange, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)
        with mock.patch.object(item_exchange.weapon_forge, 'item_name',
                               return_value='Fire <b>& Potion'):
            info = item_exchange._get_weapon_info(object(), object())
        sent = json.loads(jsonpickle.encode(info, unpicklable=False))
        self.assertEqual('Fire &lt;b&gt;&amp; Potion', sent['forge_item'])
