# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A buff the count keeps at its portal value says so on the spells page, and the count itself stays at that value."""
import json
import pickle
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata.spell_buffs import compute_full_buff_stats, get_damage_spells_for_version

CABAL = 14617
LEVEL = 200
VERSIONS = ('dofus3', 'beta')
LABELS = {'en': 'Through a portal', 'fr': 'Projeté dans un portail',
          'es': 'Proyectado a un portal', 'pt': 'Projetado em um portal',
          'de': 'In einem Portal gewirkt'}


def _cabal(version):
    return next(spell for spell in get_damage_spells_for_version(version)['Eliotrope']
                if spell.spell_id == CABAL)


class TheCountStaysAtThePortalValueTests(SimpleTestCase):

    def test_a_level_200_eliotrope_gets_200_power_from_cabal(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                cabal = _cabal(version)
                only_cabal = {'Eliotrope': [cabal], 'default': []}
                with mock.patch('chardata.spell_buffs.get_damage_spells_for_version',
                                return_value=only_cabal):
                    stats = compute_full_buff_stats(
                        SimpleNamespace(char_class='Eliotrope', level=LEVEL), version)
                self.assertEqual(200, stats['pow'])

    def test_the_label_does_not_change_what_the_count_adds(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                cabal = _cabal(version)
                caster = SimpleNamespace(char_class='Eliotrope', level=LEVEL)
                labelled = compute_full_buff_stats(caster, version)
                aggregates, digest = cabal.aggregates, cabal.digest
                self.addCleanup(setattr, cabal, 'aggregates', aggregates)
                self.addCleanup(setattr, cabal, 'digest', digest)
                cabal.aggregates = []
                cabal.digest = None
                self.assertEqual(labelled, compute_full_buff_stats(caster, version))


class TheSpellsPageNamesThePortalTests(TestCase):

    def _digest(self, version, language):
        from django.contrib.auth.models import User
        from chardata.models import Char
        from fashionistapulp.modelresult import ModelResultMinimal
        from fashionistapulp.structure import set_current_game_version
        set_current_game_version(version)
        self.addCleanup(set_current_game_version, 'dofus3')
        owner = User.objects.create_user('portal_' + version + language,
                                         'portal@test.local', 'pw-42-solid')
        base_input = {
            'options': {'ap_exo': False, 'mp_exo': False},
            'origin': 'generated', 'char_level': LEVEL,
            'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                                   'Intelligence': 0, 'Chance': 0, 'Agility': 0},
            'locked_equips': {},
        }
        stats = {'vit': 0, 'wis': 0, 'str': 0, 'int': 0, 'cha': 0, 'agi': 0}
        self.client.force_login(owner)
        char = Char.objects.create(
            name='Portal', char_name='portal', char_class='Eliotrope',
            char_build='build', level=LEVEL,
            minimum_stats=b'', minimum_crits=b'', stats_weight=b'',
            options=b'', inclusions=b'', exclusions=b'',
            minimal_solution=pickle.dumps(ModelResultMinimal({}, base_input, stats)),
            owner=owner, link_shared=True, game_version=version)
        prefix = '' if version == 'dofus3' else version + '/'
        page = self.client.get('/%sspells/%d/' % (prefix, char.pk),
                               HTTP_ACCEPT_LANGUAGE=language)
        self.assertEqual(200, page.status_code)
        html = page.content.decode('utf-8')
        marker = 'var spellDigests = '
        start = html.index(marker) + len(marker)
        digests, _end = json.JSONDecoder().raw_decode(html[start:])
        return next(digest for digest in digests if digest.get('canonical') == 'Cabal')

    def test_cabal_names_the_portal_in_every_language_on_dofus3_and_beta(self):
        for version in VERSIONS:
            for language, label in LABELS.items():
                with self.subTest(version=version, language=language):
                    digest = self._digest(version, language)
                    self.assertEqual([[label, [0]]], digest['aggregates'])
