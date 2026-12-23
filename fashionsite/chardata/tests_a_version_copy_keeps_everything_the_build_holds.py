# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""A build copied between a live version and its beta, both ways, keeps its pieces, locks, forbids, forged lines, runes, exos and base stats."""
import pickle
from unittest import mock

from django.contrib.auth.models import User
from django.test import RequestFactory, TestCase

from chardata import dracorune_locks, piece_additions, version_copy
from chardata.char_blobs import read_char_blob
from chardata.dracorune_fixtures import OPTIONS
from chardata.models import Char, CharBaseStats
from chardata.solution import get_solution, set_minimal_solution
from chardata.transcendence_card_fixtures import draconizable_hat
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, STATS_NAMES, slots_for
from fashionistapulp.exo_options import EXO_GLOBAL, EXO_PLACEMENT_OPTION
from fashionistapulp.game_versions import get_game_version
from fashionistapulp.model import (ADDITION_BANS, BANNED_TRANSCENDENCE, EXO_LOCKS, TRANSCENDENCE_LOCKS,
                                   readable_transcendence_runes)
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version

PAIRS = (('dofus3', 'beta'), ('touch', 'touchbeta'), ('retro', 'retrobeta'))
BOTH_WAYS = PAIRS + tuple((beta, live) for live, beta in PAIRS)
SPENT, SCROLLED = 120, 101


def _wearable(structure, item):
    return (item.ankama_id and not item.removed and not getattr(item, 'classes', ()) and not getattr(item, 'unusable', False)
            and not item.min_stats_to_equip and not item.max_stats_to_equip and not item.or_conditions
            and not any(item.weird_conditions.values()) and item.stats)


def _one_piece_per_slot(source, target):
    """{slot: source item} over every slot of the version, pieces both catalogues have."""
    here, there = get_structure(source), get_structure(target)
    pieces = version_copy.pieces_between(source, target)
    pool = {}
    for item in sorted(here.get_available_items_list(), key=lambda one: one.id):
        if _wearable(here, item) and pieces.counterpart(item) is not None and item.set is None:
            pool.setdefault(here.get_type_name_by_id(item.type), []).append(item)
    worn = {}
    for slot in slots_for(source):
        choices = pool.get(SLOT_NAME_TO_TYPE[slot])
        if choices:
            worn[slot] = choices.pop()
    assert there is not here
    return worn, pool


class _Copies(TestCase):

    def setUp(self):
        self.addCleanup(set_current_game_version, 'dofus3')
        self.owner = User.objects.create_user('copier', 'c@x.test', 'pw-42-solid')

    def build(self, version, worn, **columns):
        set_current_game_version(version)
        options = columns.pop('options', {})
        fields = {name: pickle.dumps(value) for name, value in columns.items()}
        char = Char.objects.create(
            owner=self.owner, name='Copy me', char_name='copy me', char_class='Cra', char_build='build',
            level=200, game_version=version, link_shared=False, minimum_crits=b'',
            minimum_stats=fields.pop('minimum_stats', pickle.dumps({'ap': 8})),
            stats_weight=fields.pop('stats_weight', pickle.dumps({'vit': 1.0, 'int': 4.0})),
            options=pickle.dumps(dict(OPTIONS, **options)), **fields)
        for stat, _key in STATS_NAMES:
            CharBaseStats.objects.create(char=char, stat=stat, total_value=SPENT, scrolled_value=SCROLLED)
        base = dict({name: SCROLLED for name, _key in STATS_NAMES}, AP=7, MP=3)
        minimal = ModelResultMinimal(
            {slot: worn[slot].id if slot in worn else None for slot in slots_for(version)},
            {'options': dict(OPTIONS, **options), 'char_level': 200, 'origin': 'generated',
             'base_stats_by_attr': base}, None)
        return char, minimal

    def copy(self, char, minimal, target):
        set_minimal_solution(char, minimal)
        request = RequestFactory().post('/')
        request.user = self.owner
        request.session = self.client.session
        made, missing = version_copy.copy_build(request, char, target)
        self.assertIsNotNone(made)
        self.request = request
        return Char.objects.get(pk=made.pk), missing

    def solution(self, char):
        set_current_game_version(char.game_version)
        return get_solution(char)


class ACopyBetweenALiveVersionAndItsBetaTests(_Copies):

    def test_each_pair_has_a_piece_for_every_slot_the_test_wears(self):
        for source, target in BOTH_WAYS:
            worn, _pool = _one_piece_per_slot(source, target)
            self.assertGreaterEqual(len(worn), 14, (source, sorted(worn)))

    def test_every_slot_lock_forbid_forged_line_and_empty_slot_is_kept(self):
        for source, target in BOTH_WAYS:
            with self.subTest(source=source, target=target):
                worn, pool = _one_piece_per_slot(source, target)
                pieces = version_copy.pieces_between(source, target)
                empty = 'dofus6'
                worn.pop(empty)
                forbidden = [item.id for items in pool.values() for item in items[:3]]
                vit = get_structure(source).get_stat_by_key('vit').id
                char, minimal = self.build(
                    source, worn, inclusions={slot: item.id for slot, item in worn.items()},
                    exclusions=forbidden, empty_slots=[empty],
                    stat_overrides={worn['hat'].id: {vit: 77}}, aspects={'int'},
                    minimum_stats={'ap': 11, 'vit': 2000})
                made, missing = self.copy(char, minimal, target)
                self.assertEqual([], missing)
                stored = read_char_blob(made.minimal_solution, None, 'minimal_solution')
                expected = {slot: pieces.counterpart(item).id for slot, item in worn.items()}
                self.assertEqual(expected, {slot: item_id for slot, item_id
                                            in stored.item_per_slot.items() if item_id})
                self.assertEqual(expected, read_char_blob(made.inclusions, None, 'inclusions'))
                kept = read_char_blob(made.exclusions, None, 'exclusions')
                self.assertLessEqual({pieces.item_id(item_id) for item_id in forbidden}, set(kept))
                self.assertEqual([empty], read_char_blob(made.empty_slots, None, 'empty_slots'))
                self.assertEqual(
                    {expected['hat']: {get_structure(target).get_stat_by_key('vit').id: 77}},
                    read_char_blob(made.stat_overrides, None, 'stat_overrides'))
                for column in ('stats_weight', 'minimum_stats', 'aspects', 'level', 'char_class', 'name'):
                    self.assertEqual(getattr(Char.objects.get(pk=char.pk), column),
                                     getattr(made, column), column)
                self.assertEqual(
                    {(SPENT, SCROLLED)}, set(CharBaseStats.objects.filter(char=made).values_list(
                        'total_value', 'scrolled_value')))
                self.assertEqual(len(STATS_NAMES), CharBaseStats.objects.filter(char=made).count())

    def test_a_build_copied_there_and_back_reads_the_same_numbers(self):
        for live, beta in PAIRS:
            with self.subTest(live=live):
                worn, _pool = _one_piece_per_slot(live, beta)
                char, minimal = self.build(live, worn, inclusions={}, exclusions=[])
                there, _missing = self.copy(char, minimal, beta)
                back, missing = self.copy(there, read_char_blob(there.minimal_solution, None, 'minimal_solution'), live)
                self.assertEqual([], missing)
                self.assertEqual(dict(self.solution(Char.objects.get(pk=char.pk)).get_stats_total()),
                                 dict(self.solution(back).get_stats_total()))

    def test_the_exos_of_a_retro_set_are_still_counted(self):
        for source, target in (('retro', 'retrobeta'), ('retrobeta', 'retro')):
            with self.subTest(source=source):
                self.assertTrue(get_game_version(source).exo_per_item)
                worn, _pool = _one_piece_per_slot(source, target)
                char, minimal = self.build(source, worn, options={'ap_exo': 1}, inclusions={}, exclusions=[])
                minimal.exo_assumed = {'ap': 1}
                made, _missing = self.copy(char, minimal, target)
                self.assertEqual({'ap': 1}, read_char_blob(made.minimal_solution, None, 'minimal_solution').exo_assumed)
                self.assertEqual(self.solution(Char.objects.get(pk=char.pk)).get_stats_total()['ap'],
                                 self.solution(made).get_stats_total()['ap'])


class ACopyKeepsTheRunesAndExosOfEachPieceTests(_Copies):

    def worn_with_additions(self, source, target):
        """(worn, {slot: rune id}, {slot: exo key}, {slot: variant key}) of a set both versions can wear."""
        worn, pool = _one_piece_per_slot(source, target)
        set_current_game_version('beta')
        beta_hat, key = draconizable_hat()
        set_current_game_version(source)
        worn['hat'] = get_structure(source).get_item_by_ankama_id(beta_hat.ankama_id)
        exo_slot = next(slot for slot in ('belt', 'boots', 'cloak')
                        if 'mp' in piece_additions.fitting_exos(source, worn[slot]))
        there = {rune['id'] for rune in readable_transcendence_runes(target)}
        rune_slot, rune_id = next(
            (slot, rune['id']) for slot in ('amulet', 'ring1', 'ring2', 'cloak', 'boots')
            if slot != exo_slot for rune in piece_additions.fitting_runes(source, worn[slot])
            if rune['id'] in there and rune['stat_key'] != 'mp')
        return worn, {rune_slot: rune_id}, {exo_slot: 'mp'}, {'hat': key}

    def test_the_worn_ones_and_the_locked_ones_are_kept_both_ways(self):
        for source, target in (('dofus3', 'beta'), ('beta', 'dofus3')):
            with self.subTest(source=source):
                worn, runes, exos, dracorunes = self.worn_with_additions(source, target)
                pieces = version_copy.pieces_between(source, target)
                banned = worn['belt'].id
                char, minimal = self.build(
                    source, worn, inclusions={slot: item.id for slot, item in worn.items()}, exclusions=[],
                    options={'mp_exo': True, TRANSCENDENCE_LOCKS: runes, EXO_LOCKS: exos,
                             dracorune_locks.KEY: dracorunes,
                             ADDITION_BANS: {banned: [BANNED_TRANSCENDENCE]}})
                minimal.transcendences = {slot: (worn[slot].id, rune) for slot, rune in runes.items()}
                minimal.placed_exos = {slot: (worn[slot].id, key) for slot, key in exos.items()}
                minimal.dracorunes = {slot: (worn[slot].id, key) for slot, key in dracorunes.items()}
                made, missing = self.copy(char, minimal, target)
                self.assertEqual([], missing)
                stored = read_char_blob(made.minimal_solution, None, 'minimal_solution')

                def there(placed):
                    return {slot: (pieces.item_id(worn[slot].id), value) for slot, value in placed.items()}
                self.assertEqual(there(runes), stored.transcendences)
                self.assertEqual(there(exos), stored.placed_exos)
                self.assertEqual(there(dracorunes), stored.dracorunes)
                options = read_char_blob(made.options, None, 'options')
                self.assertEqual(runes, options[TRANSCENDENCE_LOCKS])
                self.assertEqual(exos, options[EXO_LOCKS])
                self.assertEqual(dracorunes, options[dracorune_locks.KEY])
                self.assertEqual({pieces.item_id(banned): [BANNED_TRANSCENDENCE]}, options[ADDITION_BANS])
                self.assertEqual(self.solution(Char.objects.get(pk=char.pk)).get_stats_total()['mp'],
                                 self.solution(made).get_stats_total()['mp'])

    def test_exos_kept_for_the_whole_build_stay_on_no_piece(self):
        worn, _pool = _one_piece_per_slot('dofus3', 'beta')
        char, minimal = self.build('dofus3', worn, inclusions={}, exclusions=[],
                                   options={'mp_exo': True, EXO_PLACEMENT_OPTION: EXO_GLOBAL})
        made, _missing = self.copy(char, minimal, 'beta')
        self.assertIsNone(read_char_blob(made.minimal_solution, None, 'minimal_solution').placed_exos)
        self.assertEqual(EXO_GLOBAL, read_char_blob(made.options, None, 'options')[EXO_PLACEMENT_OPTION])

    def test_a_rune_the_live_game_does_not_have_is_left_out_and_named(self):
        live = {rune['id'] for rune in readable_transcendence_runes('dofus3')}
        only_beta = [rune for rune in readable_transcendence_runes('beta') if rune['id'] not in live]
        if not only_beta:
            self.skipTest('the live game has every rune of the beta')
        worn, _pool = _one_piece_per_slot('beta', 'dofus3')
        slot, rune = next((slot, rune) for rune in only_beta for slot in ('amulet', 'hat', 'ring1')
                          if rune in piece_additions.fitting_runes('beta', worn[slot]))
        char, minimal = self.build('beta', worn, inclusions={slot: worn[slot].id}, exclusions=[],
                                   options={TRANSCENDENCE_LOCKS: {slot: rune['id']}})
        minimal.transcendences = {slot: (worn[slot].id, rune['id'])}
        made, _missing = self.copy(char, minimal, 'dofus3')
        self.assertIsNone(read_char_blob(made.minimal_solution, None, 'minimal_solution').transcendences)
        with mock.patch('fashionistapulp.translation.get_supported_language', return_value='fr'):
            report = version_copy.take_report(self.request, made)
        self.assertEqual([rune['names']['fr']], [name for _kind, name in report['missing']])
