# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The Forbid items section of the build details page forbids and allows as /exclusions/ does, posting only what the player changed."""
import json
import re

from chardata import resource_ban
from chardata.char_blobs import read_char_blob
from chardata.lock_forbid import get_all_exclusions_ids, get_inclusions_dict, the_build_can_wear
from chardata.options import DOFUS_OPTIONS
from chardata.tests_the_build_details_page_edits_the_locked_items import slot_fields
from chardata.tests_every_preset_keeps_its_weights_and_minimums import _version_path
from chardata.tests_the_build_details_page_edits_the_stored_options import _EditPage
from chardata.tests_the_setup_script_sends_the_form_and_shows_only_the_last_change import run_script
from fashionistapulp.structure import get_structure, set_current_game_version

VERSIONS = ('dofus3', 'beta', 'dofus2', 'touch', 'retro')
GELANO = 2469
GELANO_ROW = 990000001
INITIAL_STATE = re.compile(r'var initialState = (\{.*?\});\r?\n')
SECTION_DATA = re.compile(r'<script[^>]*id=["\']?forbids-data["\']?[^>]*>(.*?)</script>', re.S)


def item_fields(add=(), remove=()):
    return ([('setup_forbids', 'items')] + [('forbid_add', str(item_id)) for item_id in add]
            + [('forbid_remove', str(item_id)) for item_id in remove])


def resource_fields(add=(), remove=()):
    return ([('setup_forbids', 'resources')] + [('resource_add', key) for key in add]
            + [('resource_remove', key) for key in remove])


class _Forbids(_EditPage):

    def pieces(self, char, count, item_type='Hat'):
        """Pieces of the type the /exclusions/ page draws, not forbidden yet."""
        char = self.reload(char)
        structure = get_structure(char.game_version)
        stored = set(get_all_exclusions_ids(char))
        found = [item_id for item_id, kind in sorted(structure.get_all_unique_items_ids_with_type().items())
                 if kind == item_type and item_id not in stored
                 and structure.get_item_by_id(item_id).or_name not in structure.get_available_or_items()]
        self.assertGreaterEqual(len(found), count)
        return found[-count:]

    def resources(self, version, count):
        keys = sorted(entry[0] for entry in resource_ban.picker_index(version, 'en').values())
        if len(keys) < count:
            self.skipTest('%s has %d resources' % (version, len(keys)))
        return keys[:count]

    def banned(self, char):
        options = read_char_blob(self.reload(char).options, {}, 'options', char)
        return options.get(resource_ban.OPTION_KEY)

    def blobs(self, char):
        char = self.reload(char)
        return bytes(char.exclusions or b''), bytes(char.options or b'')

    def page_post(self, char, items, resources=None):
        fields = [('exclusions', json.dumps([str(item_id) for item_id in items]))]
        if resources is not None:
            fields.append(('resources', json.dumps(resources)))
        response = self.post(char.game_version, '/exclusionspost/%d/' % char.pk, fields)
        self.assertEqual(200, response.status_code)
        return response

    def stored_ids(self, char):
        """The stored forbids in their order, the hidden pieces no page draws last."""
        structure = get_structure(char.game_version)
        return sorted(get_all_exclusions_ids(self.reload(char)),
                      key=lambda item_id: bool(structure.get_item_by_id(item_id).removed))

    def drawn_ids(self, char):
        """The ids the build details page draws in its Forbid items section, in its order."""
        set_current_game_version(char.game_version)
        response = self.client.get(_version_path(char.game_version, '/project/%d/' % char.pk))
        self.assertEqual(200, response.status_code)
        return [entry['id'] for entry in json.loads(response.context['state'])['forbids']['items']]

    def section_data(self, char):
        """The section's data with the forbids it starts from, which the page state carries."""
        html = self.edit_page(char)
        data = json.loads(SECTION_DATA.search(html).group(1))
        self.assertNotIn('state', data)
        data['state'] = json.loads(INITIAL_STATE.search(html).group(1))['forbids']
        return data


class TheSectionShowsTheBuildsOwnForbidsTests(_Forbids):

    def test_the_section_draws_the_builds_forbids_and_resources_without_a_catalogue(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                hats = self.pieces(char, 2)
                keys = self.resources(version, 1) if resource_ban.picker_index(version, 'en') else []
                self.page_post(char, self.drawn_ids(char) + hats, keys)
                html = self.edit_page(char)
                data = self.section_data(char)
                self.assertEqual(self.drawn_ids(char), [entry['id'] for entry in data['state']['items']])
                self.assertEqual(keys, [row['key'] for row in data['state']['resources']])
                self.assertIn('id="input-item-to-forbid"', html)
                self.assertIn('id="table-forbidden-gear-Dofus"', html)
                self.assertEqual(version == 'touch', 'id="table-forbidden-gear-Emblem"' in html)
                self.assertNotIn('allItemsNames', html)
                self.assertNotIn('"plain_names"', html)
                names = [name for name in get_structure(version).get_all_unique_items_ids_by_name('en')
                         if len(name) > 12][:80]
                self.assertEqual([], [name for name in names if name in html
                                      and name not in data['state']['items'].__repr__()])

    def test_jquery_ui_waits_in_a_template_for_the_first_search(self):
        html = self.edit_page(self.create('dofus3'))
        outside = re.sub(r'<template id="forbids-jqueryui">.*?</template>', '', html, flags=re.S)
        self.assertIn('jquery-ui.min.js', html)
        self.assertNotIn('jquery-ui.min.js', outside)
        self.assertNotIn('jquery-ui.css', outside)

    def test_the_folded_section_counts_the_forbidden_pieces_and_resources(self):
        char = self.create('dofus3')
        self.page_post(char, [], [])
        self.assertEqual('None', self.section_data(char)['state']['summary'])
        self.page_post(char, self.pieces(char, 3), self.resources('dofus3', 2))
        summary = self.section_data(char)['state']['summary']
        self.assertEqual('3 items forbidden, 2 forbidden resources', summary)
        self.assertIn(summary, self.edit_page(char))

    def test_the_page_state_carries_the_section_the_discard_restores_and_the_save_answers_it(self):
        char = self.create('beta')
        hat = self.pieces(char, 1)[0]
        answer = self.save(char, item_fields(add=[hat])).json()
        self.assertIn(hat, [entry['id'] for entry in answer['forbids']['items']])
        self.assertEqual([], answer['forbids']['notes'])
        html = self.edit_page(char).replace('\r\n', '\n')
        state = json.loads(re.search(r'var initialState = (\{.*?\});\n', html).group(1))
        self.assertEqual(answer['forbids']['items'], state['forbids']['items'])

    def test_the_creation_page_has_no_forbid_section(self):
        set_current_game_version('dofus3')
        html = self.client.get('/setup/').content.decode('utf-8')
        self.assertNotIn('id="forbids"', html)
        self.assertNotIn('forbids-data', html)


class TheSectionStoresWhatTheForbidPageStoresTests(_Forbids):

    def test_add_and_remove_store_what_exclusions_post_stores_for_the_same_final_list(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                section, page = self.create(version), self.create(version)
                self.assertEqual(self.excluded(section), self.excluded(page))
                hats = self.pieces(section, 2)
                amulet = self.pieces(section, 1, 'Amulet')[0]
                default = self.drawn_ids(section)[0]
                keys = self.resources(version, 2) if resource_ban.picker_index(version, 'en') else []
                self.save(section, item_fields(add=hats + [amulet], remove=[default])
                          + (resource_fields(add=keys) if keys else []))
                final = [item_id for item_id in self.drawn_ids(page) if item_id != default] + hats + [amulet]
                self.page_post(page, final, keys)
                self.assertEqual(self.stored_ids(page), self.stored_ids(section))
                self.assertEqual(self.banned(page), self.banned(section))
                self.save(section, item_fields(remove=[hats[0]]) + (resource_fields(remove=keys[:1]) if keys else []))
                self.page_post(page, [item_id for item_id in final if item_id != hats[0]], keys[1:])
                self.assertEqual(self.stored_ids(page), self.stored_ids(section))
                self.assertEqual(self.banned(page), self.banned(section))

    def test_a_save_without_the_group_leaves_the_exclusions_blob_byte_identical(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                keys = self.resources(version, 1) if resource_ban.picker_index(version, 'en') else []
                self.page_post(char, self.drawn_ids(char) + self.pieces(char, 2), keys)
                before = self.blobs(char)
                self.save(char, [])
                self.save(char, [('forbid_add', str(self.pieces(char, 1)[0])),
                                 ('forbid_remove', str(self.drawn_ids(char)[0])),
                                 ('resource_add', self.resources(version, 3)[-1]
                                  if keys else '1:resource')])
                self.assertEqual(before, self.blobs(char))

    def test_a_marked_group_that_changes_nothing_writes_nothing(self):
        char = self.create('dofus3')
        hat = self.pieces(char, 1)[0]
        self.page_post(char, self.drawn_ids(char) + [hat], self.resources('dofus3', 1))
        before = self.blobs(char)
        self.save(char, item_fields(add=[hat]) + resource_fields(add=self.resources('dofus3', 1)))
        self.save(char, item_fields(add=[hat], remove=[hat]))
        self.assertEqual(before, self.blobs(char))

    def test_a_forbid_made_from_the_build_page_between_load_and_save_survives(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                self.edit_page(char)
                elsewhere = self.pieces(char, 1, 'Amulet')[0]
                item = get_structure(version).get_item_by_id(elsewhere)
                built = self.post(version, '/setitemforbidden/%d/' % char.pk,
                                  [('slot', 'amulet'), ('item_id', str(elsewhere)),
                                   ('equip', item.name), ('forbidden', 'true')])
                self.assertEqual(200, built.status_code)
                hat = self.pieces(char, 1)[0]
                default = self.drawn_ids(char)[0]
                self.save(char, item_fields(add=[hat], remove=[default]))
                stored = get_all_exclusions_ids(self.reload(char))
                self.assertIn(elsewhere, stored)
                self.assertIn(hat, stored)
                self.assertNotIn(default, stored)

    def test_default_exclusions_are_never_re_added_on_edit(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                default = self.drawn_ids(char)[0]
                self.save(char, item_fields(remove=[default]))
                self.save(char, item_fields(add=self.pieces(char, 1)), level=150)
                self.save(char, [('reapply', 'reapply')], level=180)
                self.assertNotIn(default, get_all_exclusions_ids(self.reload(char)))
                self.assertNotIn(default, [entry['id'] for entry in self.section_data(char)['state']['items']])


class TheSectionRefusesWhatThePageCannotSendTests(_Forbids):

    def test_the_resource_cap_is_kept_with_a_note(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                cap = resource_ban.MAX_BANNED_RESOURCES
                keys = self.resources(version, cap + 2)
                char = self.create(version)
                self.page_post(char, self.drawn_ids(char), keys[:cap - 1])
                answer = self.save(char, resource_fields(add=keys[cap - 1:])).json()
                self.assertEqual(cap, len(self.banned(char)))
                self.assertEqual(sorted(keys[:cap]), self.banned(char))
                self.assertEqual(['You can forbid at most %d resources.' % cap], answer['forbids']['notes'])
                answer = self.save(char, resource_fields(add=keys[cap + 1:], remove=keys[:1])).json()
                self.assertEqual(sorted(keys[1:cap] + keys[cap + 1:]), self.banned(char))
                self.assertEqual([], answer['forbids']['notes'])

    def test_unknown_keys_and_ids_are_refused_with_a_note_and_nothing_stored(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                other = 'dofus2' if version == 'retro' else 'retro'
                foreign = [item_id for item_id in get_structure(other).get_all_unique_items_ids_with_type()
                           if get_structure(version).get_item_by_id(item_id) is None][0]
                set_current_game_version(version)
                before = self.blobs(char)
                answer = self.save(char, item_fields(add=['abc', '999999999', str(foreign)])
                                   + resource_fields(add=['1:zzz', 'not a key', '999999999:resource'])).json()
                self.assertEqual(before, self.blobs(char))
                self.assertEqual(['Item not found', 'Resource not found'], answer['forbids']['notes'])

    def test_an_or_family_is_forbidden_once(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                structure = get_structure(version)
                if GELANO not in structure.get_all_unique_items_ids_with_type():
                    self.skipTest('no Gelano on %s' % version)
                char = self.create(version)
                self.save(char, item_fields(add=[GELANO, GELANO_ROW]))
                stored = get_all_exclusions_ids(self.reload(char))
                self.assertEqual(1, len([item_id for item_id in stored if item_id in (GELANO, GELANO_ROW)]))
                self.page_post(char, [item_id for item_id in self.drawn_ids(char) if item_id != GELANO])
                self.post(version, '/setitemforbidden/%d/' % char.pk,
                          [('slot', 'ring1'), ('item_id', str(GELANO_ROW)), ('equip', 'Gelano'),
                           ('forbidden', 'true')])
                self.save(char, item_fields(add=[GELANO]))
                stored = get_all_exclusions_ids(self.reload(char))
                self.assertEqual(1, len([item_id for item_id in stored if item_id in (GELANO, GELANO_ROW)]))
                self.assertIn(GELANO, [entry['id'] for entry in self.section_data(char)['state']['items']])
                self.save(char, item_fields(remove=[GELANO]))
                stored = get_all_exclusions_ids(self.reload(char))
                self.assertEqual([], [item_id for item_id in stored if item_id in (GELANO, GELANO_ROW)])


class TheDofusBoxesAndTheSectionTests(_Forbids):

    def allowed_dofus(self, char):
        set_current_game_version(char.game_version)
        structure = get_structure(char.game_version)
        for key, name in sorted(DOFUS_OPTIONS.items()):
            item = structure.get_item_by_name(name)
            if (item is not None and int(item.id) not in get_all_exclusions_ids(self.reload(char))
                    and the_build_can_wear(self.reload(char), item)):
                return key, item
        self.fail('no allowed Dofus on %s' % char.game_version)

    def test_a_dofus_forbidden_in_the_section_and_the_options_box_stay_in_step_in_one_save(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                key, dofus = self.allowed_dofus(char)
                data = self.section_data(char)
                self.assertEqual(dofus.id, data['dofus'][key]['id'])
                self.assertEqual('Dofus', data['dofus'][key]['type'])
                hat = self.pieces(char, 1)[0]
                answer = self.save(char, [('setup_options', 'dofus'), ('dofus_add', key)]
                                   + item_fields(add=[hat])).json()
                stored = get_all_exclusions_ids(self.reload(char))
                self.assertEqual(1, stored.count(dofus.id))
                self.assertIn(hat, stored)
                self.assertIn(dofus.id, [entry['id'] for entry in answer['forbids']['items']])
                self.assertIsNone(answer['more']['values'][key])
                answer = self.save(char, [('setup_options', 'dofus'), ('dofus_add', key)]
                                   + item_fields(add=[dofus.id])).json()
                self.assertEqual(1, get_all_exclusions_ids(self.reload(char)).count(dofus.id))
                answer = self.save(char, [('setup_options', 'dofus'), ('dofus_remove', key)]).json()
                self.assertNotIn(dofus.id, get_all_exclusions_ids(self.reload(char)))
                self.assertNotIn(dofus.id, [entry['id'] for entry in answer['forbids']['items']])
                self.assertEqual('on', answer['more']['values'][key])

    def test_forbid_then_lock_in_one_save_ends_locked(self):
        for version in VERSIONS:
            with self.subTest(version=version):
                char = self.create(version)
                key, dofus = self.allowed_dofus(char)
                answer = self.save(char, item_fields(add=[dofus.id]) + slot_fields({'dofus1': dofus.id})).json()
                self.assertEqual(dofus.id, get_inclusions_dict(self.reload(char))['dofus1'])
                self.assertNotIn(dofus.id, get_all_exclusions_ids(self.reload(char)))
                self.assertNotIn(dofus.id, [entry['id'] for entry in answer['forbids']['items']])
                self.assertTrue(answer['locks']['lifted'].startswith('Locked, so no longer forbidden'))

    def test_a_forbid_of_a_locked_piece_alone_unlocks_it_as_the_forbid_page_does(self):
        char = self.create('dofus3')
        key, dofus = self.allowed_dofus(char)
        self.save(char, slot_fields({'dofus1': dofus.id}))
        self.save(char, item_fields(add=[dofus.id]))
        self.assertNotIn('dofus1', get_inclusions_dict(self.reload(char)))
        self.assertIn(dofus.id, get_all_exclusions_ids(self.reload(char)))


CONTROLLER = """
var log = {draws: 0, items: null, resources: null, markers: null, badge: null, pending: 0, notes: null,
           summary: null, total: null, limit: null, boxes: []};
var boxes = {'42': {disabled: false}, '43': {disabled: true}};
function fakeView() {
    return {
        boxed: function(id) { return forbidBoxOwns(boxes[id]); },
        box: function(id, forbidden) { log.boxes.push([id, forbidden]); },
        draw: function(items, resources) {
            log.draws += 1;
            log.items = items.map(function(item) { return item.id; });
            log.resources = resources.map(function(resource) { return resource.key; });
        },
        total: function(text) { log.total = text; },
        summary: function(text) { log.summary = text; },
        notes: function(notes) { log.notes = notes; },
        limit: function(on) { log.limit = on; },
        markers: function(now) { log.markers = now; },
        badge: function(count) { log.badge = count; },
        pending: function() { log.pending += 1; }
    };
}
var stored = {items: [{id: 11, name: 'Hat', type: 'Hat'}, {id: 42, name: 'Ochre', type: 'Dofus'}],
              resources: [{key: '1:resource', name: 'Ash', count: 3, image_url: null}],
              total_text: 'In all, 3', summary: '2 items forbidden', notes: []};
var data = {state: JSON.parse(JSON.stringify(stored)), max_resources: 2};
var section = forbidSection(data, fakeView());
function none() { return {add: [], remove: [], resourceAdd: [], resourceRemove: []}; }
"""


class TheSectionControllerTests(_Forbids):

    def drive(self, body):
        return run_script(self, CONTROLLER + body)

    def test_the_baseline_is_taken_after_the_stored_forbids_are_drawn_and_nothing_is_marked(self):
        result = self.drive("return [log.items, log.resources, log.total, log.markers, none(), log.badge, log.pending];")
        self.assertEqual([[11, 42], ['1:resource'], 'In all, 3', result[4], result[4], 0, 0], result)

    def test_only_the_changed_ids_are_posted_and_one_put_back_is_not(self):
        result = self.drive("""
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
section.unforbid(11);
section.forbidResource({key: '2:resource', name: 'Oak'});
var marked = log.markers;
section.forbid({id: 11, name: 'Hat', type: 'Hat'});
section.unforbidResource('2:resource');
return [marked, log.markers, log.badge, log.pending, log.total];
""")
        self.assertEqual([{'add': ['22'], 'remove': ['11'], 'resourceAdd': ['2:resource'], 'resourceRemove': []},
                          {'add': ['22'], 'remove': [], 'resourceAdd': [], 'resourceRemove': []}, 1, 5, ''],
                         result)

    def test_a_piece_without_a_type_or_already_forbidden_changes_nothing(self):
        result = self.drive("""
var answers = [section.forbid({id: 11, name: 'Hat', type: 'Hat'}), section.forbid({id: 23, name: 'x', type: null}),
               section.unforbid(99)];
return [answers, log.markers, log.pending, none()];
""")
        self.assertEqual([[False, False, False], result[3], 0, result[3]], result)

    def test_a_dofus_with_an_options_box_moves_the_box_and_is_never_posted_by_the_section(self):
        result = self.drive("""
section.unforbid(42);
var afterUnforbid = [log.markers, log.boxes.slice(), log.pending];
section.forbid({id: 42, name: 'Ochre', type: 'Dofus'});
section.follow({id: 42, name: 'Ochre', type: 'Dofus'}, false);
var followed = [log.items, log.markers, log.pending];
section.follow({id: 42, name: 'Ochre', type: 'Dofus'}, true);
return [afterUnforbid, log.boxes, followed, log.items, none()];
""")
        nothing = result[4]
        self.assertEqual([[nothing, [['42', False]], 1], [['42', False], ['42', True]],
                          [[11], nothing, 2], [11, 42], nothing], result)

    def test_only_a_usable_options_box_owns_its_dofus(self):
        result = self.drive("return [forbidBoxOwns({disabled: false}), forbidBoxOwns({disabled: true}), forbidBoxOwns(null)];")
        self.assertEqual([True, False, False], result)

    def test_a_greyed_dofus_forbidden_in_the_section_is_posted_and_its_box_unticked_silently(self):
        result = self.drive("""
section.forbid({id: 43, name: 'Turquoise', type: 'Dofus'});
var forbidden = [log.markers, log.boxes.slice()];
section.unforbid(43);
return [forbidden, log.markers, log.boxes];
""")
        nothing = result[1]
        self.assertEqual([[dict(nothing, add=['43']), [['43', True]]], nothing, [['43', True], ['43', False]]],
                         result)

    def test_the_resource_cap_refuses_one_more_with_a_note(self):
        result = self.drive("""
var first = section.forbidResource({key: '2:resource', name: 'Oak'});
var second = section.forbidResource({key: '3:resource', name: 'Elm'});
var capped = log.limit;
section.unforbidResource('1:resource');
return [first, second, capped, log.limit, log.markers.resourceAdd, log.markers.resourceRemove];
""")
        self.assertEqual(['added', 'cap', True, False, ['2:resource'], ['1:resource']], result)

    def test_discard_restores_the_stored_forbids_and_drops_every_marker(self):
        result = self.drive("""
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
section.unforbidResource('1:resource');
var before = log.pending;
section.restore(JSON.parse(JSON.stringify(stored)), false);
return [log.items, log.resources, log.markers, log.badge, log.pending === before, log.total, log.notes];
""")
        self.assertEqual([[11, 42], ['1:resource'], result[2], 0, True, 'In all, 3', []], result)
        self.assertEqual({'add': [], 'remove': [], 'resourceAdd': [], 'resourceRemove': []}, result[2])

    def test_a_save_answer_rebaselines_and_edits_made_during_the_save_are_kept_and_marked_alone(self):
        result = self.drive("""
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
section.sending();
section.unforbid(11);
section.forbidResource({key: '2:resource', name: 'Oak'});
var answer = JSON.parse(JSON.stringify(stored));
answer.items.push({id: 22, name: 'Amulet', type: 'Amulet'});
answer.items.push({id: 33, name: 'Forbidden elsewhere', type: 'Ring'});
answer.summary = '4 items forbidden';
answer.notes = ['Item not found'];
var calls = log.pending;
section.restore(answer, true);
return [log.items, log.resources, log.markers, log.summary, log.notes, log.pending > calls];
""")
        self.assertEqual([[42, 22, 33], ['1:resource', '2:resource'],
                          {'add': [], 'remove': ['11'], 'resourceAdd': ['2:resource'], 'resourceRemove': []},
                          '4 items forbidden', ['Item not found'], True], result)

    def test_a_save_answer_without_edits_during_it_leaves_nothing_pending(self):
        result = self.drive("""
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
section.sending();
var answer = JSON.parse(JSON.stringify(stored));
answer.items.push({id: 22, name: 'Amulet', type: 'Amulet'});
var calls = log.pending;
section.restore(answer, true);
section.sending();
section.forbid({id: 22, name: 'Amulet', type: 'Amulet'});
return [log.items, log.markers, log.badge, log.pending === calls];
""")
        self.assertEqual([[11, 42, 22], {'add': [], 'remove': [], 'resourceAdd': [], 'resourceRemove': []}, 0, True],
                         result)
