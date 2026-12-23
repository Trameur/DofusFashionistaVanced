# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""An invented build that holds everything a version lets a build hold, and what a copy of it says."""

import pickle

from django.core.cache import cache

from chardata.char_blobs import read_char_blob
from chardata.models import Char
from chardata.options import get_options
from chardata.piece_additions import fitting_exos, fitting_runes
from chardata.tests_an_exported_build_comes_back_the_same import (BROWSER, _RoundTrip,
                                                                  _prefix)
from chardata.wear_conditions import reasons_not_worn
from fashionistapulp import dracorune_terms, weapon_forge
from fashionistapulp.dofus_constants import STATS_NAMES
from fashionistapulp.exo_options import exo_per_item
from fashionistapulp.model import readable_runes
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionistapulp.temporix import version_has_temporix

TYPES = ('Hat', 'Cloak', 'Amulet', 'Belt', 'Boots', 'Weapon')
NAME = 'Essai rond'
COLORS = '112233,445566,778899,aabbcc,ddeeff,001122'


class CompleteBuildTestCase(_RoundTrip):

    def complete(self, game):
        """(char, {what: (item id, value)}) of a female Iop whose pieces hold what the version offers."""
        structure = get_structure(game)
        runes = readable_runes(game)
        items = [self._piece(game, structure, kind) for kind in TYPES]
        options = ({'ap_exo': 1, 'mp_exo': 0, 'range_exo': 0} if exo_per_item(game)
                   else {'ap_exo': True, 'mp_exo': False, 'range_exo': False})
        if version_has_temporix(game):
            options['temporix'] = True
        char = self._build(game, items, 'Iop', 200, {name: 100 for name, _key in STATS_NAMES},
                           {}, options)
        char.gender, char.name, char.colors, char.hidden_parts = 1, NAME, COLORS, 'hat'
        forge = [(kind, choice) for kind in weapon_forge.kinds(game)
                 for choice in weapon_forge.offer(game, kind)]
        if forge:
            char.weapon_forge = weapon_forge.write_choice(dict(forge[:1]))
        held = {}
        set_current_game_version(game)
        try:
            minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
            if runes:
                piece, key = next((item, variant.key) for item in items
                                  if dracorune_terms.is_eligible(item, structure, runes)
                                  for variant in dracorune_terms.item_variants(item, runes, structure))
                minimal.place_dracorunes([(piece.id, key)])
                held['dracorunes'] = (piece.id, key)
            taken = {item_id for item_id, _value in held.values()}
            free = [item for item in items if item.id not in taken]
            found = next(((item, fitting_runes(game, item)[0]) for item in free
                          if fitting_runes(game, item)), None)
            if found:
                piece, rune = found
                exo = next(item for item in free
                           if item is not piece and 'ap' in fitting_exos(game, item))
                minimal.place_transcendences([({piece.id}, rune['id'], rune['stat_key'])],
                                             [({exo.id}, 'ap')])
                held['transcendences'] = (piece.id, rune['id'])
                held['placed_exos'] = (exo.id, 'ap')
            char.minimal_solution = pickle.dumps(minimal)
            char.save()
        finally:
            set_current_game_version('dofus3')
        return char, held

    def _piece(self, game, structure, kind):
        for item in structure.types[200][kind]:
            stats = {structure.get_stat_by_id(stat_id).key for stat_id, _value in item.stats}
            if (item.removed or not item.ankama_id or stats & {'ap', 'mp', 'range'} or not stats
                    or getattr(item, 'classes', ()) or reasons_not_worn(game, item)
                    or not structure.get_item_name_in_language(item, 'fr')):
                continue
            weapon = structure.get_weapon_for_item(item) if kind == 'Weapon' else None
            if kind != 'Weapon' or getattr(weapon, 'convertible', {}).get('damage'):
                return item
        raise AssertionError('no %s to wear in %s' % (kind, game))

    def held_by(self, char):
        char = Char.objects.get(id=char.id)
        minimal = read_char_blob(char.minimal_solution, None, 'minimal_solution', char)
        found = {}
        for key in ('dracorunes', 'transcendences', 'placed_exos'):
            for pair in (getattr(minimal, key, None) or {}).values():
                found[key] = tuple(pair)
        return found

    def same_beside_the_pieces(self, original, copy):
        original, copy = (Char.objects.get(id=char.id) for char in (original, copy))
        for field in ('name', 'gender', 'weapon_forge'):
            self.assertEqual(getattr(original, field), getattr(copy, field), field)
        self.assertEqual(bool(get_options(original).get('temporix')),
                         bool(get_options(copy).get('temporix')))

    def paste(self, game, text):
        """The copy the import page creates from a pasted text or link."""
        cache.clear()
        page = '%s/import/text/' % _prefix(game)
        preview = self.client.post(page, {'text': text}, HTTP_ACCEPT_LANGUAGE='en',
                                   HTTP_USER_AGENT=BROWSER)
        self.assertEqual(200, preview.status_code)
        self.assertTrue(preview.context['confirm'])
        done = self.client.post(page, {
            'text': text, 'confirm': '1', 'char_class': preview.context['char_class'],
            'level': str(preview.context['level']),
            'count_token': preview.context['count_token'] or ''}, HTTP_USER_AGENT=BROWSER)
        self.assertEqual(302, done.status_code)
        return preview, Char.objects.order_by('-id').first()
