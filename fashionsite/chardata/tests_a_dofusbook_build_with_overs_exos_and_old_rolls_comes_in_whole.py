# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Every roll of a DofusBook build comes in: an over up to the smithmagic limit, an AP and an MP exo, and an old roll above what its piece reaches today."""
from unittest import mock

from django.test import TestCase

from chardata import dofusbook_import, text_build_view
from chardata.dofusbook_rune_fixtures import code_of, opener, slot_code
from chardata.lock_forbid import get_stat_overrides
from chardata.models import Char
from chardata.roll_limits import smithmagic_limits
from fashionistapulp.structure import get_structure, set_current_game_version


class ADofusbookBuildWithOversExosAndOldRollsComesInWholeTests(TestCase):
    version = 'dofus3'
    prefix = ''
    link = 'https://www.dofusbook.net/fr/stuff/7894460-iop-200'

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.structure = get_structure(self.version)
        hat, cloak, belt, ring = (self.piece(name) for name in ('Hat', 'Cloak', 'Belt', 'Ring'))
        self.worn = {'Hat': (hat, {'vit': self.most(hat, 'vit')}),
                     'Cloak': (cloak, {'ap': 1}),
                     'Belt': (belt, {'mp': 1}),
                     'Ring': (ring, {'dam': self.most(ring, 'dam') + 1, 'ch': self.most(ring, 'ch') + 1})}

    def piece(self, type_name):
        """A piece with vitality, and without AP, MP, damage nor critical hits."""
        absent = {self.structure.get_stat_by_key(key).id for key in ('ap', 'mp', 'dam', 'ch')}
        vitality = self.structure.get_stat_by_key('vit').id
        return next(item for item in self.structure.get_items_list()
                    if self.structure.get_type_name_by_id(item.type) == type_name
                    and not item.removed and item.ankama_id and item.level <= 200
                    and self.structure.get_item_by_ankama_id(item.ankama_id) is item
                    and dict(item.stats).get(vitality, 0) > 0 and not absent & set(dict(item.stats)))

    def most(self, item, key):
        return smithmagic_limits(self.structure, item, [key])[key]

    def payload(self):
        found = {'stuff': {'name': 'Old pieces', 'character_level': 200, 'stuffItem': {}},
                 'items': [], 'fmItems': {}, 'fmGlobal': {}}
        for number, (type_name, (item, rolls)) in enumerate(self.worn.items(), start=1):
            found['items'].append({'id': number, 'official': item.ankama_id, 'name': item.name})
            found['stuff']['stuffItem'][slot_code(type_name)] = number
            found['fmItems'][slot_code(type_name)] = {code_of(key): value for key, value in rolls.items()}
        return found

    def post(self, **fields):
        real, payload = dofusbook_import.read_build, self.payload()
        with mock.patch.object(text_build_view, 'read_build',
                               lambda url, opener_=None: real(url, opener=opener(payload))):
            return self.client.post(self.prefix + '/import/text/', dict(fields, text=self.link))

    def test_no_roll_is_refused_in_the_preview(self):
        page = self.post()
        self.assertEqual(200, page.status_code)
        self.assertEqual([], list(page.context['oversized_rolls']))
        self.assertEqual([], list(page.context['refused_rolls']))

    def test_every_roll_is_on_the_build(self):
        self.assertEqual(302, self.post(confirm='1', char_class='Iop', level='200').status_code)
        stored = get_stat_overrides(Char.objects.order_by('-id').first())
        self.assertEqual({item.id: {self.structure.get_stat_by_key(key).id: value for key, value in rolls.items()}
                          for item, rolls in self.worn.values()}, stored)


class TouchDofusbookBuildWithOversExosAndOldRollsComesInWholeTests(
        ADofusbookBuildWithOversExosAndOldRollsComesInWholeTests):
    version = 'touch'
    prefix = '/touch'
    link = 'https://touch.dofusbook.net/fr/stuff/7894460-iop-200'


class RetroDofusbookBuildWithOversExosAndOldRollsComesInWholeTests(
        ADofusbookBuildWithOversExosAndOldRollsComesInWholeTests):
    version = 'retro'
    prefix = '/retro'
    link = 'https://retro.dofusbook.net/fr/stuff/7894460-iop-200'
