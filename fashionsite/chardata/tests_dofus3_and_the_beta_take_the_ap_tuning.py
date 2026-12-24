# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Dofus 3 takes the AP tuning of the weights at every level and its Beta below level 200, and no version floors the crit weight."""
from types import SimpleNamespace

from django.test import SimpleTestCase, TestCase

PLAIN_VERSIONS = ('dofus2', 'touch', 'retro')
ELEMENTS = {1: {'int'}, 2: {'str', 'int'}, 3: {'str', 'int', 'agi'},
            4: {'str', 'int', 'cha', 'agi'}}
CLASSES = ('Feca', 'Osamodas', 'Enutrof', 'Sram', 'Xelor', 'Ecaflip', 'Eniripsa',
           'Iop', 'Cra', 'Sadida', 'Sacrier', 'Pandawa', 'Rogue', 'Masqueraider',
           'Foggernaut', 'Eliotrope', 'Huppermage', 'Ouginak', 'Forgelance')
FORMER_CRIT_FLOOR_CLASSES = ('Cra', 'Iop', 'Masqueraider', 'Sacrier', 'Xelor')


def weights(version, aspects, race='Feca', level=200):
    from chardata.smart_build import _set_weights
    char = SimpleNamespace(char_class=race, level=level, game_version=version)
    return _set_weights(char, set(aspects), apply=False)


class TheApWeightFollowsTheElementCountOnDofus3Tests(SimpleTestCase):

    def test_dofus3_ap_weight_per_element_count(self):
        for count, expected in ((1, 22080), (2, 37100), (3, 34200), (4, 23240)):
            with self.subTest(elements=count):
                w = weights('dofus3', ELEMENTS[count])
                self.assertEqual(expected, w['ap'])
                self.assertEqual(2400, w['ap_before_floor'])

    def test_glasscannon_raises_the_ap_weight_with_the_characteristics(self):
        self.assertEqual(33120, weights('dofus3', {'int', 'glasscannon'})['ap'])

    def test_every_level_multiplies_its_ap_weight_as_level_200_does(self):
        for count, aspects in ELEMENTS.items():
            top = weights('dofus3', aspects)
            for level in (1, 60, 100, 150, 199):
                with self.subTest(level=level, elements=count):
                    w = weights('dofus3', aspects, level=level)
                    self.assertEqual(round((20 + level / 2) * 20), w['ap_before_floor'])
                    self.assertAlmostEqual(top['ap'] / top['ap_before_floor'],
                                           w['ap'] / w['ap_before_floor'], delta=0.01)

    def test_the_beta_weighs_ap_as_dofus3_below_level_200(self):
        for count, aspects in ELEMENTS.items():
            for level in (1, 60, 100, 150, 199):
                with self.subTest(level=level, elements=count):
                    main, beta = (weights(version, aspects, level=level) for version in ('dofus3', 'beta'))
                    self.assertGreater(beta['ap'], beta['ap_before_floor'])
                    self.assertEqual((main['ap'], main['ap_before_floor']), (beta['ap'], beta['ap_before_floor']))

    def test_the_beta_keeps_its_ap_weight_at_level_200(self):
        for count, aspects in ELEMENTS.items():
            with self.subTest(elements=count):
                w = weights('beta', aspects)
                self.assertEqual(2400, w['ap'])
                self.assertNotIn('ap_before_floor', w)

    def test_a_build_without_element_keeps_its_ap_weight(self):
        for version in ('dofus3', 'beta'):
            for level, expected in ((100, 1400), (200, 2400)):
                with self.subTest(version=version, level=level):
                    w = weights(version, {'vit'}, level=level)
                    self.assertEqual(expected, w['ap'])
                    self.assertNotIn('ap_before_floor', w)

    def test_other_versions_keep_the_ap_weight(self):
        for version in PLAIN_VERSIONS:
            for count, aspects in ELEMENTS.items():
                with self.subTest(version=version, elements=count):
                    w = weights(version, aspects)
                    self.assertEqual(2400, w['ap'])
                    self.assertNotIn('ap_before_floor', w)
                    self.assertEqual(1400, weights(version, aspects, level=100)['ap'])


class TheCritWeightHasNoFloorOnDofus3Tests(SimpleTestCase):

    def test_the_former_floor_classes_keep_the_crit_weight_for_every_element_count(self):
        for race in FORMER_CRIT_FLOOR_CLASSES:
            for count in ELEMENTS:
                with self.subTest(race=race, elements=count):
                    w = weights('dofus3', ELEMENTS[count], race=race)
                    self.assertEqual(240, w['ch'])
                    self.assertNotIn('ch_before_floor', w)

    def test_no_class_takes_a_crit_floor_at_any_level(self):
        for level in (1, 60, 100, 150, 199, 200):
            for race in CLASSES:
                with self.subTest(level=level, race=race):
                    w = weights('dofus3', {'int'}, race=race, level=level)
                    self.assertEqual(240, w['ch'])
                    self.assertNotIn('ch_before_floor', w)

    def test_the_dofus3_tuning_carries_no_crit_floor(self):
        from chardata.smart_build import VERSION_WEIGHT_TUNING
        self.assertIn('ap_per_char', VERSION_WEIGHT_TUNING['dofus3'])
        self.assertNotIn('crit_per_char', VERSION_WEIGHT_TUNING['dofus3'])

    def test_other_versions_keep_the_crit_weight_for_every_class(self):
        for version in ('beta',) + PLAIN_VERSIONS:
            for race in CLASSES:
                with self.subTest(version=version, race=race):
                    w = weights(version, {'int'}, race=race)
                    self.assertEqual(240, w['ch'])
                    self.assertNotIn('ch_before_floor', w)

    def test_the_crit_aspects_keep_their_weight(self):
        self.assertEqual(2800, weights('dofus3', {'int', 'crit'}, race='Iop')['ch'])
        self.assertEqual(-80, weights('dofus3', {'int', 'noncrit'}, race='Iop')['ch'])
        for aspect in ('crit', 'noncrit'):
            with self.subTest(aspect=aspect):
                w = weights('dofus3', {'int', aspect}, race='Iop')
                self.assertNotIn('ch_before_floor', w)


class FinalDamageKeepsTwelvePowerPerPercentTests(SimpleTestCase):

    def _per_power(self, w):
        return ((w['permedam'] + w['perrandam']) / w['pow'],
                (w['perweadam'] + w['perspedam']) / w['pow'])

    def test_dofus3_beta_and_dofus2_pay_twelve_power_per_percent(self):
        for version in ('dofus3', 'beta', 'dofus2'):
            for count, aspects in ELEMENTS.items():
                with self.subTest(version=version, elements=count):
                    for value in self._per_power(weights(version, aspects)):
                        self.assertAlmostEqual(12, value, delta=0.02)

    def test_dofus3_has_no_final_damage_tuning(self):
        from chardata.smart_build import VERSION_WEIGHT_TUNING
        self.assertNotIn('final_damage_per_pow', VERSION_WEIGHT_TUNING['dofus3'])

    def test_touch_and_retro_keep_final_damage_at_zero(self):
        for version in ('touch', 'retro'):
            w = weights(version, {'int'})
            for key in ('permedam', 'perrandam', 'perweadam', 'perspedam'):
                with self.subTest(version=version, key=key):
                    self.assertEqual(0, w[key])


class ItemEffectsReadTheBuildWeightsOnDofus3Tests(SimpleTestCase):

    def _terms(self, version, objective_values):
        from fashionistapulp.model import Model
        from fashionistapulp.structure import (get_structure,
                                               set_current_game_version)
        self.addCleanup(set_current_game_version, 'dofus3')
        set_current_game_version(version)
        model = Model.__new__(Model)
        model.structure = get_structure(version)

        class Collector(object):
            def __init__(self):
                self.terms = {}

            def add_to_of(self, category, item_id, weight):
                key = (category, item_id)
                self.terms[key] = self.terms.get(key, 0) + weight

        model.problem = Collector()
        model.add_weird_item_weights_to_objective_funcion(objective_values, 200)

        def term(name):
            return model.problem.terms[('p', model.structure.get_item_by_name(name).id)]
        term.terms = model.problem.terms
        return term

    def _equivalents(self, name, element_count, version='dofus3'):
        from fashionistapulp.item_effects import load_effect_table
        for entry in load_effect_table(version)['items'].values():
            if entry['name']['site'] == name:
                return entry['equivalents_by_elements'][str(element_count)]
        raise KeyError(name)

    def test_dofus3_pays_the_table_ap_at_the_floored_weight_and_crit_at_the_weight(self):
        w = weights('dofus3', {'int'}, race='Iop')
        term = self._terms('dofus3', w)
        self.assertEqual(22080, w['ap'])
        self.assertEqual(240, w['ch'])
        self.assertAlmostEqual(self._equivalents('Prysipitate-O-Mat', 1)['ap'] * w['ap'],
                               term('Prysipitate-O-Mat'))
        self.assertAlmostEqual(self._equivalents('Surpryz', 1)['ch'] * w['ch'],
                               term('Surpryz'))

    def test_dofus3_ignores_the_keys_before_the_floors(self):
        w = dict(weights('dofus3', {'int'}, race='Iop'), ch_before_floor=240)
        bare = {k: v for k, v in w.items() if k not in ('ap_before_floor', 'ch_before_floor')}
        with_keys = self._terms('dofus3', w).terms
        self.assertTrue(with_keys)
        self.assertEqual(self._terms('dofus3', bare).terms, with_keys)

    def test_beta_reads_the_weights_it_is_given(self):
        w = weights('dofus3', {'int'}, race='Iop')
        term = self._terms('beta', w)
        self.assertAlmostEqual(self._equivalents('Surpryz', 1, 'beta')['ch'] * w['ch'], term('Surpryz'))
        abyssal = self._equivalents('Abyssal Dofus', 1, 'beta')
        self.assertAlmostEqual(abyssal['ap'] * w['ap'] + abyssal['mp'] * w['mp'], term('Abyssal Dofus'))
        self.assertAlmostEqual(self._equivalents('Prysipitate-O-Mat', 1, 'beta')['ap'] * w['ap'],
                               term('Prysipitate-O-Mat'))


class TheKeysBeforeTheFloorsSurviveTheWeightsStoreTests(TestCase):

    def _char(self, w):
        import pickle
        from django.contrib.auth.models import User
        from chardata.models import Char
        owner = User.objects.create_user('floorkeys', 'fk@test.local', 'pw-floor-81')
        char = Char.objects.create(
            name='Fk', char_name='fk', char_class='Iop', char_build='build',
            level=200, minimum_stats=b'', minimum_crits=b'',
            stats_weight=pickle.dumps(w), options=b'', inclusions=b'',
            exclusions=b'', aspects=pickle.dumps({'int'}),
            owner=owner, link_shared=False, game_version='dofus3')
        return owner, char

    def _stored_with_the_old_crit_floor(self):
        return dict(weights('dofus3', {'int'}, race='Iop'), ch=1200, ch_before_floor=240)

    def test_a_new_build_stores_the_ap_key_and_no_crit_key(self):
        w = weights('dofus3', {'int'}, race='Iop')
        self.assertEqual(2400, w['ap_before_floor'])
        self.assertNotIn('ch_before_floor', w)

    def test_get_and_set_keep_the_keys_and_the_objective_skips_them(self):
        from chardata.char_blobs import read_char_blob
        from chardata.stats_weights import get_stats_weights, set_stats_weights
        from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS
        _owner, char = self._char(self._stored_with_the_old_crit_floor())
        stored = get_stats_weights(char)
        self.assertEqual(2400, stored['ap_before_floor'])
        self.assertEqual(1200, stored['ch'])
        self.assertEqual(240, stored['ch_before_floor'])
        set_stats_weights(char, stored)
        char.refresh_from_db()
        again = read_char_blob(char.stats_weight, {}, 'stats_weight')
        self.assertEqual(2400, again['ap_before_floor'])
        self.assertEqual(240, again['ch_before_floor'])
        self.assertIn('ap_before_floor', NON_STAT_WEIGHT_KEYS)
        self.assertIn('ch_before_floor', NON_STAT_WEIGHT_KEYS)

    def test_saving_the_weights_page_keeps_the_keys_before_the_floors(self):
        from chardata.char_blobs import read_char_blob
        from chardata.models import Char
        from chardata.stats_weights import get_stats_weights
        from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS
        w = self._stored_with_the_old_crit_floor()
        owner, char = self._char(w)
        shown = get_stats_weights(char)
        posted = {'weight_%s' % key: str(int(value)) for key, value in shown.items()
                  if key not in NON_STAT_WEIGHT_KEYS}
        posted['weight_vit'] = '77'
        self.client.force_login(owner)
        response = self.client.post('/statspost/%d/' % char.id, posted)
        self.assertEqual(200, response.status_code)
        after = read_char_blob(Char.objects.get(id=char.id).stats_weight, {},
                               'stats_weight')
        self.assertEqual(77, after['vit'])
        self.assertEqual(22080, after['ap'])
        self.assertEqual(1200, after['ch'])
        self.assertEqual(2400, after['ap_before_floor'])
        self.assertEqual(240, after['ch_before_floor'])
        for key in NON_STAT_WEIGHT_KEYS:
            with self.subTest(key=key):
                self.assertEqual(w[key], after[key])

    def _post(self, url, owner, char, **changes):
        from chardata.stats_weights import get_stats_weights
        from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS
        posted = {'weight_%s' % key: str(int(value)) for key, value in get_stats_weights(char).items()
                  if key not in NON_STAT_WEIGHT_KEYS}
        posted.update({'weight_%s' % key: str(value) for key, value in changes.items()})
        self.client.force_login(owner)
        self.assertEqual(200, self.client.post(url % char.id, posted).status_code)
        from chardata.models import Char
        return Char.objects.get(id=char.id)

    def _stored_after_posting_the_crit(self, url):
        from chardata.char_blobs import read_char_blob
        owner, char = self._char(self._stored_with_the_old_crit_floor())
        return read_char_blob(self._post(url, owner, char, ch=500).stats_weight, {}, 'stats_weight')

    def test_a_crit_weight_posted_on_the_weights_page_drops_the_key_before_the_floor(self):
        after = self._stored_after_posting_the_crit('/statspost/%d/')
        self.assertEqual(500, after['ch'])
        self.assertNotIn('ch_before_floor', after)
        self.assertEqual(2400, after['ap_before_floor'])

    def test_a_crit_weight_posted_with_the_minimums_drops_the_key_before_the_floor(self):
        after = self._stored_after_posting_the_crit('/weightsminspost/%d/')
        self.assertEqual(500, after['ch'])
        self.assertNotIn('ch_before_floor', after)
        self.assertEqual(2400, after['ap_before_floor'])

    def test_the_crit_weight_a_floor_raised_is_the_engines_until_it_is_posted(self):
        from chardata.crit_curve import _engine_weighs
        from chardata.models import Char
        owner, char = self._char(self._stored_with_the_old_crit_floor())
        self.assertEqual((True, True), _engine_weighs(char, {'int'}))
        kept = self._post('/statspost/%d/', owner, char, vit=77)
        self.assertEqual((True, True), _engine_weighs(kept, {'int'}))
        posted = self._post('/statspost/%d/', owner, Char.objects.get(id=char.id), ch=500)
        self.assertEqual((False, False), _engine_weighs(posted, {'int'}))

    def test_saving_the_weights_page_of_a_new_build_stores_no_crit_key(self):
        from chardata.char_blobs import read_char_blob
        from chardata.models import Char
        from chardata.stats_weights import get_stats_weights
        from fashionistapulp.dofus_constants import NON_STAT_WEIGHT_KEYS
        owner, char = self._char(weights('dofus3', {'int'}, race='Iop'))
        shown = get_stats_weights(char)
        posted = {'weight_%s' % key: str(int(value)) for key, value in shown.items()
                  if key not in NON_STAT_WEIGHT_KEYS}
        self.client.force_login(owner)
        self.assertEqual(200, self.client.post('/statspost/%d/' % char.id, posted).status_code)
        after = read_char_blob(Char.objects.get(id=char.id).stats_weight, {}, 'stats_weight')
        self.assertEqual(240, after['ch'])
        self.assertEqual(2400, after['ap_before_floor'])
        self.assertNotIn('ch_before_floor', after)
