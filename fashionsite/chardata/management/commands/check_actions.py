# Copyright (C) 2020 The Dofus Fashionista
#
# This program is free software; you can redistribute it and/or
# modify it under the terms of the GNU Lesser General Public
# License as published by the Free Software Foundation; either
# version 3 of the License, or (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU
# Lesser General Public License for more details.
#
# You should have received a copy of the GNU Lesser General Public License
# along with this program; if not, write to the Free Software Foundation,
# Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.

"""Post every action endpoint and report anything that answers 500.

    py fashionsite/manage.py check_actions --settings=fashionsite.settings_dev
    py fashionsite/manage.py check_actions --only retro
"""
import _pickle

from django.core.management.base import BaseCommand, CommandError
from django.test import Client

from fashionistapulp.dofus_constants import SLOT_NAME_TO_TYPE, slots_for
from fashionistapulp.modelresult import ModelResultMinimal
from fashionistapulp.structure import get_structure, set_current_game_version
from fashionistapulp.game_versions import reader_dofus_versions

VERSIONS = tuple(reader_dofus_versions())

SEARCH_TERMS = ('', 'a', 'e', 'ring', 'Mercenary', 'Gelano', 'x' * 300,
                "'; DROP TABLE", '%00', 'Rata')
HOSTILE_PAGES = ('1', '0', '-1', 'abc', '', '99999999')
STAT_FILTERS = ('[]', '[{"stat": "ap", "value": 1}]', 'not json', '{}',
                '[{"stat": "nope", "value": "x"}]')
UNKNOWN_ITEM = 'No Such Item At All'

# Workshop form posts, sent empty and with nonsense
FORM_PATHS = (
    '/statspost/%d/', '/minstatspost/%d/', '/weightsminspost/%d/',
    '/optionspost/%d/',
    '/inclusionspost/%d/', '/exclusionspost/%d/', '/wizardpost/%d/',
    '/wizardgetsliders/%d/', '/setup/%d/', '/save_char/%d/',
    '/initbasestatspost/%d/', '/saveproject/%d/', '/addtag/%d/',
    '/setitemstatoverride/%d/', '/setchargender/%d/', '/setcharcolors/%d/',
    '/setcharhidden/%d/', '/setweaponforge/%d/', '/setpieceadditions/%d/', '/getsharinglink/%d/',
    '/hidesharinglink/%d/',
    '/duplicatemyproject/%d/', '/workshop/addsolution/%d/',
    '/keepgeneration/%d/99999999/', '/namegeneration/%d/99999999/',
)
WORKSHOP_PATHS = (
    '/workshop/add/', '/workshop/stock/', '/workshop/stock/reset/',
    '/workshop/addset/0/', '/workshop/addset/99999999/',
    '/workshop/craft/99999999/', '/workshop/uncraft/99999999/',
    '/workshop/setqty/99999999/', '/workshop/remove/99999999/',
    '/workshop/clear/',
)
# A sent build, as a form field on the import door and as the validator's body
SENT_BUILDS = (
    '', 'not json', '{', '[]', 'null', '{}', '[' * 5000, 'x' * 40000,
    '{"format": "fashionista-build"}',
    '{"format": "fashionista-build", "version": 2, "game": "dofus3", "items": [1]}',
    '{"format": "fashionista-build", "version": 1, "game": "nope", "items": [1]}',
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [99999999, {"id": "x"}, {"id": 1, "stats": "x"}, true, -1], '
    '"level": -4, "class": [], "characteristics": {"vitality": -1}, '
    '"exos": {"ap": 3}, "back_url": "javascript:alert(1)", "source": "localhost"}',
    '{"format": "fashionista-build", "version": 1, "game": "retro", '
    '"items": [{"id": 99999999, "type": "mount", "stats": [{"key": "nope", '
    '"value": 1e400}]}], "name": 5, "scrolls": {"agility": 99999}}',
    # Digits int() refuses: superscripts, circled numbers, past its digit limit
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [99999999], "class": "\u00b2"}',
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [99999999], "class": "\u2460"}',
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [99999999], "class": "' + '9' * 5000 + '"}',
    # Lone surrogate escapes: valid JSON, never valid UTF-8
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [99999999], "name": "abc\\ud83d", "back_url": "https://example.org/\\ud800"}',
    '{"format": "fashionista-build", "version": 1, "game": "dofus3", '
    '"items": [{"id": 99999999, "stats": [{"key": "\\udc00", "value": 1}]}], "\\ud800": 1}',
)
NONSENSE = {'name': 'x' * 400, 'level': 'abc', 'char_level': '-3',
            'value': 'NaN', 'stat': 'no-such-stat', 'weights': '{',
            'gender': '7', 'colors': 'not json', 'hidden': 'maybe',
            'tag': 'x' * 400, 'itemId': 'not-an-id', 'stat_id': '999999',
            'points_str': 'abc', 'scrolled_str': '-1', 'preview_size': 'huge'}


class Command(BaseCommand):
    help = 'Post every action endpoint and report anything that answers 500.'

    def add_arguments(self, parser):
        parser.add_argument('--only', help='one game version')

    def handle(self, *args, **options):
        versions = [v for v in VERSIONS
                    if not options['only'] or v == options['only']]
        if not versions:
            raise CommandError('unknown version %r' % options['only'])

        posted = 0
        findings = []
        for version in versions:
            set_current_game_version(version)
            char, user = self._make_project(version)
            client = Client()
            client.force_login(user)
            prefix = '' if version == 'dofus3' else '/' + version
            try:
                for entry in self._payloads(version, char.pk):
                    path, payload = entry[0], entry[1]
                    posted += 1
                    url = '%s%s' % (prefix, path)
                    try:
                        # A third element posts the payload as a raw body of that type
                        response = (client.post(url, payload, content_type=entry[2])
                                    if len(entry) > 2 else client.post(url, payload))
                    except Exception as error:            # noqa: BLE001
                        findings.append((url, payload, '%s: %s'
                                         % (type(error).__name__,
                                            str(error)[:90])))
                        continue
                    if response.status_code >= 500:
                        findings.append((url, payload, response.status_code))
            finally:
                # The chars cascade off the user
                user.delete()
        set_current_game_version('dofus3')

        self.stdout.write('posts made: %d' % posted)
        if findings:
            self.stdout.write('answered 500 or raised:')
            for url, payload, what in findings:
                self.stdout.write('   %-34s %-58s %s'
                                  % (url, str(payload)[:58], what))
            raise SystemExit(1)
        self.stdout.write('no action endpoint answered 500')

    def _make_project(self, version):
        from django.contrib.auth.models import User
        from chardata.models import Char
        username = 'check-actions-%s' % version
        # A run stopped with Ctrl-C leaves its user behind
        User.objects.filter(username=username).delete()
        user = User.objects.create_user(
            username, 'check-actions-%s@invalid.local' % version, 'pw-42-solid')
        model_input = {
            'char_class': 'Iop', 'char_level': 200, 'origin': 'generated',
            'options': {'ap_exo': False, 'mp_exo': False},
            'base_stats_by_attr': {'Vitality': 0, 'Wisdom': 0, 'Strength': 0,
                                   'Intelligence': 0, 'Chance': 0,
                                   'Agility': 0},
            'locked_equips': {}}
        char = Char.objects.create(
            name='Action Check', char_name='action-check', char_class='Iop',
            char_build='Damage', level=200, minimum_stats=b'',
            minimum_crits=b'', stats_weight=b'', options=b'', inclusions=b'',
            exclusions=b'',
            minimal_solution=_pickle.dumps(
                ModelResultMinimal({}, model_input, {})),
            owner=user, link_shared=False, game_version=version)
        return char, user

    def _payloads(self, version, char_id):
        """(path, POST dict) pairs, in the order the page would send them."""
        structure = get_structure(version)
        for slot in slots_for(version):
            # The picker, ordered by damage and by weighted stats
            for order in ('true', 'false'):
                yield ('/itemexchange/%d/' % char_id,
                       {'slot': slot, 'page': '1', 'order_by_stat': order,
                        'search_term': '', 'stat_filters_json': '[]',
                        'inventory_only': 'false', 'source_filter': ''})
            yield ('/itemadd/%d/' % char_id,
                   {'slot': slot, 'page': '1', 'search_term': '',
                    'stat_filters_json': '[]', 'inventory_only': 'false'})

        # A search term pulls odd items onto page 1
        for slot in ('weapon', 'ring1', 'amulet', 'pet', 'dofus1'):
            for term in SEARCH_TERMS:
                yield ('/itemexchange/%d/' % char_id,
                       {'slot': slot, 'page': '1', 'order_by_stat': 'true',
                        'search_term': term, 'stat_filters_json': '[]',
                        'inventory_only': 'false', 'source_filter': ''})

        for page in HOSTILE_PAGES:
            yield ('/itemexchange/%d/' % char_id,
                   {'slot': 'weapon', 'page': page, 'order_by_stat': 'true',
                    'search_term': '', 'stat_filters_json': '[]'})
        for filters in STAT_FILTERS:
            yield ('/itemexchange/%d/' % char_id,
                   {'slot': 'boots', 'page': '1', 'order_by_stat': 'true',
                    'search_term': '', 'stat_filters_json': filters})
        yield ('/itemexchange/%d/' % char_id, {})
        yield ('/itemexchange/%d/' % char_id, {'slot': 'not-a-slot'})
        yield ('/itemadd/%d/' % char_id, {'slot': 'not-a-slot'})

        # Lock and forbid by name: a real item, an OR group, an unknown name
        names = []
        for slot in ('boots', 'ring1', 'weapon'):
            type_name = SLOT_NAME_TO_TYPE[slot]
            type_id = structure.get_type_id_by_name(type_name)
            for item in structure.get_concatenated_items_lists():
                if item.type == type_id and not item.removed:
                    names.append((slot, item.localized_names.get('en')
                                  or item.name))
                    break
        for group_name in list(structure.or_items)[:2]:
            names.append(('ring1', group_name))
        names.append(('boots', UNKNOWN_ITEM))
        names.append(('boots', ''))
        for slot, name in names:
            for flag in ('true', 'false'):
                yield ('/setitemlocked/%d/' % char_id,
                       {'slot': slot, 'equip': name, 'locked': flag})
                yield ('/setitemforbidden/%d/' % char_id,
                       {'slot': slot, 'equip': name, 'forbidden': flag})

        for slot in ('boots', 'weapon', 'dofus1'):
            yield ('/setslotlockempty/%d/' % char_id,
                   {'slot': slot, 'empty': 'true'})
            yield ('/setslotlockempty/%d/' % char_id,
                   {'slot': slot, 'empty': 'false'})

        for path in FORM_PATHS:
            yield (path % char_id, {})
            yield (path % char_id, dict(NONSENSE))

        # The exclusion list arrives as a JSON string
        for raw in ('[]', '[1, 2]', 'not json', '{"a": 1}', '5', 'null',
                    '[1, "x"]', '["' + 'x' * 300 + '"]'):
            yield ('/exclusionspost/%d/' % char_id, {'exclusions': raw})
        for slot in ('boots', 'weapon'):
            yield ('/inclusionspost/%d/' % char_id, {slot: UNKNOWN_ITEM})

        # The workshop's own actions, with ids that exist nowhere
        for path in WORKSHOP_PATHS:
            yield (path, {})
            yield (path, dict(NONSENSE, item_id='abc', quantity='-5',
                              updates='not json', mode='sideways'))
            yield ('/inclusionspost/%d/' % char_id, {slot: 'x' * 400})

        # A build another site sends; the validator has no version prefix
        for raw in SENT_BUILDS:
            yield ('/import/build/', {'data': raw})
        yield ('/import/build/', dict(NONSENSE, confirm='1', char_class='Iop'))
        if version == 'dofus3':
            for raw in SENT_BUILDS:
                yield ('/api/v1/import/validate/', raw, 'application/json')
            yield ('/api/v1/import/validate/', dict(NONSENSE))

        # The turn panel posts two JSON objects for the combo simulator
        for buffs in ('{}', 'not json', '[]', '{"x": "y"}', '{"1": -5}',
                      '{"power": 99999}', 'null'):
            yield ('/best_combo/%d/' % char_id,
                   {'buff_state': buffs, 'spell_levels': buffs})
        yield ('/spells/%d/' % char_id, {})
        for content in ('', 'x' * 5000, '<script>alert(1)</script>'):
            yield ('/postcomment/%d/' % char_id, {'content': content})

        # The inventory: folders and rolls, keyed by ids the page sends back.
        yield ('/inventory/folder/add/', {'name': 'sweep'})
        yield ('/inventory/folder/add/', {'name': 'x' * 400})
        yield ('/inventory/folder/add/', {})
        for folder_id in ('abc', '-1', '0', '99999999', ''):
            yield ('/inventory/folder/delete/', {'folder_id': folder_id})
            yield ('/inventory/add/', {'folder_id': folder_id, 'item_id': '1'})
        for item_id in ('abc', '-1', '99999999', ''):
            yield ('/inventory/add/', {'folder_id': '1', 'item_id': item_id})
        for custom in ('', '{}', 'not json', '{"mp": "x"}', '{"nope": 3}',
                       '[1, 2]'):
            yield ('/inventory/update/', {'id': '1', 'custom_stats': custom})
        for inv_id in ('abc', '-1', '99999999', ''):
            yield ('/inventory/remove/', {'id': inv_id})
            yield ('/inventory/update/', {'id': inv_id, 'custom_stats': '{}'})

        yield ('/choose_compare_sets_post/', {})
        yield ('/choose_compare_sets_post/',
               {'char1': str(char_id), 'char2': 'abc'})

        # Switching an item writes the solution back, so it goes last.
        for slot in ('boots', 'weapon', 'ring1'):
            type_id = structure.get_type_id_by_name(SLOT_NAME_TO_TYPE[slot])
            item = next((i for i in structure.get_concatenated_items_lists()
                         if i.type == type_id and not i.removed), None)
            if item is not None:
                yield ('/exchange/%d/' % char_id,
                       {'slot': slot, 'itemName': str(item.id)})
            yield ('/exchange/%d/' % char_id,
                   {'slot': slot, 'itemName': 'not-an-id'})
            yield ('/remove/%d/' % char_id, {'slot': slot})
