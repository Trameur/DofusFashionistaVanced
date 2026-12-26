# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The weights and minimums a player edited on /setup/, saved on the new build."""
import math
import re

from django.http import QueryDict

from chardata.weights_minimums import MINIMUM_LIMIT, merge_minimum_fields, page_state
from chardata.wizard_sliders import apply_weight_fields

WEIGHT_PREFIX = 'weight_'
MINIMUM_PREFIX = 'min_'
GROUP_FIELD = 'setup_weights'
EDIT_GROUPS = ('weights', 'minimums')
RESET_FIELD = 'weights_reset'
MAXIMUM_FIELDS = ('max_posted', 'max_stat', 'max_value', 'max_mode', 'max_changed')
NUMBER = re.compile(r'[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?')


def posted_integer(raw):
    """The whole number a typed value stands for, halves rounding up as the panel's boxes do, or None."""
    text = (raw or '').strip()
    if not NUMBER.fullmatch(text):
        return None
    number = float(text)
    if not math.isfinite(number):
        return None
    floor = math.floor(number)
    return floor + 1 if number - floor >= 0.5 else floor


def _posts_edits(post):
    return any(name.startswith((WEIGHT_PREFIX, MINIMUM_PREFIX)) for name in post)


def touched_fields(char, post):
    """(weights, minimums): the posted values that differ from what the build holds, as page fields."""
    state = page_state(char)
    weights = {}
    for key, shown in state['weights'].items():
        value = posted_integer(post.get(WEIGHT_PREFIX + key))
        if value is not None and value != shown:
            weights[WEIGHT_PREFIX + key] = str(value)
    minimums = {}
    for key, stored in state['minimums'].items():
        name = MINIMUM_PREFIX + key
        if name not in post:
            continue
        raw = (post.get(name) or '').strip()
        if raw == '':
            if stored != '':
                minimums[name] = ''
            continue
        value = posted_integer(raw)
        if value is not None and abs(value) <= MINIMUM_LIMIT and value != stored:
            minimums[name] = str(value)
    return weights, minimums


def apply_touched_fields(char, post):
    """Saves the minimums, then the weights, the player changed; a build nothing was edited on stays as it is."""
    if not _posts_edits(post):
        return
    weights, minimums = touched_fields(char, post)
    if minimums:
        merge_minimum_fields(char, minimums)
    if weights:
        apply_weight_fields(char, weights, WEIGHT_PREFIX)


def _group_fields(post, groups):
    fields = QueryDict(mutable=True)
    for name in post:
        if (name.startswith(WEIGHT_PREFIX) and 'weights' in groups
                or (name.startswith(MINIMUM_PREFIX) or name in MAXIMUM_FIELDS)
                and 'minimums' in groups):
            fields.setlist(name, post.getlist(name))
    return fields


def apply_edit_weight_groups(char, post):
    """Saves the weights and minimums groups the build details page marks as changed, through the /weightsminspost/ functions; a field not posted keeps its value."""
    groups = set(post.getlist(GROUP_FIELD)) & set(EDIT_GROUPS)
    if not groups:
        return
    fields = _group_fields(post, groups)
    weights, minimums = touched_fields(char, fields)
    if minimums or 'max_posted' in fields:
        changed = QueryDict(mutable=True)
        changed.update(minimums)
        for name in MAXIMUM_FIELDS:
            if name in fields:
                changed.setlist(name, fields.getlist(name))
        merge_minimum_fields(char, changed)
    if 'weights' in groups and post.get(RESET_FIELD) == '1':
        from chardata.presets import default_build_weights
        apply_weight_fields(char, fields, WEIGHT_PREFIX, default_build_weights(char))
    elif weights:
        apply_weight_fields(char, weights, WEIGHT_PREFIX)
