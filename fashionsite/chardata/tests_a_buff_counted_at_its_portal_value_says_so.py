# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A buff the count keeps at its portal value says so on the spells page, and the count itself stays at that value."""
import json
import pickle
from types import SimpleNamespace
from unittest import mock

from django.test import SimpleTestCase, TestCase

from chardata.spell_buffs import compute_full_buff_stats, get_damage_spells_for_version

CABAL = 14617
FOCUS = 14591
LEVEL = 200
# The spell of each version whose buff rows list a portal value beside a direct one
PORTAL_SPELLS = {'dofus3': (CABAL, 'Cabal'), 'beta': (CABAL, 'Cabal'), 'dofus2': (FOCUS, 'Focus')}
VERSIONS = tuple(PORTAL_SPELLS)
LABELS = {'en': 'Through a portal', 'fr': 'Projeté dans un portail',
          'es': 'Proyectado a un portal', 'pt': 'Projetado em um portal',
          'de': 'In einem Portal gewirkt'}


def _portal_spell(version):
    return next(spell for spell in get_damage_spells_for_version(version)['Eliotrope']
                if spell.spell_id == PORTAL_SPELLS[version][0])


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _power(value, mask):
    return {'effect_id': 138, 'triggers': 'I', 'target_mask': mask,
            'dice': {'min': value, 'max': 0},
            'effect_metadata': {'characteristic': 25, 'bonus_type': 1,
                                'description': {'en': '#1{~1~2 to }#2 Power'}}}


def _raw(*rows, card='La Puissance est plus importante si le sort est projeté dans un portail.'):
    return {'ankama_id': 1, 'description_fr': card, 'levels': [{'effects': list(rows)}]}


class TheCountStaysAtThePortalValueTests(SimpleTestCase):

    def test_a_level_200_eliotrope_gets_200_power_from_its_portal_spell(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                only_it = {'Eliotrope': [_portal_spell(version)], 'default': []}
                with mock.patch('chardata.spell_buffs.get_damage_spells_for_version',
                                return_value=only_it):
                    stats = compute_full_buff_stats(
                        SimpleNamespace(char_class='Eliotrope', level=LEVEL), version)
                self.assertEqual(200, stats['pow'])

    def test_the_label_does_not_change_what_the_count_adds(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                spell = _portal_spell(version)
                caster = SimpleNamespace(char_class='Eliotrope', level=LEVEL)
                labelled = compute_full_buff_stats(caster, version)
                aggregates, digest = spell.aggregates, spell.digest
                self.addCleanup(setattr, spell, 'aggregates', aggregates)
                self.addCleanup(setattr, spell, 'digest', digest)
                spell.aggregates = []
                spell.digest = None
                self.assertEqual(labelled, compute_full_buff_stats(caster, version))


class TheGeneratorReadsThePortalFromTheMaskTests(SimpleTestCase):

    def test_a_buff_listed_through_a_portal_and_directly_is_labelled(self):
        spell = _raw(_power(100, 'a,r'), _power(200, 'a,R'))
        self.assertEqual({'buff_pow'}, _generator()._buffs_with_a_portal_twin(spell))
        self.assertEqual([('Through a portal', [0])], _generator()._label_the_portal_buffs(
            spell, [], ["'buff_pow'"], [['200']]))

    def test_a_buff_without_its_direct_twin_is_left_alone(self):
        for rows in ((_power(200, 'a,R'),), (_power(100, 'a,r'),), (_power(100, 'a'),)):
            with self.subTest(rows=rows):
                spell = _raw(*rows)
                self.assertEqual(set(), _generator()._buffs_with_a_portal_twin(spell))
                self.assertEqual([], _generator()._label_the_portal_buffs(
                    spell, [], ["'buff_pow'"], [['200']]))

    def test_the_generator_stops_when_the_card_no_longer_names_the_portal(self):
        spell = _raw(_power(100, 'a,r'), _power(200, 'a,R'), card='Augmente la Puissance.')
        with self.assertRaises(SystemExit):
            _generator()._label_the_portal_buffs(spell, [], ["'buff_pow'"], [['200']])

    def test_the_generator_stops_when_the_count_is_not_the_portal_value(self):
        spell = _raw(_power(100, 'a,r'), _power(200, 'a,R'))
        with self.assertRaises(SystemExit):
            _generator()._label_the_portal_buffs(spell, [], ["'buff_pow'"], [['100']])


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
        return next(digest for digest in digests
                    if digest.get('canonical') == PORTAL_SPELLS[version][1])

    def test_cabal_and_focus_name_the_portal_in_every_language(self):
        for version in VERSIONS:
            for language, label in LABELS.items():
                with self.subTest(version=version, language=language):
                    digest = self._digest(version, language)
                    self.assertEqual([[label, [0]]], digest['aggregates'])
