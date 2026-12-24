# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A Touch card shows, each under its wait, the hits for a caster in a state, on the others in a state and on a poison."""
from django.test import SimpleTestCase
from django.utils import translation

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import castable_spells
from chardata.spells_view import _CONDITIONAL_LABELS

VERSIONS = ('touch', 'touchbeta')
PROBE, CHILD = 4242, 4243
CASTER, OTHERS, POISON = 'caster_in_a_state', 'others_in_the_state', 'poison_damage'

# {spell id: (class, row, wait, steals or not, damage at the last rank, on a critical hit)}
HELD = {
    7453: ('Ecaflip', 1, CASTER, True, '27-30', '32-32'),
    7590: ('Ecaflip', 1, CASTER, True, '37-40', '39-42'),
    7451: ('Ecaflip', 1, CASTER, True, '23-26', '26-29'),
    9633: ('Osamodas', 2, CASTER, False, '29-33', '32-36'),
    8117: ('Iop', 1, CASTER, True, '23-27', '27-31'),
    8125: ('Iop', 1, CASTER, True, '34-38', '39-43'),
    8139: ('Iop', 1, CASTER, True, '34-37', '37-40'),
    4756: ('Sadida', 1, OTHERS, False, '12-13', '14-15'),
    183: ('Sadida', 1, OTHERS, False, '12-13', '14-15'),
    194: ('Sadida', 1, OTHERS, False, '20-21', '24-25'),
    200: ('Sadida', 1, OTHERS, False, '15-16', '17-18'),
    4760: ('Sadida', 1, OTHERS, False, '16-17', '17-18'),
    7339: ('Sram', 1, POISON, True, '7-8', '9-10'),
}


def _row(effect_id, low, high, mask='A', **extra):
    row = {'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'value': 0, 'targetMask': mask,
           'triggers': 'I', 'delay': 0, 'duration': 0, 'random': 0, 'rawZone': 'P', 'isPreview': False}
    row.update(extra)
    return row


def _decode(effects, cast=()):
    from chardata.tests import itemscraper_module

    def level(rows):
        return {'minPlayerLevel': 1, 'apCost': 3, 'maxCastPerTurn': 2, 'maxStack': 0,
                'criticalHitProbability': 15, 'effects': rows, 'criticalEffect': rows}

    spells = {str(spell_id): {'id': spell_id, 'nameId': 'Probe', 'descriptionId': 'Occasionne des dommages Terre.',
                              'spellLevels': [spell_id * 10]} for spell_id in (PROBE, CHILD)}
    levels = {str(PROBE * 10): level(effects), str(CHILD * 10): level(list(cast))}
    return itemscraper_module('get_spells_touch').decode_spell(spells[str(PROBE)], levels, spells)


def _last_rank(ranges):
    return '%s-%s' % (ranges[-1].min_dam, ranges[-1].max_dam)


def _spell(version, spell_id):
    return next(spell for spells in get_damage_spells_for_version(version).values()
                for spell in spells if spell.spell_id == spell_id)


class ATouchCardShowsTheHitsThatWaitForAStateOrAPoisonTests(SimpleTestCase):

    def test_each_held_hit_has_its_row_its_wait_and_its_damage(self):
        for version in VERSIONS:
            for spell_id, (_class, index, wait, steals, normal, critical) in HELD.items():
                with self.subTest(version=version, spell=spell_id):
                    spell = _spell(version, spell_id)
                    self.assertEqual({index: wait}, spell.conditional)
                    self.assertEqual(steals, bool(spell.effects.steals and spell.effects.steals[index]))
                    self.assertEqual(normal, _last_rank(spell.effects.non_crit_ranges[index]))
                    self.assertEqual(critical, _last_rank(spell.effects.crit_ranges[index]))

    def test_no_cast_of_the_turn_counts_a_held_hit(self):
        for version in VERSIONS:
            for spell_id, (char_class, _index, wait, _steals, _normal, _critical) in HELD.items():
                with self.subTest(version=version, spell=spell_id):
                    cast = next(spell for spell in castable_spells(char_class, 200, version)
                                if spell.spell_id == spell_id)
                    every_other_row = len(cast.spell.effects.elements) - 1
                    self.assertEqual([every_other_row], [len(hits) for hits in cast.plain_alternatives])
                    self.assertEqual([wait], [when for _hit, when in cast.waiting_plain])

    def test_a_state_that_changes_the_zone_alone_adds_no_row(self):
        entry = _decode([_row(97, 10, 14, 'A,*e1066'), _row(97, 10, 14, 'A,*E1066', rawZone='X')])
        self.assertEqual(['earth'], entry['elements'])
        self.assertFalse(entry['conditional'])

    def test_a_state_with_no_line_out_of_it_is_not_a_held_copy(self):
        entry = _decode([_row(97, 10, 14), _row(97, 20, 24, 'A,*E1066,e887')])
        self.assertNotIn(CASTER, (entry['conditional'] or {}).values())

    def test_the_line_of_a_caster_in_the_state_is_held(self):
        entry = _decode([_row(97, 10, 14, 'A,*e1066'), _row(97, 20, 24, 'A,*E1066')])
        self.assertEqual([['10-14'], ['20-24']], entry['non_crit_ranges'])
        self.assertEqual({1: CASTER}, entry['conditional'])

    def test_a_spell_run_on_a_state_is_held_only_when_it_spares_the_target(self):
        cast = _row(1160, CHILD, 1, 'E869,A')
        for zone, conditional in (('C63,1,0,0', {1: OTHERS}), ('C63,0,0,0', None)):
            with self.subTest(zone=zone):
                entry = _decode([_row(97, 10, 14), cast], [_row(97, 5, 7, 'E869,A', rawZone=zone)])
                self.assertEqual(conditional, entry['conditional'])

    def test_a_spell_run_on_a_poison_is_held(self):
        cast = _row(1160, CHILD, 1, triggers='DTB|DTE', duration=2)
        entry = _decode([_row(97, 10, 14), cast], [_row(92, 5, 7, 'a,A')])
        self.assertEqual({1: POISON}, entry['conditional'])
        self.assertEqual([False, True], entry['steals'])

    def test_each_wait_is_written_in_five_languages(self):
        for wait in (CASTER, OTHERS, POISON):
            said = set()
            for language in ('en', 'fr', 'es', 'pt', 'de'):
                with translation.override(language):
                    said.add(str(_CONDITIONAL_LABELS[wait]))
            with self.subTest(wait=wait):
                self.assertEqual(5, len(said))
