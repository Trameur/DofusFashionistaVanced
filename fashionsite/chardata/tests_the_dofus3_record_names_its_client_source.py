# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Dofus 3 and beta records name the client build and binary hash they were read from, mark server equality as a hypothesis, keep the attacker rounding unknown and cap a non-character at 300 only by their own data."""
from django.test import SimpleTestCase

from fashionistapulp.combat.mitigation import percent_resisted
from fashionistapulp.combat.rules import load_rules, read_record, record_path
from fashionistapulp.dofus_constants import percent_resist_cap

CLIENTS = {'dofus3': ('3.8.2.5', '33b17b59c1157ef1e2c02ef7ab93f94766e024b8'),
           'beta': ('3.8.8.17', '8187c141789a992dea3d0dc5a3373388e6387383')}
CLIENT_FIELDS = ('F', 'P', 'R', 'order', 'rounding', 'dealt_multipliers',
                 'percent_at_or_above_100', 'percent_below_0', 'percent_cap',
                 'crit_flat_on_crit_only')
NON_CHARACTER_CAP = 300


class TheDofus3RecordSourceTests(SimpleTestCase):

    def test_each_record_is_verified_on_the_client_it_was_read_from(self):
        for version, (tag, sha1) in CLIENTS.items():
            record = read_record(record_path(version))
            with self.subTest(version=version):
                self.assertEqual(tag, record['verified_on_tag'])
                for field in CLIENT_FIELDS:
                    client = [entry for entry in record['sources'][field]
                              if entry['kind'] == 'client_code']
                    self.assertTrue(client, field)
                    for entry in client:
                        self.assertIn(tag, entry['where'], field)
                        self.assertIn(sha1, entry['where'], field)
                        self.assertIn('server runs the same code is HYP', entry['where'], field)

    def test_the_stages_follow_the_client_order_and_the_attacker_rounding_stays_unknown(self):
        for version in CLIENTS:
            rules = load_rules(version)
            with self.subTest(version=version):
                self.assertEqual(('F', 'P', 'R'), rules.applied_order())
                self.assertEqual(['X', 'F', 'P', 'R'], rules.field('order'))
                self.assertEqual('unknown', rules.rounding_of('X'))
                self.assertEqual('none', rules.rounding_of('F'))
                self.assertEqual('floor_float32', rules.rounding_of('P'))
                self.assertEqual('floor_float32', rules.rounding_of('R'))
                self.assertEqual(1, rules.tolerance_per_hit)
                self.assertIs(True, rules.field('crit_flat_on_crit_only'))
                self.assertEqual('R', rules.dealt_place('spell_or_weapon'))
                self.assertEqual('R', rules.dealt_place('final_damage'))

    def test_the_unsourced_steps_are_named_as_left_out(self):
        for version in CLIENTS:
            record = read_record(record_path(version))
            with self.subTest(version=version):
                self.assertIn('unnamed final step', record['sources']['R'][0]['where'])
                self.assertIn('extra spell-side check',
                              record['sources']['crit_flat_on_crit_only'][0]['where'])
                self.assertIn('efw not read', record['sources']['rounding'][0]['where'])

    def test_a_character_stops_at_the_version_cap_and_anyone_else_at_three_hundred(self):
        for version in CLIENTS:
            rules = load_rules(version)
            with self.subTest(version=version):
                self.assertEqual(percent_resist_cap(version), rules.percent_cap(True))
                self.assertEqual(NON_CHARACTER_CAP, rules.percent_cap(False))
                self.assertEqual(percent_resist_cap(version),
                                 percent_resisted(80, True, version))
                self.assertEqual(NON_CHARACTER_CAP, percent_resisted(450, False, version))
                self.assertEqual(-40, percent_resisted(-40, False, version))

    def test_a_record_without_a_cap_leaves_anyone_else_uncapped(self):
        self.assertIsNone(load_rules('dofus2').percent_cap(False))
        self.assertEqual(450, percent_resisted(450, False, 'dofus2'))
