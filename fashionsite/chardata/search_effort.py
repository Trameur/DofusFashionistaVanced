# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The search effort levels of the /setup/ page: how many searches run in a row when one finds no set."""
import json
from collections import namedtuple

from django.utils.translation import gettext, gettext_lazy as _

from fashionistapulp.lpproblem import TIME_LIMIT_SECONDS

EFFORT_STORAGE_KEY = 'fm_search_effort'
DEFAULT_EFFORT = 'standard'

EffortLevel = namedtuple('EffortLevel', 'key label rounds')

EFFORT_LEVELS = (
    EffortLevel(DEFAULT_EFFORT, _('Standard'), 1),
    EffortLevel('high', _('High'), 2),
    EffortLevel('max', _('Max'), 4),
)
EFFORT_BY_KEY = {level.key: level for level in EFFORT_LEVELS}


def rounds_of(key):
    """Searches one solve may run in a row at this level; an unknown key runs one, like Standard."""
    level = EFFORT_BY_KEY.get(key)
    return level.rounds if level is not None else EFFORT_BY_KEY[DEFAULT_EFFORT].rounds


def rounds_json():
    return json.dumps({level.key: level.rounds for level in EFFORT_LEVELS}, sort_keys=True)


def level_text(level):
    values = {'rounds': level.rounds, 'seconds': TIME_LIMIT_SECONDS}
    if level.key == DEFAULT_EFFORT:
        return gettext('One search of up to %(seconds)s s. Enough for most builds.') % values
    if level.key == 'max':
        return gettext('Can take several minutes: up to %(rounds)s searches in a row, %(seconds)s s '
                       'each, stopping at the first set found. Mainly helps builds whose minimums '
                       'are very hard to reach.') % values
    return gettext('If a search finds no set, up to %(rounds)s searches in a row, %(seconds)s s '
                   'each. Stops at the first set found.') % values


def effort_context():
    """The search effort slider of the /setup/ page, Standard selected until the page reads the stored choice."""
    levels = [{'key': level.key, 'label': level.label, 'text': level_text(level), 'index': index}
              for index, level in enumerate(EFFORT_LEVELS)]
    default = [level for level in levels if level['key'] == DEFAULT_EFFORT][0]
    return {'levels': levels, 'default': DEFAULT_EFFORT, 'default_index': default['index'],
            'default_label': default['label'], 'last_index': len(levels) - 1,
            'storage_key': EFFORT_STORAGE_KEY, 'rounds': rounds_json()}
