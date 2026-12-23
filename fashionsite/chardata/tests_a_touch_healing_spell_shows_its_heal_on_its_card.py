# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from django.test import SimpleTestCase

from chardata.defense_turn import defense_rows
from chardata.spell_buffs import get_damage_spells_for_version

VERSIONS = ('touch', 'touchbeta')
# Heals that ask for something a card row does not say: cast through the Dial, or an ally the cast teleports
ASK_FOR_MORE = {7359: 'Rayon Obscur', 7379: 'Aiguille', 7989: 'Poigne de Xélor'}
PLAIN = (None, 'ally', 'enemy')
FIRST_AID, REVITALISING_WORD = 3219, 4951


def _cards(version):
    return {spell.spell_id: spell for spells in get_damage_spells_for_version(version).values() for spell in spells}


def _healed(spell, critical):
    digest = spell.get_effects_digest()
    ranks = digest.crit_dams if critical else digest.non_crit_dams
    return [sorted((row.min_dam, row.max_dam, row.element) for row in rank if row.heals) for rank in ranks]


def _defence(entry, face):
    return [sorted({(row['min'], row['max'], row['element']) for rows in rank.values() for row in rows.get(face) or []
                    if row['kind'] == 'heal' and row.get('apart') in PLAIN}) for rank in entry['rows']]


def _reader():
    from chardata.tests import itemscraper_module
    return itemscraper_module('get_spells_touch')


def _row(effect_id, low, high, mask, **extra):
    return dict({'effectId': effect_id, 'diceNum': low, 'diceSide': high, 'targetMask': mask, 'triggers': 'I',
                 'delay': 0, 'duration': 0, 'isPreview': False}, **extra)


class ATouchHealingSpellShowsItsHealOnItsCardTests(SimpleTestCase):

    def test_every_plain_heal_of_the_defence_rows_is_on_the_card(self):
        """Two readers of the client rows, one for the defence panel and one for the cards."""
        for version in VERSIONS:
            cards, compared = _cards(version), 0
            for entries in defense_rows(version).values():
                for entry in entries:
                    wanted = _defence(entry, 'normal')
                    if not any(wanted) or entry['spell_id'] in ASK_FOR_MORE:
                        continue
                    with self.subTest(version=version, spell=entry['name']):
                        card = cards.get(entry['spell_id'])
                        self.assertIsNotNone(card)
                        self.assertEqual(wanted, _healed(card, critical=False))
                        self.assertEqual(_defence(entry, 'critical'), _healed(card, critical=True))
                    compared += 1
            self.assertEqual(14, compared)

    def test_a_spell_that_only_heals_has_a_card(self):
        for version in VERSIONS:
            for spell_id, heal in ((FIRST_AID, (31, 35, 'fire')), (REVITALISING_WORD, (11, 13, 'fire'))):
                with self.subTest(version=version, spell=spell_id):
                    spell = _cards(version)[spell_id]
                    self.assertEqual([heal], _healed(spell, critical=False)[-1])
                    self.assertEqual([True], spell.effects.heals)

    def test_a_heal_is_left_out_when_its_mask_asks_for_a_state(self):
        reader = _reader()
        self.assertEqual({'heal_fire': (10, 12)}, reader.heals_of([_row(108, 10, 12, 'a')], {}, {}))
        self.assertEqual({}, reader.heals_of([_row(108, 10, 12, 'a,E580')], {}, {}))
        self.assertEqual({}, reader.heals_of([_row(108, 10, 12, 'a,T')], {}, {}))
        self.assertEqual({}, reader.heals_of([_row(108, 10, 12, 'a', delay=1)], {}, {}))

    def test_a_heal_both_faces_of_a_caster_state_give_alike_is_one_heal(self):
        reader = _reader()
        faces = [_row(108, 20, 22, 'a,*e1066'), _row(108, 20, 22, 'a,*E1066')]
        self.assertEqual({'heal_fire': (20, 22)}, reader.heals_of(faces, {}, {}))
        faces[1]['diceSide'] = 25
        self.assertEqual({}, reader.heals_of(faces, {}, {}))

    def test_a_previewed_heal_counts_only_when_a_spell_the_cast_always_sets_off_lands_it(self):
        reader = _reader()
        spells, levels = {'7': {'spellLevels': [70]}}, {'70': {'effects': [_row(108, 19, 22, 'a')]}}
        shown = _row(108, 19, 22, 'A', isPreview=True)
        self.assertEqual({}, reader.heals_of([shown], spells, levels))
        self.assertEqual({'heal_fire': (19, 22)},
                         reader.heals_of([shown, _row(1160, 7, 1, 'h,x')], spells, levels))
        self.assertEqual({}, reader.heals_of([shown, _row(1160, 7, 1, 'a,F4269')], spells, levels))
