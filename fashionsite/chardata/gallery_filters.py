# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The gallery filters that open each stored set: every answer is kept for the whole host, and a request adds a bounded number of them."""
import os
from contextlib import nullcontext

from chardata import turn_limits
from chardata.data_versions import current_data_version
from chardata.solver_slots import SolverRefused, gallery_turn
from fashionistapulp.fashionista_config import get_items_db_path

_RULES = 3
_MAX_KEPT = 65536
# Shorter than the day an inventory change is remembered
_KEPT_SECONDS = 23 * 60 * 60
_BUILDS_PER_QUERY = 50


def data_revision(game_version):
    items = os.stat(get_items_db_path(game_version))
    return '%s-%d-%d' % (current_data_version(game_version), items.st_size, items.st_mtime_ns)


def _key(game_version, revision=None):
    return 'gallery-flags-%d-%s-%s' % (_RULES, game_version, revision or data_revision(game_version))


def _mark(modified_time, gender, owner_id, forge, changes):
    return modified_time, gender, owner_id, forge, changes.get(owner_id)


def _builds_to_list(page_number, page_size, everything):
    """How many builds have to be listed before this page and the link to the next one are right."""
    try:
        page = int(page_number)
    except (TypeError, ValueError):
        page = 1
    return page * page_size + 1 if page > 0 else everything


class _Walk(object):
    """The builds of a gallery in its order, up to the first one no request has checked yet."""

    def __init__(self, rows, known, keeps):
        self.rows = rows
        self.known = known
        self.keeps = keeps
        self.ids = []
        self.at = 0

    def go_on(self):
        while self.at < len(self.rows):
            pk, mark = self.rows[self.at]
            saved, facts = self.known.get(pk, (None, None))
            if saved != mark:
                break
            self.at += 1
            if facts is not None and self.keeps(*facts):
                self.ids.append(pk)

    def is_complete(self):
        return self.at == len(self.rows)

    def unchecked(self):
        return [place for place in range(self.at, len(self.rows))
                if self.known.get(self.rows[place][0], (None,))[0] != self.rows[place][1]]


def _forget_changed(known, changes):
    """Drop older answers before the inventory change itself expires."""
    for pk, (mark, facts) in list(known.items()):
        _modified, _gender, owner_id, _forge, inventory_time = mark
        if facts is None or inventory_time != changes.get(owner_id):
            del known[pk]


def _check(walk, enough, check, begun, changes, visible):
    places = walk.unchecked()
    for start in range(0, len(places), _BUILDS_PER_QUERY):
        part = places[start:start + _BUILDS_PER_QUERY]
        chars = visible.in_bulk([walk.rows[place][0] for place in part])
        for place in part:
            if begun is not None:
                limit = turn_limits.QUICK_CPU_SECONDS if len(walk.ids) >= enough else turn_limits.REQUEST_CPU_SECONDS
                if turn_limits.cpu_clock() - begun >= limit:
                    return
            pk, mark = walk.rows[place]
            char = chars.get(pk)
            facts = None
            if char is not None:
                mark = _mark(char.modified_time, char.gender, char.owner_id, char.weapon_forge, changes)
                walk.rows[place] = (pk, mark)
                facts = check(char)
            walk.known[pk] = mark, facts
            walk.go_on()


def kept_ids(builds, game_version, keeps, check, page_number, page_size, changes, visible, revision=None):
    """Return the matching ids in order up to the first unchecked build, and whether the list is complete.

    check(char) returns the language-independent facts for keeps, regardless of the filters in use.
    """
    wakfu = game_version == 'wakfu'
    if wakfu:
        visible = visible.only('game_version', 'modified_time', 'gender', 'owner_id',
                               'weapon_forge', 'minimal_solution')
    rows = [(pk, _mark(moment, gender, owner_id, forge, changes))
            for pk, moment, gender, owner_id, forge in builds]
    begun = None if wakfu else turn_limits.cpu_clock()
    key = _key(game_version, revision)

    def walk_what_is_known():
        walk = _Walk(rows, turn_limits.read_shared([key]).get(key) or {}, keeps)
        walk.go_on()
        return walk

    walk = walk_what_is_known()
    if not walk.is_complete():
        try:
            with (nullcontext() if wakfu else gallery_turn()):
                if not wakfu:
                    walk = walk_what_is_known()
                if not walk.is_complete():
                    _check(walk, _builds_to_list(page_number, page_size, len(rows) + 1), check,
                           begun, changes, visible)
                    _forget_changed(walk.known, changes)
                    if len(walk.known) > _MAX_KEPT:
                        walk.known = dict(list(walk.known.items())[-_MAX_KEPT:])
                    turn_limits.keep_shared(key, walk.known, _KEPT_SECONDS)
        except SolverRefused:
            pass
    return walk.ids, walk.is_complete()
