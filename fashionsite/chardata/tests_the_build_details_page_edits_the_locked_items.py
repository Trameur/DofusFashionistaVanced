# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Lock items section of the build details page locks, unlocks and customizes as /inclusions/ does, only the slots the player changed, and the Character card saves the sex."""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

from django.utils import translation

from chardata.exclusions_view import _forbiddable_id_for, _page_state
from chardata.inclusions_view import _lifted_text
from chardata.lock_forbid import (get_all_exclusions_ids, get_inclusions_dict, get_stat_overrides,
                                  the_build_can_wear)
from chardata.models import Char
from chardata.options import DOFUS_OPTIONS
from chardata.tests_every_preset_keeps_its_weights_and_minimums import _version_path
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from chardata.wear_conditions import not_locked_text, reasons_the_build_cannot_wear
from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, slots_for
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
GELANO_ROW = 990000001
FEMALE_ONLY = {'dofus3': ('amulet', 12238), 'beta': ('amulet', 12238), 'dofus2': ('amulet', 12238),
               'touch': ('amulet', 12238), 'retro': ('hat', 6662)}
MALE_ONLY = {'dofus3': 12237, 'beta': 12237, 'dofus2': 12237, 'touch': 12237, 'retro': 6660}
GENDER_ROW = re.compile(r'''<input[^>]*name=["']?char_gender["']?[^>]*>''')
POPUP = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'chardata', 'solution_popup.js')
SECTION_DATA = re.compile(r'<script[^>]*id=["\']?locks-data["\']?[^>]*>(.*?)</script>', re.S)


def slot_fields(changes):
    fields = [('setup_locks', 'slots')]
    for slot, value in changes.items():
        fields += [('setup_locks_slot', slot), ('lock_%s' % slot, str(value))]
    return fields


def override_fields(*lines):
    return [('setup_locks', 'overrides')] + [('setup_locks_override', line) for line in lines]


class _Locks(_EditPage):

    def wearable(self, char, slot, skip=()):
        char = self.reload(char)
        structure = get_structure(char.game_version)
        for item in structure.get_unique_items_by_type_and_level(SLOT_NAME_TO_TYPE[slot], char.level):
            if (item.id in skip or item.removed or item.name in structure.or_items
                    or getattr(item, 'sexes', ()) or getattr(item, 'not_worn_with', ())
                    or getattr(item, 'unusable', False)):
                continue
            if the_build_can_wear(char, item):
                return item
        self.fail('no piece to lock in %s on %s' % (slot, char.game_version))

    def locks(self, char):
        return get_inclusions_dict(self.reload(char))

    def blobs(self, char):
        char = self.reload(char)
        return (bytes(char.inclusions or b''), bytes(char.exclusions or b''),
                bytes(char.stat_overrides or b''), char.gender)

    def lock_page(self, char, fields):
        response = self.post(char.game_version, '/inclusionspost/%d/' % char.pk, fields)
        self.assertEqual(200, response.status_code)
        return response.json()

    def whole_set(self, char, changes):
        """What the /inclusions/ page posts for the same locks: every slot, the stored ones kept."""
        stored = self.locks(char)
        return [(slot, str(changes.get(slot, stored.get(slot, ''))))
                for slot in slots_for(char.game_version)]

    def section_data(self, char):
        return json.loads(SECTION_DATA.search(self.edit_page(char)).group(1))

    def forbids(self, char):
        set_current_game_version(char.game_version)
        return _page_state(char, get_structure(char.game_version), 'en',
                           _forbiddable_id_for(get_structure(char.game_version)))['items']

    def twins(self, version):
        return self.create(version), self.create(version)


class TheSectionShowsTheBuildsOwnPiecesTests(_Locks):

    def test_the_section_draws_every_slot_of_the_version_and_the_locked_piece_without_a_catalogue(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hat = self.wearable(char, 'hat')
                self.lock_page(char, self.whole_set(char, {'hat': hat.id}))
                html = self.edit_page(char)
                data = json.loads(SECTION_DATA.search(html).group(1))
                self.assertEqual(slots_for(version), data['slots'])
                self.assertEqual(hat.id, data['state']['pieces']['hat']['id'])
                self.assertEqual(hat.level, data['state']['pieces']['hat']['level'])
                self.assertEqual([None] * (len(slots_for(version)) - 1),
                                 [piece for slot, piece in data['state']['pieces'].items() if slot != 'hat'])
                self.assertIn('id="button-add-emblem1"' if version == 'touch' else 'id="button-add-pet"', html)
                self.assertEqual(version == 'touch', 'id="button-add-emblem1"' in html)
                self.assertNotIn('allItemsPerType', html)
                self.assertNotIn('name="hat"', html)
                others = [item.name for item in get_structure(version)
                          .get_unique_items_by_type_and_level('Weapon', 200)[:60] if len(item.name) > 10]
                forbidden = {entry['name'] for entry in self.forbids(char)}
                self.assertEqual([], [name for name in others if name in html and name not in forbidden])

    def test_the_folded_section_names_the_locked_pieces(self):
        char = self.create('dofus3')
        self.assertEqual('None', self.section_data(char)['state']['summary'])
        hat = self.wearable(char, 'hat')
        self.lock_page(char, self.whole_set(char, {'hat': hat.id, 'ring1': GELANO_ROW}))
        gelano = get_structure('dofus3').get_item_by_id(GELANO_ROW)
        data = self.section_data(char)
        self.assertEqual('2 locked: %s, %s' % (hat.localized_names['en'], gelano.localized_names['en']),
                         data['state']['summary'])
        self.assertIn('2 locked: ', self.edit_page(char))

    def test_the_page_state_carries_the_section_the_discard_restores_and_the_save_answers_it(self):
        char = self.create('beta')
        hat = self.wearable(char, 'hat')
        answer = self.save(char, slot_fields({'hat': hat.id})).json()
        self.assertEqual(hat.id, answer['locks']['pieces']['hat']['id'])
        self.assertEqual(answer['locks']['pieces'], self.section_data(char)['state']['pieces'])
        html = self.edit_page(char).replace('\r\n', '\n')
        state = json.loads(re.search(r'var initialState = (\{.*?\});\n', html).group(1))
        self.assertEqual(answer['locks']['pieces'], state['locks']['pieces'])
        self.assertEqual(0, state['gender'])


class TheSectionStoresWhatTheLockPageStoresTests(_Locks):

    def test_lock_and_unlock_store_what_inclusions_post_stores_for_the_same_input(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                section, page = self.twins(version)
                hat = self.wearable(section, 'hat')
                amulet = self.wearable(section, 'amulet')
                changes = {'hat': hat.id, 'amulet': amulet.id}
                self.lock_page(page, self.whole_set(page, changes))
                self.save(section, slot_fields(changes))
                self.assertEqual(self.blobs(page), self.blobs(section))
                self.assertEqual(hat.id, self.locks(section)['hat'])
                self.lock_page(page, self.whole_set(page, {'hat': ''}))
                self.save(section, slot_fields({'hat': ''}))
                self.assertEqual(self.blobs(page), self.blobs(section))
                self.assertEqual({'amulet': amulet.id}, self.locks(section))

    def test_a_gelano_row_and_a_touch_seal_store_what_inclusions_post_stores(self):
        section, page = self.twins('dofus3')
        self.lock_page(page, self.whole_set(page, {'ring1': GELANO_ROW}))
        self.save(section, slot_fields({'ring1': GELANO_ROW}))
        self.assertEqual(self.blobs(page), self.blobs(section))
        self.assertEqual(GELANO_ROW, self.locks(section)['ring1'])
        name = get_structure('dofus3').get_item_by_id(GELANO_ROW).localized_names['en']
        self.assertEqual(name, self.section_data(section)['state']['pieces']['ring1']['name'])

        section, page = self.twins('touch')
        seal = self.wearable(section, 'emblem1')
        self.lock_page(page, self.whole_set(page, {'emblem1': seal.id}))
        self.save(section, slot_fields({'emblem1': seal.id}))
        self.assertEqual(self.blobs(page), self.blobs(section))
        self.assertEqual(seal.id, self.locks(section)['emblem1'])
        self.assertEqual(seal.localized_names['en'],
                         self.section_data(section)['state']['pieces']['emblem1']['name'])

    def test_a_piece_the_build_cannot_wear_is_refused_with_its_note(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                section, page = self.twins(version)
                slot, female = FEMALE_ONLY[version]
                page_answer = self.lock_page(page, self.whole_set(page, {slot: female}))
                answer = self.save(section, slot_fields({slot: female})).json()
                char = self.reload(section)
                item = get_structure(version).get_item_by_id(female)
                text = not_locked_text(reasons_the_build_cannot_wear(char, item))
                self.assertEqual({'text': text, 'locked': False}, answer['locks']['notes'][slot])
                self.assertEqual(page_answer['_notes'][slot], answer['locks']['notes'][slot])
                self.assertEqual({}, self.locks(section))
                self.assertEqual(self.blobs(page), self.blobs(section))
                self.assertIsNone(answer['locks']['pieces'][slot])

    def test_an_id_of_no_piece_or_of_another_version_is_refused_with_a_note_and_the_slot_kept(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hat = self.wearable(char, 'hat')
                self.lock_page(char, self.whole_set(char, {'hat': hat.id}))
                before = self.blobs(char)
                elsewhere = self.id_of_another_version(version)
                answer = self.save(char, slot_fields({'hat': 999999999, 'amulet': elsewhere,
                                                      'ring1': 'abc'})).json()
                self.assertEqual(before, self.blobs(char))
                refused = {'text': 'Item not found', 'locked': False}
                self.assertEqual({'hat': refused, 'amulet': refused, 'ring1': refused},
                                 answer['locks']['notes'])
                self.assertEqual(hat.id, answer['locks']['pieces']['hat']['id'])
                self.assertIsNone(answer['locks']['pieces']['amulet'])

    def id_of_another_version(self, version):
        own = get_structure(version)
        other = get_structure('retro' if version != 'retro' else 'dofus3')
        for item in other.get_unique_items_by_type_and_level('Amulet', 200):
            if own.get_item_by_id(item.id) is None:
                return item.id
        self.fail('every amulet id of the other version is also on %s' % version)

    def test_a_slot_outside_the_version_or_without_a_marker_writes_nothing(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hat = self.wearable(char, 'hat')
                self.lock_page(char, self.whole_set(char, {'hat': hat.id}))
                before = self.blobs(char)
                outside = 'emblem1' if version != 'touch' else 'emblem3'
                self.save(char, [('setup_locks', 'slots'), ('setup_locks_slot', outside),
                                 ('lock_%s' % outside, str(hat.id))])
                self.save(char, [('setup_locks_slot', 'hat'), ('lock_hat', '')])
                self.save(char, [('setup_locks', 'unknown'), ('setup_locks_slot', 'hat'), ('lock_hat', '')])
                self.assertEqual(before, self.blobs(char))


class AnUntouchedSectionStoresNothingTests(_Locks):

    def test_a_save_without_the_group_leaves_the_inclusions_blob_byte_identical(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hat = self.wearable(char, 'hat')
                self.lock_page(char, self.whole_set(char, {'hat': hat.id, 'amulet': self.wearable(char, 'amulet').id}))
                self.post(version, '/setitemstatoverride/%d/' % char.pk,
                          [('item_id', str(hat.id)), ('stat_id', str(hat.stats[0][0])), ('value', '7')])
                before = self.blobs(char)
                self.save(char, [])
                self.save(char, [('lock_hat', ''), ('setup_locks_override', '%d:%d:' % (hat.id, hat.stats[0][0]))])
                self.assertEqual(before, self.blobs(char))

    def test_a_lock_made_in_another_tab_between_load_and_save_survives_a_save_of_another_slot(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.edit_page(char)
                amulet = self.wearable(char, 'amulet')
                built = self.post(version, '/setitemlocked/%d/' % char.pk,
                                  [('slot', 'amulet'), ('item_id', str(amulet.id)),
                                   ('equip', amulet.name), ('locked', 'true')])
                self.assertEqual(200, built.status_code)
                hat = self.wearable(char, 'hat')
                self.save(char, slot_fields({'hat': hat.id}))
                self.assertEqual({'hat': hat.id, 'amulet': amulet.id}, self.locks(char))


class ALockAndAForbidInOneSaveTests(_Locks):

    def dofus_of(self, char):
        set_current_game_version(char.game_version)
        structure = get_structure(char.game_version)
        for key, name in sorted(DOFUS_OPTIONS.items()):
            item = structure.get_item_by_name(name)
            if (item is not None and int(item.id) not in get_all_exclusions_ids(self.reload(char))
                    and the_build_can_wear(self.reload(char), item)):
                return key, item
        self.fail('no allowed Dofus on %s' % char.game_version)

    def test_a_lock_and_a_forbid_on_one_piece_in_one_save_ends_locked_and_says_so(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                key, dofus = self.dofus_of(char)
                answer = self.save(char, [('setup_options', 'dofus'), ('dofus_add', key)]
                                   + slot_fields({'dofus1': dofus.id})).json()
                self.assertEqual(dofus.id, self.locks(char)['dofus1'])
                self.assertNotIn(dofus.id, get_all_exclusions_ids(self.reload(char)))
                self.assertEqual('Locked, so no longer forbidden: %s' % dofus.localized_names['en'],
                                 answer['locks']['lifted'])
                self.assertEqual(dofus.id, answer['locks']['pieces']['dofus1']['id'])

    def test_the_lifted_line_agrees_with_the_number_of_pieces_in_french(self):
        set_current_game_version('dofus3')
        structure = get_structure('dofus3')
        ids = [item.id for item in structure.get_unique_items_by_type_and_level('Amulet', 200)[:2]]
        with translation.override('fr'):
            one = _lifted_text(set(ids[:1]))
            two = _lifted_text(set(ids))
        self.assertTrue(one.startswith('Verrouill\u00e9, donc plus interdit : '), one)
        self.assertTrue(two.startswith('Verrouill\u00e9s, donc plus interdits : '), two)

    def test_a_forbid_alone_in_the_save_still_forbids(self):
        char = self.create('dofus3')
        key, dofus = self.dofus_of(char)
        answer = self.save(char, [('setup_options', 'dofus'), ('dofus_add', key)]).json()
        self.assertIn(dofus.id, get_all_exclusions_ids(self.reload(char)))
        self.assertEqual('', answer['locks']['lifted'])


class StatOverridesTests(_Locks):

    def test_stat_overrides_round_trip_as_the_lock_page_stores_them(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                section, page = self.twins(version)
                hat = self.wearable(section, 'hat')
                first, second = hat.stats[0][0], hat.stats[-1][0]
                self.save(section, slot_fields({'hat': hat.id}) + override_fields(
                    '%d:%d:12' % (hat.id, first), '%d:%d:-3' % (hat.id, second), '%d:%d:100000' % (hat.id, first + 1000),
                    'x:1:2', '%d:%d' % (hat.id, first)))
                self.lock_page(page, self.whole_set(page, {'hat': hat.id}))
                for stat, value in ((first, '12'), (second, '-3'), (first + 1000, '100000')):
                    self.post(version, '/setitemstatoverride/%d/' % page.pk,
                              [('item_id', str(hat.id)), ('stat_id', str(stat)), ('value', value)])
                self.assertEqual(self.blobs(page), self.blobs(section))
                self.assertEqual({hat.id: {first: 12, second: -3}} if first != second else {hat.id: {first: -3}},
                                 get_stat_overrides(self.reload(section)))
                shown = self.section_data(section)['state']['overrides']
                self.assertEqual({str(stat): value for stat, value
                                  in get_stat_overrides(self.reload(section))[hat.id].items()},
                                 shown[str(hat.id)])
                lock_page = self.client.get(_version_path(version, '/inclusions/%d/' % section.pk))
                self.assertIn('"%d": {"%d": ' % (hat.id, first), lock_page.content.decode('utf-8'))
                self.save(section, override_fields('%d:%d:' % (hat.id, first), '%d:%d:' % (hat.id, second)))
                self.assertEqual({}, get_stat_overrides(self.reload(section)))

    def test_an_override_of_no_piece_or_no_stat_is_refused_on_both_paths(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hat = self.wearable(char, 'hat')
                stat = hat.stats[0][0]
                self.save(char, override_fields('999999999:%d:5' % stat, '%d:987654:5' % hat.id,
                                                '-4:-4:-4'))
                self.assertEqual({}, get_stat_overrides(self.reload(char)))
                for item_id, stat_id in ((999999999, stat), (hat.id, 987654)):
                    response = self.post(version, '/setitemstatoverride/%d/' % char.pk,
                                         [('item_id', str(item_id)), ('stat_id', str(stat_id)), ('value', '5')])
                    self.assertEqual('error', response.content.decode('utf-8'))
                self.assertEqual({}, get_stat_overrides(self.reload(char)))
                self.save(char, override_fields('%d:%d:5' % (hat.id, stat)))
                self.assertEqual({hat.id: {stat: 5}}, get_stat_overrides(self.reload(char)))


class TheCharacterCardSavesTheSexTests(_Locks):

    def test_the_sex_is_saved_with_the_build_page_rules_and_kept_when_absent(self):
        char = self.create('dofus3')
        self.assertEqual(2, len(GENDER_ROW.findall(self.edit_page(char))))
        self.save(char, [('gender', '1')])
        self.assertEqual(1, self.reload(char).gender)
        self.save(char, [])
        self.assertEqual(1, self.reload(char).gender)
        self.save(char, [('gender', 'x')])
        self.assertEqual(0, self.reload(char).gender)

    def test_a_sex_set_from_the_build_page_after_load_survives_an_unrelated_save(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.edit_page(char)
                self.post(version, '/setchargender/%d/' % char.pk, [('gender', '1')])
                answer = self.save(char, slot_fields({'hat': self.wearable(char, 'hat').id})).json()
                self.assertEqual(1, self.reload(char).gender)
                self.assertEqual(1, answer['gender'])

    def test_the_creation_page_has_no_sex_row(self):
        set_current_game_version('dofus3')
        html = self.client.get('/setup/').content.decode('utf-8')
        self.assertEqual([], GENDER_ROW.findall(html))
        self.assertNotIn('locks-data', html)

    def offered(self, char, slot, extra=()):
        structure = get_structure(char.game_version)
        found = set()
        for item_id in (MALE_ONLY[char.game_version], FEMALE_ONLY[char.game_version][1]):
            response = self.post(char.game_version, '/itemadd/%d/' % char.pk,
                                 [('slot', slot), ('page', '1'),
                                  ('search_term', structure.get_item_by_id(item_id).name)] + list(extra))
            self.assertEqual(200, response.status_code)
            found |= {item['id'] for item in response.json()['items']}
        return found

    def test_the_sex_the_page_shows_filters_the_picker_as_the_build_page_does(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                slot, female = FEMALE_ONLY[version]
                male = MALE_ONLY[version]
                stored = self.offered(char, slot)
                shown_female = self.offered(char, slot, [('gender', '1')])
                self.assertIn(male, stored)
                self.assertNotIn(female, stored)
                self.assertEqual(stored, self.offered(char, slot, [('gender', '0')]))
                self.assertEqual(stored, self.offered(char, slot, [('gender', 'x')]))
                self.post(version, '/setchargender/%d/' % char.pk, [('gender', '1')])
                self.assertEqual(shown_female, self.offered(char, slot))
                self.assertIn(female, shown_female)
                self.assertNotIn(male, shown_female)

    def test_a_piece_of_the_other_sex_locks_when_the_same_save_changes_the_sex(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                slot, female = FEMALE_ONLY[version]
                answer = self.save(char, [('gender', '1')] + slot_fields({slot: female})).json()
                self.assertEqual(female, self.locks(char)[slot])
                self.assertEqual({}, answer['locks']['notes'])
                self.assertEqual(1, answer['gender'])


CONTROLLER = """
var log = {cells: {}, markers: null, badge: null, pending: 0, notes: null, summary: null, lifted: null,
           refreshes: 0};
function fakeView() {
    return {
        cell: function(slot, piece) { log.cells[slot] = piece ? piece.id : null; },
        note: function(slot, note) {},
        notes: function(notes) { log.notes = notes; },
        summary: function(text) { log.summary = text; },
        lifted: function(text) { log.lifted = text; },
        markers: function(now) { log.markers = now; },
        badge: function(count) { log.badge = count; },
        overrides: function() { log.refreshes += 1; },
        pending: function() { log.pending += 1; }
    };
}
var stored = {pieces: {hat: {id: 11, name: 'Hat'}, amulet: null, ring1: {id: 990000001, name: 'Gelano'}},
              overrides: {'11': {'118': 40}}, notes: {}, summary: '2 locked', lifted: ''};
var data = {slots: ['hat', 'amulet', 'ring1'], state: JSON.parse(JSON.stringify(stored))};
var section = lockSection(data, fakeView());
"""


class TheSectionControllerTests(_Locks):

    def drive(self, body):
        return run_script(self, CONTROLLER + body)

    def test_the_baseline_is_taken_after_the_stored_pieces_are_written(self):
        result = self.drive("return [log.cells, log.markers, log.badge, log.pending];")
        self.assertEqual([{'hat': 11, 'amulet': None, 'ring1': 990000001}, {'slots': [], 'overrides': []}, 0, 0],
                         result)

    def test_only_the_changed_slots_are_marked_and_a_slot_put_back_is_not(self):
        result = self.drive("""
section.pick('amulet', {id: 22, name: 'Amulet'});
section.unlock('ring1');
var two = log.markers.slots;
section.pick('ring1', {id: 990000001, name: 'Gelano'});
return [two, log.markers.slots, log.badge, log.pending];
""")
        self.assertEqual([[['amulet', '22'], ['ring1', '']], [['amulet', '22']], 1, 3], result)

    def test_discard_restores_the_slots_and_drops_every_customized_stat_even_of_a_removed_piece(self):
        result = self.drive("""
section.pick('amulet', {id: 22, name: 'Amulet'});
section.override(22, 5, 9);
section.override(11, 118, 55);
var marked = log.markers;
var before = log.pending;
section.restore(JSON.parse(JSON.stringify(stored)), false);
return [marked, log.cells.amulet, log.markers, log.badge, log.pending === before,
        section.overrideOf(11, 118), section.overrideOf(22, 5) === undefined, log.refreshes];
""")
        self.assertEqual([{'slots': [['amulet', '22']], 'overrides': ['11:118:55', '22:5:9']},
                          None, {'slots': [], 'overrides': []}, 0, True, 40, True, 1], result)

    def test_an_override_stored_elsewhere_comes_back_with_a_save_unmarked_and_only_edits_made_during_it_stay(self):
        result = self.drive("""
section.override(11, 119, -2);
section.override(11, 120, 4);
section.sending();
section.override(11, 120, 6);
section.override(11, 118, 40);
var answer = JSON.parse(JSON.stringify(stored));
answer.overrides = {'11': {'118': 40, '119': -2, '120': 4}, '12': {'5': 7}};
var calls = log.pending;
section.restore(answer, true);
var afterSave = [log.markers.overrides, log.badge, log.pending > calls, section.overrideOf(12, 5)];
section.sending();
var second = JSON.parse(JSON.stringify(answer));
second.overrides = {'11': {'118': 40, '119': -2, '120': 6}, '12': {'5': 7}};
calls = log.pending;
section.restore(second, true);
return [afterSave, [log.markers.overrides, log.badge, log.pending === calls]];
""")
        self.assertEqual([[['11:120:6'], 1, True, 7], [[], 0, True]], result)

    def test_a_customized_stat_put_back_during_a_save_is_sent_again_as_it_was(self):
        result = self.drive("""
section.override(11, 118, 55);
section.sending();
section.override(11, 118, 40);
var answer = JSON.parse(JSON.stringify(stored));
answer.overrides = {'11': {'118': 55}};
section.restore(answer, true);
return [log.markers.overrides, section.overrideOf(11, 118)];
""")
        self.assertEqual([['11:118:40'], '40'], result)

    def test_a_customized_stat_put_back_to_its_stored_value_is_not_marked_and_a_cleared_one_is(self):
        result = self.drive("""
section.override(11, 118, 41);
section.override(11, 118, 40);
var same = log.markers.overrides;
section.override(11, 118, '');
return [same, log.markers.overrides, section.overrideOf(11, 118) === undefined];
""")
        self.assertEqual([[], ['11:118:'], True], result)

    def test_a_save_answer_rebaselines_and_an_edit_made_during_the_save_is_kept_and_marked_alone(self):
        result = self.drive("""
section.pick('amulet', {id: 22, name: 'Amulet'});
section.sending();
section.unlock('hat');
var answer = JSON.parse(JSON.stringify(stored));
answer.pieces.amulet = {id: 22, name: 'Amulet'};
answer.summary = '3 locked';
answer.lifted = 'Locked, so no longer forbidden: Amulet';
var calls = log.pending;
section.restore(answer, true);
return [log.cells, log.markers.slots, log.summary, log.lifted, log.pending > calls];
""")
        self.assertEqual([{'hat': None, 'amulet': 22, 'ring1': 990000001}, [['hat', '']], '3 locked',
                          'Locked, so no longer forbidden: Amulet', True], result)

    def test_a_refused_piece_comes_back_empty_with_its_note_and_no_marker(self):
        result = self.drive("""
section.pick('amulet', {id: 23, name: 'Female only'});
section.sending();
var answer = JSON.parse(JSON.stringify(stored));
answer.notes = {amulet: {text: 'Not locked', locked: false}};
section.restore(answer, true);
return [log.cells.amulet, log.notes, log.markers.slots, lockRefused(answer), lockRefused(stored)];
""")
        self.assertEqual([None, {'amulet': {'text': 'Not locked', 'locked': False}}, [], True, False], result)


SEX = """
var shown = '0';
var markers = [];
var sex = sexField(0, {
    shown: function() { return shown; },
    show: function(value) { shown = value; },
    marker: function(value) { markers.push(value); }
});
"""


class TheSexControllerTests(_Locks):

    def drive(self, body):
        return run_script(self, SEX + body)

    def test_an_untouched_sex_posts_no_marker_and_a_changed_one_does(self):
        result = self.drive("""
var loaded = markers.slice();
shown = '1';
var changed = sex.changed();
shown = '0';
return [loaded, changed, sex.changed()];
""")
        self.assertEqual([[None], '1', None], result)

    def test_a_save_answer_rebaselines_and_shows_a_sex_set_elsewhere(self):
        result = self.drive("""
sex.sending();
var marker = sex.restore(1, true);
return [shown, marker];
""")
        self.assertEqual(['1', None], result)

    def test_a_sex_changed_during_the_save_is_kept_and_marked(self):
        result = self.drive("""
shown = '1';
sex.sending();
shown = '0';
var marker = sex.restore(1, true);
return [shown, marker];
""")
        self.assertEqual(['0', '0'], result)

    def test_discard_shows_the_stored_sex_and_drops_the_marker(self):
        result = self.drive("""
shown = '1';
sex.changed();
var marker = sex.restore(0, false);
return [shown, marker];
""")
        self.assertEqual(['0', None], result)


class SaveAndTailorTests(_Locks):

    def test_save_and_tailor_stops_when_a_piece_is_refused(self):
        result = run_script(self, """
var calls = [];
function showSaved(answer) { calls.push('shown'); }
function tailor() { calls.push('tailored'); }
var refused = setupSaveThenTailor({locks: {notes: {amulet: {text: 'Not locked', locked: false}}}}, showSaved, tailor);
var kept = setupSaveThenTailor({locks: {notes: {amulet: {text: 'Still locked', locked: true}}}}, showSaved, tailor);
var none = setupSaveThenTailor({}, showSaved, tailor);
return [refused, kept, none, calls];
""")
        self.assertEqual([False, True, True, ['shown', 'shown', 'tailored', 'shown', 'tailored']], result)


POPUP_PRELUDE = r"""
var window = {};
var document = {};
var posts = [];
var $ = function() { return {ready: function() {}, click: function() {}, on: function() {}}; };
$.ajaxSetup = function() {};
$.each = function(list, each) { (list || []).forEach(function(value, i) { each(i, value); }); };
$.post = function(url, data) { posts.push([url, data]); return {fail: function() {}}; };
var apiBase = '';
function gettext(text) { return text; }
"""


class ThePickerAsksForTheShownSexTests(_Locks):

    def run_popup(self, body):
        node = shutil.which('node')
        if node is None:
            self.skipTest('node is not installed')
        source = io.open(POPUP, encoding='utf-8').read()
        program = '\n'.join([POPUP_PRELUDE, source, '(function() {%s})();' % body])
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf-8', delete=False) as handle:
            handle.write(program)
            name = handle.name
        try:
            done = subprocess.run([node, name], capture_output=True, text=True, encoding='utf-8')
        finally:
            os.unlink(name)
        self.assertEqual(0, done.returncode, done.stderr[-800:])
        return json.loads(done.stdout)

    def test_the_item_add_query_carries_the_sex_the_page_shows(self):
        result = self.run_popup("""
populateSwitchDiv('amulet', 1, null, 5, '', null, false);
var shown = '1';
popupGender = function() { return shown; };
populateSwitchDiv('amulet', 1, null, 5, '', null, false);
shown = null;
populateSwitchDiv('amulet', 1, null, 5, '', null, false);
console.log(JSON.stringify(posts.map(function(post) { return [post[0], post[1].gender]; })));
""")
        self.assertEqual([['/itemadd/5/', None], ['/itemadd/5/', '1'], ['/itemadd/5/', None]], result)
