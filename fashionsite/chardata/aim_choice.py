# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The monster a search is aimed at, as the setup page offers it and the solution page reports it."""
from django.utils.translation import gettext, gettext_lazy as _

from chardata.char_blobs import read_char_blob
from chardata.fight_turns import share_of_hp
from chardata.fight_value import AIM_OPTION, AIMED_GAMES, read_aim, read_fight
from chardata.options import set_setup_choices
from chardata.targets import read_target
from fashionistapulp.game_versions import main_game

FIELD = 'aim'
NO_DAMAGE_NOTE = _("This monster is ignored: the build does not count its best turn's damage.")
NO_CHARACTERISTICS_NOTE = _('This monster is ignored: the game files do not give all its characteristics.')
GONE_NOTE = _('This monster is ignored: it is not in this version of the game. Choose another one.')
REFUSAL_NOTES = {'weights': NO_DAMAGE_NOTE, 'characteristics': NO_CHARACTERISTICS_NOTE}


def aim_offered(game_version):
    """Whether a search of this version can be aimed at a monster."""
    from chardata.spells_view import target_version
    return main_game(game_version) in AIMED_GAMES and bool(target_version(game_version))


def _label(target):
    return gettext('%(name)s, grade %(grade)s') % {'name': target.label, 'grade': target.ref[2]}


def aim_state(char):
    """{'target', 'label', 'refusal', 'note'} of the monster the build asks for, empty strings without one."""
    asked = read_char_blob(char.options, {}, 'options', char).get(AIM_OPTION)
    token = asked.get('target') if isinstance(asked, dict) else None
    target = read_target(char.game_version, token)[0] if isinstance(token, str) else None
    refusal = read_aim(char)[1] if aim_offered(char.game_version) else ''
    return {'target': token if target is not None else '',
            'label': _label(target) if target is not None else '',
            'refusal': refusal,
            'note': str(REFUSAL_NOTES.get(refusal, GONE_NOTE)) if refusal else ''}


def store_posted_aim(char, post):
    """Stores the monster of a setup form, or drops it when the form empties it; anything else keeps the build's own."""
    token = post.get(FIELD)
    if token is None or not aim_offered(char.game_version):
        return
    if not token:
        set_setup_choices(char, {AIM_OPTION: None})
        return
    target = read_target(char.game_version, token)[0] if token.startswith('m') else None
    if target is not None:
        set_setup_choices(char, {AIM_OPTION: {'version': char.game_version, 'target': target.token()}})


def without_aim(options):
    return {key: value for key, value in options.items() if key != AIM_OPTION}


def _line(name, plain, kept, unit='', more_is_better=True):
    gain = kept - plain
    better = gain > 0 if more_is_better else gain < 0
    return {'name': name, 'plain': plain, 'kept': kept, 'unit': unit, 'gain': gain,
            'verdict': '' if not gain else 'better' if better else 'worse'}


def _shown(fight):
    """(turn on the monster, share of HP taken) as the spells page counts them, as the search did for one stored without them."""
    return (fight.get('dealt_shown', fight['dealt']),
            share_of_hp(int(round(fight.get('taken_shown', fight['taken']))), fight['hp']) or 0)


def aim_report(char, minimal, solution):
    """What the solution page says of an aimed search, None when its monster is no longer the build's or the set changed since."""
    ran = getattr(minimal, 'aim', None)
    if not isinstance(ran, dict) or solution is None:
        return None
    aim = read_aim(char)[0]
    if aim is None or aim.target.token() != ran['target']:
        return None
    plain, kept = ran['fights'][0], ran['fights'][ran['kept']]
    now = read_fight(char, solution, aim)
    if (int(round(now.taken)), now.dealt, now.hp) != (int(round(kept['taken'])), kept['dealt'], kept['hp']):
        return None
    if not ran['kept']:
        plain = kept = now._asdict()
    elif 'dealt_shown' in kept and _shown(kept) != _shown(now._asdict()):
        return None
    (plain_turn, plain_share), (turn, share) = _shown(plain), _shown(kept)
    lines = [_line(gettext('Your best turn on it'), plain_turn, turn),
             _line(gettext('Share of your HP its strongest turn takes'), plain_share, share, '%', False)]
    lines += [line for line in (_line(gettext('HP'), plain['hp'], kept['hp']),
                                _line(gettext('Range'), plain['range'], kept['range'])) if line['gain'] < 0]
    return {'monster': _label(aim.target), 'target': ran['target'], 'aimed': bool(ran['kept']),
            'finished': ran['finished'], 'lines': lines}
