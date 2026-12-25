# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The gallery filters that open each stored set: every answer is kept for the whole host, and a request adds a bounded number of them."""
import os

from chardata import turn_limits
from chardata.inventory_changes import last_touched
from chardata.models import Char
from chardata.solver_slots import SolverRefused, gallery_turn
from fashionistapulp.fashionista_config import get_items_db_path

INVALID = 1
TEMPORIX = 2
GONE = 4
_FLAG_BITS = 3
_RULES = 1
# Shorter than the day an inventory change is remembered
_KEPT_SECONDS = 23 * 60 * 60
_BUILDS_PER_QUERY = 50


def _key(game_version):
    items = os.stat(get_items_db_path(game_version))
    return 'gallery-flags-%d-%s-%d-%d' % (_RULES, game_version, items.st_size, items.st_mtime_ns)


def _mark(modified_time, gender):
    moment = int(modified_time.timestamp() * 1000000) if modified_time else 0
    return moment * 2 + (gender == 1)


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
            code = self.known.get(pk)
            if code is None or code >> _FLAG_BITS != mark:
                break
            self.at += 1
            flags = code & (1 << _FLAG_BITS) - 1
            if not flags & GONE and self.keeps(bool(flags & INVALID), bool(flags & TEMPORIX)):
                self.ids.append(pk)

    def is_complete(self):
        return self.at == len(self.rows)

    def unchecked(self):
        return [place for place in range(self.at, len(self.rows))
                if self.known.get(self.rows[place][0], -1) >> _FLAG_BITS != self.rows[place][1]]


def _forget_changed(known, game_version, changes):
    """Drops what was read before an inventory change: once the change is forgotten it would look current again."""
    builds = Char.objects.filter(owner_id__in=list(changes), game_version=game_version)
    for pk, modified_time, gender, owner_id in builds.values_list('id', 'modified_time', 'gender', 'owner_id'):
        if known.get(pk, -1) >> _FLAG_BITS != _mark(last_touched(modified_time, owner_id, changes), gender):
            known.pop(pk, None)


def _check(walk, enough, check, spent, changes, visible):
    places = walk.unchecked()
    for start in range(0, len(places), _BUILDS_PER_QUERY):
        part = places[start:start + _BUILDS_PER_QUERY]
        chars = visible.in_bulk([walk.rows[place][0] for place in part])
        for place in part:
            if spent() >= (turn_limits.QUICK_CPU_SECONDS if len(walk.ids) >= enough
                           else turn_limits.REQUEST_CPU_SECONDS):
                return
            pk, mark = walk.rows[place]
            char = chars.get(pk)
            flags = GONE
            if char is not None:
                mark = _mark(last_touched(char.modified_time, char.owner_id, changes), char.gender)
                walk.rows[place] = (pk, mark)
                invalid, temporix = check(char)
                flags = INVALID * bool(invalid) | TEMPORIX * bool(temporix)
            walk.known[pk] = mark << _FLAG_BITS | flags
            walk.go_on()


def kept_ids(builds, game_version, keeps, check, page_number, page_size, changes, visible):
    """(ids, complete): of these (id, touched, gender), those keeps(invalid, temporix) wants, in their order.

    check(char) tells (invalid, temporix) of a build no request has checked since its last change, those of inventories in changes included.
    Without the time to check them all, the ids stop before the first build still unchecked.
    """
    rows = [(pk, _mark(moment, gender)) for pk, moment, gender in builds]
    begun = turn_limits.cpu_clock()
    key = _key(game_version)

    def walk_what_is_known():
        walk = _Walk(rows, turn_limits.read_shared([key]).get(key) or {}, keeps)
        walk.go_on()
        return walk

    walk = walk_what_is_known()
    if not walk.is_complete():
        try:
            with gallery_turn():
                walk = walk_what_is_known()
                if not walk.is_complete():
                    _check(walk, _builds_to_list(page_number, page_size, len(rows) + 1), check,
                           lambda: turn_limits.cpu_clock() - begun, changes, visible)
                    _forget_changed(walk.known, game_version, changes)
                    turn_limits.keep_shared(key, walk.known, _KEPT_SECONDS)
        except SolverRefused:
            pass
    return walk.ids, walk.is_complete()
