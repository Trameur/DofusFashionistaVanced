# -*- coding: utf-8 -*-
"""Body, head and gear skins the preview needs to draw a build."""
import json
import os
import re
import sqlite3

from django.conf import settings

from fashionistapulp.game_versions import main_game
from fashionistapulp.structure import get_structure

from chardata.character_assets import has_bone, has_pose, has_skin, look_files

# Ankama breed ids. 19 is unused, Forgelance is 20, Bellaphone 21.
CLASS_TO_BREED = {
    'Feca': 1, 'Osamodas': 2, 'Enutrof': 3, 'Sram': 4, 'Xelor': 5,
    'Ecaflip': 6, 'Eniripsa': 7, 'Iop': 8, 'Cra': 9, 'Sadida': 10,
    'Sacrier': 11, 'Pandawa': 12, 'Rogue': 13, 'Masqueraider': 14,
    'Foggernaut': 15, 'Eliotrope': 16, 'Huppermage': 17, 'Ouginak': 18,
    'Forgelance': 20, 'Bellaphone': 21,
}

# The look string says 1, and the player skeletons are the named bundles
# bone_1-<breed>-static. The numbered bones (2 and up) are monsters and mounts.
BONES_FOR_BREED = '1-%d-static'

# Seated upper body, no legs. The slot's depth in the mount's paint list is
# what puts the near leg in front of the rider.
RIDER_BONES = '9582'
RIDER_SLOT = 'carried_2_0'


def player_bones(breed):
    return BONES_FOR_BREED % breed


def stance_art(breed):
    """What the class holds or leaves on the ground while it stands."""
    return 'stance-%d' % breed

# Slot -> skeleton node.
SLOT_TO_NODE = {
    'hat': 'Chapeau',
    'cloak': 'Cape',
    'shield': 'Bouclier',
    'weapon': 'Arme',
}

# A weapon never draws: no skeleton positions its Arme node in any animation
# and the weapon skin carries only geometry with an identity transform, so the
# placement is worked out at runtime from data we do not download.
UNDRAWN_SLOTS = ('weapon',)

MOUNT_SLOT = 'mount'

# The look scale at which a class is drawn at its ordinary size. Dofus 2 draws in larger units.
REFERENCE_SCALE = 53.0
DOFUS_2_REFERENCE_SCALE = 48.0

# Dofus 3 skin numbers. Beta shares the client, Dofus 2 and Touch keep the same
# equipment designs and match by name. Retro is 1.29 art and shares nothing.
HAS_ART_BY_VERSION = {'dofus3': True, 'beta': True, 'dofus2': True, 'touch': True,
                      'retro': False}
HAS_ART_BY_VERSION['touchbeta'] = HAS_ART_BY_VERSION['touch']
HAS_ART_BY_VERSION['retrobeta'] = HAS_ART_BY_VERSION['retro']
VERSIONS_WITH_ART = tuple(version for version, has_art in HAS_ART_BY_VERSION.items()
                          if has_art)

OWN_ART_OF = {'dofus3': None, 'beta': None, 'dofus2': 'dofus2', 'touch': 'dofus2', 'touchbeta': 'dofus2',
              'retro': None, 'retrobeta': None}

LOOKS_OF = {None: 'breed_looks.json', 'dofus2': 'breed_looks_dofus2.json'}

# The ColorGray slots the art exposes.
COLOR_SLOTS = 6
COLOR_SLOTS_OF = {None: COLOR_SLOTS, 'dofus2': 5}
# Fallback for a breed whose look carries none; the real ones come from the
# client, per breed and per gender.
DEFAULT_COLORS = ['c49a7a', '4a5c84', 'd6c4a0', '605046', '968c82', '968c82']


def breed_colors(breed, gender, family=None):
    """The colours of the class in the game that draws its body, None for Dofus 3."""
    entry = _breed_looks(family).get('%d-%d' % (breed, gender)) or {}
    colors = [c for c in (entry.get('colors') or []) if c]
    slots = COLOR_SLOTS_OF[family]
    return colors if len(colors) == slots else DEFAULT_COLORS[:slots]


def read_colors(raw):
    """The hex triplets a build stores, or nothing when no game has that many."""
    parts = [p.strip().lstrip('#').lower() for p in (raw or '').split(',')]
    parts = [p for p in parts if len(p) == 6 and all(c in '0123456789abcdef' for c in p)]
    return parts if len(parts) in COLOR_SLOTS_OF.values() else []


def parse_colors(raw, defaults=None):
    """The hex triplets a build stores, or the game's own colours."""
    defaults = list(defaults or DEFAULT_COLORS)
    parts = read_colors(raw)
    return parts if len(parts) == len(defaults) else defaults


def colors_as_rgb(raw, defaults=None):
    """Slot number -> [r, g, b], the shape the preview draws with."""
    return {index + 1: [int(value[i:i + 2], 16) for i in (0, 2, 4)]
            for index, value in enumerate(parse_colors(raw, defaults))}


def parse_hidden(raw):
    """The slots a build leaves off the preview, in a stable order."""
    wanted = {p.strip().lower() for p in (raw or '').split(',')}
    known = sorted(SLOT_TO_NODE) + [MOUNT_SLOT]
    return [slot for slot in known if slot in wanted]


# The canvas is exactly twice the css size and keeps the 6:7 shape. The scale is the
# largest one: a hat, wings or a mount that need more room make it smaller. The percent
# is only the label the account page stores.
PREVIEW_BOXES = {
    75: {'canvas': (180, 210), 'css': (90, 105), 'scale': 0.78},
    100: {'canvas': (264, 308), 'css': (132, 154), 'scale': 1.144},
    150: {'canvas': (360, 420), 'css': (180, 210), 'scale': 1.56},
}
PREVIEW_SIZES = tuple(sorted(PREVIEW_BOXES))


def preview_box(percent):
    """Canvas, css size and draw scale for a preview size in percent."""
    if percent not in PREVIEW_BOXES:
        percent = 100
    box = PREVIEW_BOXES[percent]
    return {'percent': percent,
            'canvas_width': box['canvas'][0],
            'canvas_height': box['canvas'][1],
            'css_width': box['css'][0],
            'css_height': box['css'][1],
            'scale': box['scale']}


def preview_box_for(user):
    """The reader's own size setting, not the build owner's."""
    percent = 100
    if user is not None and not user.is_anonymous:
        percent = getattr(getattr(user, 'useralias', None), 'preview_size', 100)
    return preview_box(percent)


def art_of(skin, game_version, stamps=None):
    """The drawing a version has for a skin number, the Dofus 3 one when it has none."""
    family = OWN_ART_OF.get(game_version)
    own = '%s-%s' % (family, skin)
    return own if family and has_skin(own, stamps) else skin


def own_look(breed, gender, game_version, stamps=None):
    """The class as the version's own game draws it, or None when its art is not here."""
    family = OWN_ART_OF.get(game_version)
    entry = _breed_looks(family).get('%d-%d' % (breed, gender)) if family else None
    if entry is None:
        return None
    body, head = ('%s-%s' % (family, entry[part]) for part in ('body', 'head'))
    if not (has_pose(body, stamps) and has_skin(body, stamps) and has_skin(head, stamps)):
        return None
    # The Touch client has no table of places and no part for one class.
    return {'bones': body, 'body': body, 'head': head, 'stance': None, 'family': family,
            'fits': main_game(game_version) == 'dofus2',
            'scale': round(int(entry['scale']) / DOFUS_2_REFERENCE_SCALE, 3)}


_looks = {}
NODE_OF_DOFUS_2 = re.compile(r'(Aile[DG]|Bandeau|Bouclier|Cape(Bas)?|Chapeau|MasqueB?'
                             r'|Natte(B|_Basse)?)_')
_covers = None
_mount_looks = {}


def mount_look(item_id, game_version='dofus3'):
    """Skeleton, colours and scale, or None: not every variant is listed."""
    looks = _mount_looks.get(game_version)
    if looks is None:
        from fashionistapulp.fashionista_config import get_items_db_path
        looks = {}
        conn = sqlite3.connect(get_items_db_path(game_version))
        try:
            for row in conn.execute(
                    'SELECT item, bone, colors, scale FROM mount_looks'):
                looks[row[0]] = {'bone': row[1],
                                 'colors': [c for c in row[2].split(',') if c],
                                 'scale': row[3],
                                 'slot': RIDER_SLOT}
        except sqlite3.OperationalError:
            looks = {}
        finally:
            conn.close()
        _mount_looks[game_version] = looks
    return looks.get(item_id)


def _breed_looks(family=None):
    if family not in _looks:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'data', LOOKS_OF[family])
        with open(path, encoding='utf-8') as fh:
            _looks[family] = json.load(fh)
    return _looks[family]


def covered_nodes(skins, breed, gender):
    """The nodes the worn pieces hide on this class, hair under a hat for one.

    A number names the same piece in Dofus 2 and Dofus 3. The Dofus 2 file says what it
    hides, except for the hair that only the heads of Dofus 3 keep apart.
    """
    global _covers
    if _covers is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            'data', 'gear_covers.json')
        with open(path, encoding='utf-8') as fh:
            _covers = json.load(fh)
    out = set()
    for skin in skins:
        number = str(skin).removeprefix('dofus2-')
        rows = _covers['skins'].get(number)
        if rows:
            covers = _covers['covers'][rows.get('%d-%d' % (breed, gender), rows[''])]
            out.update(family + direction for family, directions in covers.items()
                       for direction in directions
                       if number == str(skin) or not NODE_OF_DOFUS_2.match(family))
    return sorted(out)


def preview_is_on():
    """The one switch for the drawn character. Off ships the class avatar."""
    from django.conf import settings
    return bool(getattr(settings, 'CHARACTER_PREVIEW', False))


def get_character_look(char, solution, game_version='dofus3'):
    """None if the preview is off, the version has no art, or the class is
    unknown."""
    if not preview_is_on():
        return None
    if game_version not in VERSIONS_WITH_ART:
        return None
    breed = CLASS_TO_BREED.get(char.char_class)
    if breed is None:
        return None
    try:
        stamps = {}
        look = _drawn_look(char, solution, game_version, breed, stamps)
        if look:
            look['files'] = look_files(look, stamps)
        return look
    except (OSError, ValueError, TypeError, LookupError, AttributeError, sqlite3.Error):
        return None


def _drawn_look(char, solution, game_version, breed, stamps):
    gender = getattr(char, 'gender', 0) or 0
    entry = _breed_looks().get('%d-%d' % (breed, gender))
    if entry is None:
        return None

    hidden = parse_hidden(getattr(char, 'hidden_parts', ''))
    look = {'bones': player_bones(breed), 'body': entry['body'],
            'stance': stance_art(breed) if has_skin(stance_art(breed), stamps) else None,
            'head': entry['head'],
            'scale': round(int(entry['scale']) / REFERENCE_SCALE, 3), 'family': None,
            'gender': gender, 'hidden': hidden, 'gear': {}, 'covered': [],
            'mount': None, 'undrawn': []}
    model_result = getattr(solution, 'model_result', solution)
    items = getattr(model_result, 'item_list', None) or ()

    if MOUNT_SLOT not in hidden:
        for result_item in items:
            if result_item.slot != 'pet' or not getattr(result_item, 'item_added', False):
                continue
            mount = mount_look(result_item.id, game_version)
            # No legs on the rider, so only switch when the mount can be drawn.
            if (mount and has_bone(mount['bone'], stamps, mount=True)
                    and has_bone(RIDER_BONES, stamps)):
                look['standing'] = {'bones': look['bones'], 'stance': look['stance']}
                look['mount'] = mount
                look['bones'], look['stance'] = RIDER_BONES, None
            break

    # The rider and the mount are Dofus 3's.
    if not look['mount']:
        look.update(own_look(breed, gender, game_version, stamps) or {})
    look['colors'] = colors_as_rgb(getattr(char, 'colors', ''),
                                   breed_colors(breed, gender, look['family']))
    if not items:
        return look

    structure = get_structure(game_version)
    for result_item in items:
        node = SLOT_TO_NODE.get(result_item.slot)
        if node is None or result_item.slot in hidden:
            continue
        if not getattr(result_item, 'item_added', False):
            continue
        item = structure.get_item_by_id(result_item.id)
        skin = getattr(item, 'skin', None) if item else None
        if skin:
            look['gear'][node] = art_of(skin, game_version, stamps)
        elif result_item.slot not in UNDRAWN_SLOTS:
            # Many hats and capes have no skin: the matcher cannot tell their
            # two best candidates apart.
            look['undrawn'].append(result_item.slot)
    # The body of Dofus 2 is hidden by what its pieces draw, the lists are for Dofus 3's.
    listed = [skin for skin in look['gear'].values() if not look['family'] or str(skin).isdigit()]
    covers = {str(skin): covered_nodes([skin], breed, gender) for skin in listed}
    look['covers'] = covers
    look['covered'] = sorted({node for nodes in covers.values() for node in nodes})
    return look
