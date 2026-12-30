# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
from types import SimpleNamespace

from django.http import QueryDict

from chardata import user_preferences
from chardata.models import Char, CharBaseStats
from chardata.options import get_available_options
from chardata.options_view import parse_options_post
from chardata.required_passives import OFFERED_FIELD, posted_required_passives
from chardata.setup_options import (CHECKED, DOFUS_GROUP_OPTIONS, EXO_FIELDS, EXO_PLACEMENT_FIELD,
                                    GROUP_FIELD, MOUNT_FIELDS, POINTS_FIELD, SCROLL_FIELD,
                                    _exo_value, apply_option_groups, creation_scroll, defaults_at,
                                    exo_placement_value, more_options_for)
from chardata.setup_preview import MAX_LEVEL
from fashionistapulp.dofus_constants import max_scroll_for_version
from fashionistapulp.model import TRANSCENDENCE_OPTION

DRACORUNE_FIELD = 'dracorunes'


def _blank(value):
    return value is None or value == ''


def _same(wanted, found):
    if _blank(wanted) or _blank(found):
        return _blank(wanted) == _blank(found)
    return str(wanted) == str(found)


def settings_table(game_version):
    return more_options_for(Char(level=MAX_LEVEL, game_version=game_version), game_version, [])


def kept_entry(table, entry):
    if not entry:
        return None
    offered = dict((group, names) for group, names in table['groups'])
    site = defaults_at(table, MAX_LEVEL)
    groups = [group for group in entry['groups'] if group in offered]
    fields = {name: entry['fields'][name] for group in groups for name in offered[group]
              if name in entry['fields'] and not _same(site.get(name), entry['fields'][name])}
    groups = [group for group in groups if any(name in fields for name in offered[group])]
    return {'groups': groups, 'fields': fields} if groups else None


def account_entry(user, game_version, table):
    return kept_entry(table, user_preferences.new_build_defaults(user, game_version))


def fields_at(table, entry, level):
    defaults = defaults_at(table, level)
    offered = dict((group, names) for group, names in table['groups'])
    fields = {name: defaults.get(name) for group in entry['groups'] for name in offered[group]}
    fields.update(entry['fields'])
    for name, needed in table['levels'].items():
        if needed > level and name in fields:
            fields[name] = None
    return fields


def _posted_values(post, more):
    available = get_available_options()
    options = parse_options_post(SimpleNamespace(POST=post), None)
    values = {}
    for name in EXO_FIELDS:
        value = _exo_value(options.get(name, False), available['exo_per_item'])
        values[name] = 'no' if value == 'gelano' and not available['gelano'] else value
    if available.get('exo_placed'):
        values[EXO_PLACEMENT_FIELD] = exo_placement_value(options)
    for name in (DRACORUNE_FIELD, TRANSCENDENCE_OPTION):
        values[name] = str(options.get(name, 0))
    for name in MOUNT_FIELDS + DOFUS_GROUP_OPTIONS:
        values[name] = CHECKED if options.get(name) else None
    for entry in more['dofuses']:
        values[entry['key']] = CHECKED if post.get(entry['key']) is not None else None
    required = posted_required_passives(post) or []
    for entry in more['passives']:
        values[entry['field']] = CHECKED if entry['spell_id'] in required else None
    scrolls = ('fully', 'clean', 'hundred') if more['hundred'] else ('fully', 'clean')
    values[SCROLL_FIELD] = post.get(SCROLL_FIELD) if post.get(SCROLL_FIELD) in scrolls else 'fully'
    values[POINTS_FIELD] = POINTS_FIELD if post.get(POINTS_FIELD) == POINTS_FIELD else None
    return values


def posted_entry(post, game_version):
    more = settings_table(game_version)
    table = more['table']
    values = _posted_values(post, more)
    defaults = defaults_at(table, MAX_LEVEL)
    groups = [group for group, names in table['groups']
              if any(not _same(defaults.get(name), values.get(name)) for name in names)]
    if not groups:
        return None
    fields = {name: values.get(name) for group, names in table['groups'] if group in groups
              for name in names if not _same(defaults.get(name), values.get(name))}
    return {'groups': groups, 'fields': fields}


def settings_context(user, game_version):
    more = settings_table(game_version)
    table = more['table']
    entry = account_entry(user, game_version, table)
    table['site'] = defaults_at(table, MAX_LEVEL)
    more['defaults'] = dict(more['defaults'], **(entry['fields'] if entry else {}))
    more['settings'] = True
    return more


def with_account_defaults(user, game_version, more):
    entry = account_entry(user, game_version, more['table']) if user.is_authenticated else None
    if entry:
        more['defaults'] = dict(more['defaults'], **entry['fields'])
        more['table']['profile'] = entry
        more['profile'] = True
    return more


def apply_build_defaults(request, char):
    user = request.user
    if not user.is_authenticated:
        return
    table = settings_table(char.game_version)['table']
    entry = account_entry(user, char.game_version, table)
    if entry:
        post = QueryDict(mutable=True)
        post.setlist(GROUP_FIELD, entry['groups'])
        for name, value in fields_at(table, entry, char.level).items():
            if value is not None:
                post[name] = value
        if 'passives' in entry['groups']:
            post[OFFERED_FIELD] = '1'
        apply_option_groups(SimpleNamespace(POST=post, user=user), char)
        full = max_scroll_for_version(char.game_version, char.level)
        scroll = creation_scroll(post, full)
        if scroll != full:
            CharBaseStats.objects.filter(char=char).update(scrolled_value=scroll, total_value=scroll)
    char.save()
