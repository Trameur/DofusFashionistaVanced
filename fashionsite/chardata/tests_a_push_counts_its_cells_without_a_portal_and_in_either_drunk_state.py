# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A push is counted at the cells it moves without a portal, and asks for no caster state when two states where one is always on both give it."""
from django.test import SimpleTestCase

from chardata.spell_reference import push_info
from chardata.tests import itemscraper_module

VERSIONS = ('dofus3', 'beta')
LIGHTNING_FIST, SERMON = 14576, 14613
ALCOHOLIC_BREATH, MELANCHOLY, NAUSEA = 12784, 12794, 12814
DRUNK, SOBER = 498, 3531


def _push(cells, mask):
    return {'effect_id': 5, 'dice': {'min': cells, 'max': 0}, 'target_mask': mask}


def _read(*effects):
    push, = itemscraper_module('store_spell_reference')._push_per_rank([{'effects': list(effects)}])
    return push


class TheReaderTests(SimpleTestCase):

    def test_the_longer_push_through_a_portal_loses_to_the_plain_one(self):
        self.assertEqual({'cells': 2, 'damaging': True}, _read(_push(2, 'a,A,r'), _push(4, 'a,A,R')))

    def test_a_push_made_through_a_portal_alone_is_kept(self):
        self.assertEqual({'cells': 4, 'damaging': True}, _read(_push(4, 'a,A,R')))

    def test_the_same_push_drunk_and_sober_needs_neither(self):
        self.assertEqual({'cells': 2, 'damaging': True},
                         _read(_push(2, 'a,A,*E%d' % SOBER), _push(2, 'a,A,*E%d' % DRUNK)))

    def test_a_push_in_one_of_the_two_states_keeps_its_state(self):
        needs = {'state': SOBER, 'present': True}
        self.assertEqual({'cells': 1, 'damaging': True, 'needs': needs}, _read(_push(1, 'a,A,*E%d' % SOBER)))
        self.assertEqual({'cells': 3, 'damaging': True, 'needs': needs, 'otherwise': 2},
                         _read(_push(3, 'a,A,*E%d' % SOBER), _push(2, 'a,A,*E%d' % DRUNK)))


class TheStoredReferenceTests(SimpleTestCase):

    def test_each_spell_pushes_as_far_as_its_card_says(self):
        expected = {LIGHTNING_FIST: {'cells': 2, 'damaging': True}, SERMON: {'cells': 2, 'damaging': True},
                    ALCOHOLIC_BREATH: {'cells': 2, 'damaging': True},
                    MELANCHOLY: {'cells': 1, 'damaging': True, 'needs': {'state': SOBER, 'present': True}},
                    NAUSEA: {'cells': 1, 'damaging': True, 'needs': {'state': DRUNK, 'present': True}}}
        for version in VERSIONS:
            for spell_id, push in expected.items():
                with self.subTest(version=version, spell_id=spell_id):
                    self.assertEqual(push, push_info(version, spell_id))
