# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A poison the card lays only for each MP the target uses waits for that move: the turn's still target takes none of it."""
from django.test import SimpleTestCase

from chardata.spell_buffs import get_damage_spells_for_version
from chardata.spell_combo import Castable, best_turn, castable_spells, delayed_damage
from chardata.spell_reference import get_spell_reference

VERSIONS = ('dofus3', 'beta')
LANGUAGES = ('en', 'fr', 'es', 'pt', 'de')
ARDENT_THISTLES = 13517
BRAMBLE = 13516
TOKEN = 'target_uses_mp'
HELD = {0: TOKEN}

# Ankama's words for "each MP the target uses", lower case
SAYS = {'en': 'for each mp it uses', 'fr': 'pour chaque pm',
        'es': 'por cada pm que utilice', 'pt': 'para cada pm que ele utiliza',
        'de': 'für jeden bp'}

_STATS = {'str': 0, 'int': 600, 'cha': 0, 'agi': 0, 'pow': 0, 'dam': 0, 'cridam': 0,
          'heals': 0, 'perspedam': 0, 'perweadam': 0, 'permedam': 0, 'perrandam': 0,
          'earthdam': 0, 'firedam': 0, 'waterdam': 0, 'airdam': 0, 'neutdam': 0, 'ch': 0,
          'final': 0, 'negfinal': 0, 'pshdam': 0, 'ap': 12}


def _generator():
    from chardata.tests import itemscraper_module
    return itemscraper_module('generate_damage_spells')


def _spell(game_version):
    return next(spell for spells in get_damage_spells_for_version(game_version).values()
                for spell in spells if spell.spell_id == ARDENT_THISTLES)


def _card(game_version, language):
    for entries in get_spell_reference(game_version).values():
        for entry in entries or []:
            if entry.get('id') == ARDENT_THISTLES:
                text = (entry.get('description') or {}).get(language) or ''
                return ' '.join(text.replace('’', "'").lower().split())
    return ''


def _probe(ankama_id):
    row = {'element': 'FIRE', 'steals': False, 'heals': False, 'ranges': ['8'],
           'triggers': 'TE', 'situation': 'A|'}
    return {'ankama_id': ankama_id, 'name_en': 'Probe', 'breed_ids': [10],
            'level_requirements': [170], 'levels': [],
            'damage_templates': {'normal': [row], 'critical': []}}


class AnkamaSaysThePoisonNeedsTheTargetToMoveTests(SimpleTestCase):

    def test_the_card_lays_the_poison_for_each_mp_the_target_uses(self):
        for version in VERSIONS:
            for language in LANGUAGES:
                with self.subTest(version=version, language=language):
                    self.assertIn(SAYS[language], _card(version, language))


class TheGeneratorHoldsThePoisonBackTests(SimpleTestCase):

    def test_the_table_holds_the_poison_row_on_both_modern_clients(self):
        tables = _generator().CONDITIONAL_ROWS_BY_VERSION
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(HELD, tables[version].get(ARDENT_THISTLES))

    def test_without_the_table_the_end_of_turn_row_would_count_as_a_poison(self):
        generator = _generator()
        unlisted = generator.convert_spell(_probe(900001))
        self.assertIsNone(unlisted.conditional)
        self.assertEqual({0: 'turn_end'}, unlisted.delayed)
        listed = generator.convert_spell(_probe(ARDENT_THISTLES))
        self.assertEqual(HELD, listed.conditional)
        self.assertIsNone(listed.trigger_problem)

    def test_the_shipped_spell_holds_its_poison_back(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                self.assertEqual(HELD, _spell(version).conditional)


class TheTurnCountsNoneOfThePoisonTests(SimpleTestCase):

    def test_the_cast_lands_nothing_now_and_leaves_nothing_for_later(self):
        for version in VERSIONS:
            spell = _spell(version)
            with self.subTest(version=version):
                cast = Castable(spell, len(spell.level_req) - 1, False)
                poison = cast.effects[0]
                landed = [id(row) for alternative in cast.alternatives for row in alternative]
                self.assertNotIn(id(poison), landed)
                self.assertEqual([], cast.hits)
                self.assertEqual([TOKEN], [token for _row, token in cast.waiting_plain])

    def test_the_turn_leaves_the_spell_out_and_keeps_the_others(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                ids = {spell.spell_id for spell in castable_spells('Sadida', 200, version)}
                self.assertIn(BRAMBLE, ids)
                self.assertNotIn(ARDENT_THISTLES, ids)

    def test_the_cast_alone_deals_nothing_now_or_later(self):
        for version in VERSIONS:
            spell = _spell(version)
            cast = Castable(spell, len(spell.level_req) - 1, False)
            with self.subTest(version=version):
                total, _order = best_turn(dict(_STATS), [cast], cast.cost, game_version=version,
                                          caster_level=200)
                self.assertEqual(0, total)
                self.assertEqual({}, delayed_damage(dict(_STATS), [cast], [(cast.name, 0.0)],
                                                    game_version=version))
