# -*- coding: utf-8 -*-
"""Serve character preview art, baked from CHARACTER_BUNDLE_DIR into CHARACTER_CACHE_DIR."""
import hashlib
import json
import math
import os
import re
import struct
import threading
import warnings
from functools import lru_cache
from urllib.parse import quote

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse

ORIENTATIONS = ('0', '1', '2', '5', '6')
PIXELS_PER_UNIT = 4.0
# The skeletons draw in units six times smaller than the bodies.
STANCE_PIXELS_PER_UNIT = 1.0
PAD = 2
SAMPLES = 3

# The standing idle, its name carrying the breed number. The same skeletons also
# carry AnimStatiqueExploRetro (older stance) and AnimStatiqueCombat (fists up,
# two orientations). Riders and mounts spell the idle AnimStatique_<orientation>.
ANIMATIONS = (re.compile(r'^AnimStatiqueExploNewAge\d*_(\d)$'),
              re.compile(r'^AnimStatique_(\d)$'),
              re.compile(r'^AnimStatiqueExplo0_(\d)$'))
# Bellaphone's own skeleton only fights: it stands in the animation all classes share.
CLASS_BONES = re.compile(r'^1-\d+-static$')
SHARED_BONES = '1-static'

# Flag bitfield. Bit 4 marks a record, bit 5 says its node index is real, bit 0
# that a symbol id follows, bit 2 that four bytes of colour sit before the
# matrix. So a record is 36 or 40 bytes, and the ones without bit 5 are drawings
# of the bone itself.
FLAG_RECORD = 0x10
FLAG_NODE = 0x20
FLAG_SYMBOL = 0x01
FLAG_COLOUR = 0x04
FLAG_BITS = 0x3F
FLAG_ADDED_COLOUR = 0x08
FLAG_MASK = 0x40
HEADER = 12
# A pose keeps one frame in two, fifteen a second.
FRAME_STEP = 2

PLAIN = (127,) * 4, (0,) * 4

COLOUR_SLOT = re.compile(r'^ColorGray_(\d+)_')

# The nodes one skin may draw inside another's part, a hat inside a head.
SHARED_NODE = re.compile(
    r'^(Aile[DG]|BandeauB?|Barbe|Bouclier|Cape(Bas)?|ChapeauB?|Custo|Frange'
    r'|MasqueB?|Natte(B|Haute|_Basse)?|Oreille(_[bdg])?|Patte(_[dg])?|Sac'
    r'|Tete(_OL)?|cheveux)_\d$')
# Drawn by the part that holds them, never on their own.
INNER_PIECE = re.compile(r'^(ColorGray_\d+_|visage_|(cheveux)?Crane_)')

_lock = threading.Lock()
_unity_ready = False


def _unity():
    """Ankama blanks the Unity version in the header, so set it ourselves."""
    global _unity_ready
    import UnityPy
    if not _unity_ready:
        UnityPy.config.FALLBACK_UNITY_VERSION = '2022.3.0f1'
        try:
            from UnityPy.exceptions import UnityVersionFallbackWarning
            warnings.simplefilter('ignore', UnityVersionFallbackWarning)
        except ImportError:
            warnings.filterwarnings('ignore', message='No valid Unity version found')
        _unity_ready = True
    return UnityPy


def bundle_dir():
    return getattr(settings, 'CHARACTER_BUNDLE_DIR', None)


def cache_dir():
    return getattr(settings, 'CHARACTER_CACHE_DIR',
                   os.path.join(settings.BASE_DIR, 'character_cache'))


class Skin(object):

    def __init__(self, path):
        env = _unity().load(path)
        self.textures = []
        tree = None
        for obj in env.objects:
            if obj.type.name == 'Texture2D':
                self.textures.append(obj.read().image.convert('RGBA'))
            elif obj.type.name == 'MonoBehaviour':
                candidate = obj.read_typetree()
                if candidate.get('vertices'):
                    tree = candidate
        if tree is None:
            raise ValueError('%s has no mesh' % path)
        self.parts = dict(zip(tree['m_keys'], tree['m_values']))
        self.triangles = tree['triangles']
        self.vertices = tree['vertices']
        self.symbols = tree['referencedSymbols']
        self.emptied = tree['emptyCustomisations']

    def drawn_names(self):
        """The parts something asks for by name."""
        inner = {self.symbols[entry['symbolId']] for part in self.parts.values()
                 for entry in part['DisplayListEntry'] if entry['symbolId'] != -1}
        return [name for name in self.parts
                if name not in inner or not INNER_PIECE.match(name)]

    def paint_list(self, name):
        """What the part paints, in order: (colour slot, triangles) or
        (node, matrix) where another skin may draw instead."""
        part, out = self.parts[name], []
        chunks, after = iter(part['skinChunks']), 0
        for at, entry in enumerate(part['DisplayListEntry']):
            if entry['symbolId'] == -1:
                chunk = next(chunks)
                if at < after:
                    continue
                for slot, face in self.coloured_faces(chunk):
                    if not out or out[-1][0] != slot:
                        out.append((slot, []))
                    out[-1][1].append(face)
            elif at >= after and SHARED_NODE.match(self.symbols[entry['symbolId']]):
                after = at + 1 + entry['entries']
                place = entry['transform']
                out.append((self.symbols[entry['symbolId']],
                            [round(value, 4) for value in (
                                place['rX'], -place['rY'], place['tX'],
                                -place['uX'], place['uY'], -place['tY'])]))
        return out

    def coloured_faces(self, chunk):
        """A vertex keeps the number of its colour in z, 0 for none."""
        first, start = chunk['startVertexIndex'], chunk['startIndexIndex']
        corners = self.triangles[start:start + chunk['indexCount']]
        for at in range(0, len(corners), 3):
            vertices = [self.vertices[first + corner] for corner in corners[at:at + 3]]
            yield int(vertices[0]['pos']['z']), (vertices, chunk['textureIndex'])

    def geometry(self, name):
        import numpy as np
        pos, uv, faces = [], [], []
        for chunk in self.parts[name]['skinChunks']:
            base = len(pos)
            start = chunk['startVertexIndex']
            for vertex in self.vertices[start:start + chunk['vertexCount']]:
                pos.append((vertex['pos']['x'], vertex['pos']['y']))
                uv.append((vertex['uv']['x'], vertex['uv']['y']))
            idx = self.triangles[chunk['startIndexIndex']:
                                 chunk['startIndexIndex'] + chunk['indexCount']]
            for i in range(0, len(idx), 3):
                faces.append((base + idx[i], base + idx[i + 1], base + idx[i + 2],
                              chunk['textureIndex']))
        return np.array(pos, dtype=np.float64), np.array(uv, dtype=np.float64), faces


def bake_part(skin, name):
    import numpy as np
    from PIL import Image
    pos, uv, faces = skin.geometry(name)
    if not len(pos):
        return None, None
    min_x, min_y = pos.min(axis=0)
    max_x, max_y = pos.max(axis=0)
    width = int(np.ceil((max_x - min_x) * PIXELS_PER_UNIT)) + PAD * 2
    height = int(np.ceil((max_y - min_y) * PIXELS_PER_UNIT)) + PAD * 2
    if width <= 0 or height <= 0:
        return None, None

    screen = np.empty_like(pos)
    screen[:, 0] = (pos[:, 0] - min_x) * PIXELS_PER_UNIT + PAD
    screen[:, 1] = (max_y - pos[:, 1]) * PIXELS_PER_UNIT + PAD
    out = np.zeros((height, width, 4), dtype=np.uint8)

    for a, b, c, tex_index in faces:
        tri = screen[[a, b, c]]
        uvs = uv[[a, b, c]]
        texture = skin.textures[tex_index] if tex_index < len(skin.textures) else skin.textures[0]
        tex = np.asarray(texture)
        th, tw = tex.shape[0], tex.shape[1]

        lo_x = max(int(np.floor(tri[:, 0].min())), 0)
        hi_x = min(int(np.ceil(tri[:, 0].max())) + 1, width)
        lo_y = max(int(np.floor(tri[:, 1].min())), 0)
        hi_y = min(int(np.ceil(tri[:, 1].max())) + 1, height)
        if lo_x >= hi_x or lo_y >= hi_y:
            continue

        gx, gy = np.meshgrid(np.arange(lo_x, hi_x) + 0.5, np.arange(lo_y, hi_y) + 0.5)
        x1, y1 = tri[0]
        x2, y2 = tri[1]
        x3, y3 = tri[2]
        det = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if abs(det) < 1e-9:
            continue
        l1 = ((y2 - y3) * (gx - x3) + (x3 - x2) * (gy - y3)) / det
        l2 = ((y3 - y1) * (gx - x3) + (x1 - x3) * (gy - y3)) / det
        l3 = 1.0 - l1 - l2
        inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
        if not inside.any():
            continue
        u = l1 * uvs[0, 0] + l2 * uvs[1, 0] + l3 * uvs[2, 0]
        v = l1 * uvs[0, 1] + l2 * uvs[1, 1] + l3 * uvs[2, 1]
        px = np.clip((u * tw).astype(np.int64), 0, tw - 1)
        py = np.clip(((1.0 - v) * th).astype(np.int64), 0, th - 1)
        sample = tex[py, px]
        region = out[lo_y:hi_y, lo_x:hi_x]
        mask = inside & (sample[..., 3] > 0)
        region[mask] = sample[mask]

    bounds = {'x': float(min_x), 'y': float(max_y), 'w': width, 'h': height,
              'ppu': PIXELS_PER_UNIT}
    return Image.fromarray(out, 'RGBA'), bounds


def _premultiplied(texture):
    import numpy as np
    pixels = np.asarray(texture, dtype=np.float32) / 255.0
    return np.concatenate([pixels[..., :3] * pixels[..., 3:], pixels[..., 3:]], axis=2)


def _texels(texture, u, v):
    """Bilinear."""
    import numpy as np
    height, width = texture.shape[:2]
    x, y = np.clip(u * width - 0.5, 0, width - 1), np.clip(v * height - 0.5, 0, height - 1)
    left, top = x.astype(np.int64), y.astype(np.int64)
    right, bottom = np.minimum(left + 1, width - 1), np.minimum(top + 1, height - 1)
    across, down = (x - left)[:, None], (y - top)[:, None]
    return ((texture[top, left] * (1 - across) + texture[top, right] * across) * (1 - down)
            + (texture[bottom, left] * (1 - across) + texture[bottom, right] * across) * down)


def bake_layer(faces, textures, ppu=PIXELS_PER_UNIT):
    """One picture of a run of triangles, painted in their order."""
    import numpy as np
    from PIL import Image
    corners = np.array([[(vertex['pos']['x'], vertex['pos']['y'],
                          vertex['uv']['x'], vertex['uv']['y']) for vertex in vertices]
                        for vertices, _texture in faces], dtype=np.float64)
    left, bottom = corners[..., :2].min(axis=(0, 1))
    right, top = corners[..., :2].max(axis=(0, 1))
    width = int(np.ceil((right - left) * ppu)) + PAD * 2
    height = int(np.ceil((top - bottom) * ppu)) + PAD * 2
    out = np.zeros((height * SAMPLES, width * SAMPLES, 4), dtype=np.float32)
    points = np.stack([(corners[..., 0] - left) * ppu + PAD,
                       (top - corners[..., 1]) * ppu + PAD], axis=2) * SAMPLES
    for tri, uvs, (_vertices, texture) in zip(points, corners[..., 2:], faces):
        (x1, y1), (x2, y2), (x3, y3) = tri
        det = (y2 - y3) * (x1 - x3) + (x3 - x2) * (y1 - y3)
        if abs(det) < 1e-9:
            continue
        lo_x, lo_y = np.floor(tri.min(axis=0)).astype(int)
        hi_x, hi_y = np.ceil(tri.max(axis=0)).astype(int)
        ys, xs = np.mgrid[lo_y:hi_y, lo_x:hi_x]
        gx, gy = xs.ravel() + 0.5, ys.ravel() + 0.5
        l1 = ((y2 - y3) * (gx - x3) + (x3 - x2) * (gy - y3)) / det
        l2 = ((y3 - y1) * (gx - x3) + (x1 - x3) * (gy - y3)) / det
        weights = np.stack([l1, l2, 1.0 - l1 - l2], axis=1)
        inside = (weights >= -1e-6).all(axis=1)
        if not inside.any():
            continue
        place = weights[inside] @ uvs
        colour = _texels(textures[texture], place[:, 0], 1.0 - place[:, 1])
        spot = ys.ravel()[inside], xs.ravel()[inside]
        out[spot] = colour + out[spot] * (1.0 - colour[:, 3:])
    small = out.reshape(height, SAMPLES, width, SAMPLES, 4).mean(axis=(1, 3))
    alpha = small[..., 3:]
    straight = np.divide(small[..., :3], alpha, out=np.zeros_like(small[..., :3]),
                         where=alpha > 0)
    pixels = np.concatenate([straight, alpha], axis=2)
    image = Image.fromarray(np.rint(np.clip(pixels, 0, 1) * 255).astype(np.uint8), 'RGBA')
    return image, {'x': round(float(left), 4), 'y': round(float(top), 4),
                   'w': width, 'h': height, 'ppu': ppu}


def bake_skin(skin, names=None, ppu=PIXELS_PER_UNIT):
    """The pictures of a skin by (part, layer) and, per part, its layers in
    paint order: a picture with its colour slot, or a shared node with its place."""
    textures = [_premultiplied(texture) for texture in skin.textures]
    images, manifest = {}, {}
    for name in skin.drawn_names() if names is None else names:
        layers = []
        for what, content in skin.paint_list(name):
            if isinstance(what, str):
                layers.append({'node': what, 'm': content})
                continue
            image, bounds = bake_layer(content, textures, ppu)
            if not image.getbbox():
                continue
            if what:
                bounds['slot'] = what
            images[name, len(layers)] = image
            layers.append(bounds)
        manifest[name] = layers
    for name in skin.emptied:
        manifest[name] = []
        images = {key: image for key, image in images.items() if key[0] != name}
    return images, manifest


class _Geometry(object):
    """One mesh of a bundle, in the shape bake_part reads."""

    def __init__(self, tree, textures):
        self.parts = {}
        self.triangles = tree['triangles']
        self.vertices = tree['vertices']
        self.textures = textures

    geometry = Skin.geometry


def _recoloured(times, plus):
    """What a row adds to its matrix: nothing, its alpha, or its alpha, three
    factors and four additions. 127 is one."""
    if times[:3] + plus == PLAIN[0][:3] + PLAIN[1]:
        return () if times[3] == 127 else times[3:]
    return times[3:] + times[:3] + plus


def _animations(tree, env):
    """The bytes of each animation, held in the bone or in a text file beside it."""
    files = {obj.path_id: obj for obj in env.objects}
    out = {}
    for animation in tree['animations']:
        raw = animation.get('dataBytes')
        if not raw:
            raw = files[animation['data']['m_PathID']].read().m_Script
            if isinstance(raw, str):
                raw = raw.encode('utf-8', 'surrogateescape')
        out[animation['name']] = bytes(bytearray(raw))
    return out


class Bone(object):

    def __init__(self, path):
        env = _unity().load(path)
        for obj in env.objects:
            if obj.type.name != 'MonoBehaviour':
                continue
            tree = obj.read_typetree()
            if 'exposedNodeNames' not in tree:
                continue
            self.node_names = tree['exposedNodeNames']
            self.drawings = [drawing['part']['name'] for drawing in tree['graphics']]
            self.frame_rate = tree['defaultFrameRate']
            self.animations = _animations(tree, env)
            return
        raise ValueError('%s is not a bone' % path)

    def _offsets(self, animation):
        """The block offsets. The header counts the table first and the frames
        last, and the two differ: reading `frames` entries walks past the table."""
        raw = self.animations[animation]
        table, _records, _unused, frames = struct.unpack_from('<4H', raw, 0)
        table = min(table, max(0, (len(raw) - 8) // 4))
        offsets = list(struct.unpack_from('<%dI' % table, raw, 8)) if table else []
        offsets = [o for o in offsets if o <= len(raw)]
        return raw, offsets, min(frames, len(offsets))

    def _bounds(self, animation, index):
        raw, offsets, usable = self._offsets(animation)
        if not usable:
            return raw, len(raw), len(raw)
        index = min(index, usable - 1)
        end = offsets[index + 1] if index + 1 < usable else len(raw)
        return raw, offsets[index], end

    def frames(self, animation):
        """Every frame as (node or drawing or None, rows it covers, place),
        in paint order. The place is a matrix, then what `_recoloured` tells.
        A record holds only what changed in its slot since the frame before."""
        raw = self.animations[animation]
        count, slots, labels = struct.unpack_from('<3H', raw, 0)
        at = 8
        for _ in range(labels):
            at += 3 + raw[at + 2]
            at += at % 2
        at += -at % 4 + 4 * count
        held, out = {}, []
        for _ in range(count):
            frame = []
            for _ in range(slots):
                slot, flag = struct.unpack_from('<hB', raw, at)
                at += 4
                row = held.setdefault(slot, [None, 0, None, *PLAIN])
                if flag & (FLAG_SYMBOL | FLAG_NODE):
                    drawing, node, row[1] = struct.unpack_from('<3h', raw, at)
                    row[0] = (self.node_names[node] if node >= 0
                              else self.drawings[drawing] if drawing >= 0 else None)
                    at += 8
                for bit, kept in ((FLAG_COLOUR, 3), (FLAG_ADDED_COLOUR, 4)):
                    if flag & bit:
                        row[kept] = struct.unpack_from('<4b', raw, at)
                        at += 4
                if flag & FLAG_RECORD:
                    row[2] = struct.unpack_from('<6f', raw, at)
                    at += 24
                at += 4 * bool(flag & FLAG_MASK)
                frame.append((row[0], row[1], row[2] and row[2] + _recoloured(*row[3:])))
            out.append(frame)
        return out


class Mount(Bone):
    """A mount keeps its own art in its bone bundle.

    Its records carry no node name: the symbol is the index into the bundle's
    `graphics` table, which also names the mesh to index into.
    """

    def __init__(self, path):
        env = _unity().load(path)
        textures, meshes, tree = [], {}, None
        for obj in env.objects:
            if obj.type.name == 'Texture2D':
                textures.append(obj.read().image.convert('RGBA'))
            elif obj.type.name == 'MonoBehaviour':
                candidate = obj.read_typetree()
                if 'exposedNodeNames' in candidate:
                    tree = candidate
                elif candidate.get('vertices'):
                    meshes[obj.path_id] = candidate
        if tree is None:
            raise ValueError('%s is not a bone' % path)
        self.node_names = tree['exposedNodeNames']
        self.frame_rate = tree['defaultFrameRate']
        self.animations = _animations(tree, env)
        self.graphics = tree.get('graphics') or []
        self._holders = {path_id: _Geometry(mesh, textures)
                         for path_id, mesh in meshes.items()}

    def part(self, index):
        """The geometry holder and part name behind a graphics index, or None."""
        if index is None or not 0 <= index < len(self.graphics):
            return None
        entry = self.graphics[index]
        holder = self._holders.get(entry['asset']['m_PathID'])
        if holder is None:
            return None
        part = entry['part']
        holder.parts[part['name']] = part
        return holder, part['name']

    def key_frame(self, animation):
        """The mount's pieces in paint order.

        Only a record with the symbol bit carries art; one without it names the
        pieces that follow, which is where their colour slot comes from.
        """
        raw, start, end = self._bounds(animation, 0)
        out, pos, named = [], start, ''
        while pos + HEADER <= end:
            _order, flag, symbol, node = struct.unpack_from('<4H', raw, pos)
            if not flag & FLAG_RECORD or flag & ~FLAG_BITS:
                return out
            head = HEADER + (4 if flag & FLAG_COLOUR else 0)
            if pos + head + 24 > end:
                return out
            name = (self.node_names[node]
                    if flag & FLAG_NODE and node < len(self.node_names) else '')
            matrix = [round(x, 4) for x in struct.unpack_from('<6f', raw, pos + head)]
            if name.startswith('carried_'):
                out.append({'rider': name, 'm': matrix})
            elif not flag & FLAG_SYMBOL:
                named = name
            elif 0 <= symbol < len(self.graphics):
                row = {'part': symbol, 'm': matrix}
                tint = COLOUR_SLOT.match(name or named)
                if tint:
                    row['slot'] = int(tint.group(1))
                out.append(row)
            pos += head + 24
        return out


# A bone or skin id as it may appear in a file name. Ascii only: \w matches
# letters no filesystem should have to reason about.
SAFE_ID = re.compile(r'\A[A-Za-z0-9_-]{1,64}\Z')
STANCE = re.compile(r'\Astance-([0-9]{1,2})\Z')
OWN_ART = re.compile(r'\A[a-z0-9]{1,16}-[0-9]{1,9}\Z')


class UnsafeAssetId(ValueError):
    """An id that has no business being part of a path."""


def _safe_id(value):
    """The id, once proven to be a single harmless path component. These ids
    all reach here from a url."""
    token = str(value)
    if not SAFE_ID.match(token):
        raise UnsafeAssetId(token)
    return token


def _under(root, *parts):
    """A path built under root, normalized, and proven to still start there."""
    base = os.path.realpath(root)
    path = os.path.normpath(os.path.join(base, *parts))
    if not path.startswith(base + os.sep):
        raise UnsafeAssetId(os.path.join(*parts))
    return path


def _in_cache(*parts):
    return _under(cache_dir(), *parts)


def _bundle(name):
    """The bundle a name would be baked from, None when there is no set."""
    source = bundle_dir()
    return _under(source, name) if source else None


def _mount_cache(bone_id):
    return _in_cache('mounts', _safe_id(bone_id))


def _mount_manifest(bone_id):
    return _in_cache('mounts', _safe_id(bone_id),
                     'mount-v%d.json' % MOUNT_FORMAT)


def _bone_bundle(bone_id):
    return _bundle('bones_assets_bone_%s.bundle' % _safe_id(bone_id))


def _stamp(path, stamps=None):
    if stamps is not None and path in stamps:
        return stamps[path]
    try:
        info = os.stat(path)
        stamp = '%x.%x' % (info.st_size, info.st_mtime_ns)
    except OSError:
        stamp = ''
    if stamps is not None:
        stamps[path] = stamp
    return stamp


def has_bone(bone_id, stamps=None, mount=False):
    """Drawable: already baked, or a bundle to bake from."""
    try:
        bone_id = _safe_id(bone_id)
    except UnsafeAssetId:
        return False
    paths = (_mount_manifest, _pose_path) if mount else (_pose_path, _mount_manifest)
    if any(_stamp(path(bone_id), stamps) for path in paths):
        return True
    bundle = _bone_bundle(bone_id)
    return bool(bundle) and os.path.exists(bundle)


def _read_manifest(path):
    """None for a file an unfinished copy of the cache cut short."""
    try:
        with open(path, encoding='utf-8') as fh:
            data = json.load(fh)
            return data if isinstance(data, dict) and data else None
    except (OSError, ValueError):
        return None


def ensure_mount(bone_id):
    """Bake a mount's pieces and its standing pose. None if there is no bundle."""
    try:
        bone_id = _safe_id(bone_id)
    except UnsafeAssetId:
        return None
    if not bone_id.isdigit():
        return None
    target = _mount_cache(bone_id)
    manifest_path = _mount_manifest(bone_id)
    if os.path.exists(manifest_path):
        return _read_manifest(manifest_path)
    bundle = _bone_bundle(bone_id)
    if not bundle or not os.path.exists(bundle):
        return None
    with _lock:
        if os.path.exists(manifest_path):
            return _read_manifest(manifest_path)
        os.makedirs(target, exist_ok=True)
        mount = Mount(bundle)
        manifest = {'parts': {}, 'orientations': {}}
        for orientation in ORIENTATIONS:
            animation = 'AnimStatique_%s' % orientation
            if animation not in mount.animations:
                continue
            frame = mount.key_frame(animation)
            manifest['orientations'][orientation] = frame
            for row in frame:
                index = row.get('part')
                if index is None or str(index) in manifest['parts']:
                    continue
                resolved = mount.part(index)
                if resolved is None:
                    continue
                holder, name = resolved
                image, bounds = bake_part(holder, name)
                if image is None or not image.getbbox():
                    continue
                image.save(os.path.join(target, '%d.png' % index))
                manifest['parts'][str(index)] = bounds
        manifest['orientations'] = {
            orientation: [row for row in frame
                          if 'rider' in row or str(row['part']) in manifest['parts']]
            for orientation, frame in manifest['orientations'].items()}
        with open(manifest_path, 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh)
        return manifest


def _skin_token(skin_id):
    """A Dofus 3 skin number, or the name of the art one version draws itself."""
    if OWN_ART.match(str(skin_id)):
        return skin_id
    return _safe_id(int(skin_id))


def _skin_cache(skin_id):
    return _in_cache('parts', _safe_id(skin_id))


def pack_atlas(pieces, gap=1):
    """Lay the baked pieces out in rows, tallest first, on one square-ish sheet.

    Returns (atlas image, {name: (x, y)}).
    """
    from PIL import Image
    order = sorted(pieces, key=lambda name: -pieces[name].height)
    total = sum(pieces[name].width * pieces[name].height for name in order)
    width = max(int(math.sqrt(total) * 1.3), max(
        (pieces[name].width for name in order), default=1)) + gap
    places = {}
    x = y = row_height = 0
    for name in order:
        piece = pieces[name]
        if x and x + piece.width > width:
            x, y, row_height = 0, y + row_height + gap, 0
        places[name] = (x, y)
        x += piece.width + gap
        row_height = max(row_height, piece.height)
    height = y + row_height
    atlas = Image.new('RGBA', (max(width, 1), max(height, 1)), (0, 0, 0, 0))
    for name, spot in places.items():
        atlas.paste(pieces[name], spot)
    return atlas, places


def _manifest_path(skin_id):
    return _in_cache('parts', _safe_id(skin_id),
                     'parts-v%d.json' % SKIN_FORMAT)


def _draws_skin(manifest):
    return any(isinstance(layer, dict) and layer.get('w') and layer.get('h')
               for name, layers in (manifest or {}).items() if name != 'fits'
               for layer in (layers if isinstance(layers, list) else [layers]))


@lru_cache(maxsize=512)
def _valid_manifest(path, stamp, draws):
    return draws(_read_manifest(path))


@lru_cache(maxsize=512)
def _valid_texture(path, stamp):
    return _texture_ok(path)


def has_skin(skin_id, stamps=None):
    """Already baked."""
    try:
        skin = _skin_token(skin_id)
        path = _manifest_path(skin)
        stamp = _stamp(path, stamps)
        if not stamp or not _valid_manifest(path, stamp, _draws_skin):
            return False
        atlas = os.path.join(os.path.dirname(path), ATLAS_NAME)
        stamp = _stamp(atlas, stamps)
        return bool(stamp) and _valid_texture(atlas, stamp)
    except (TypeError, ValueError):
        return False


def standing(bone):
    """The frames of the standing animation by orientation."""
    for pattern in ANIMATIONS:
        found = {match.group(1): bone.frames(match.group(0))[::FRAME_STEP]
                 for match in map(pattern.match, sorted(bone.animations))
                 if match and match.group(1) in ORIENTATIONS}
        if found:
            return found
    return {}


def stance_drawings(bundle):
    """What a class holds or leaves on the ground while it stands."""
    bone = Bone(bundle)
    return sorted({row[0] for frames in standing(bone).values() for frame in frames
                   for row in frame}.intersection(bone.drawings))


def ensure_skin(skin_id):
    """Bake once, then read from the cache. None if the bundle is missing."""
    try:
        skin_id = _skin_token(skin_id)
    except (TypeError, ValueError):
        return None
    target = _skin_cache(skin_id)
    manifest_path = _manifest_path(skin_id)
    if os.path.exists(manifest_path):
        return _read_manifest(manifest_path)
    stance = STANCE.match(str(skin_id))
    bundle = (_bone_bundle('1-%s-static' % stance.group(1)) if stance
              else _bundle('skin_%s.bundle' % skin_id))
    if not bundle or not os.path.exists(bundle):
        return None
    with _lock:
        if os.path.exists(manifest_path):
            return _read_manifest(manifest_path)
        names = stance_drawings(bundle) if stance else None
        if stance and not names:
            return None
        os.makedirs(target, exist_ok=True)
        images, manifest = (bake_skin(Skin(bundle), names, STANCE_PIXELS_PER_UNIT)
                            if stance else bake_skin(Skin(bundle)))
        atlas, places = pack_atlas(images)
        atlas.save(os.path.join(target, ATLAS_NAME), lossless=True, method=4)
        for (part, layer), (x, y) in places.items():
            manifest[part][layer]['sx'] = x
            manifest[part][layer]['sy'] = y
        with open(manifest_path, 'w', encoding='utf-8') as fh:
            json.dump(manifest, fh)
        return manifest


# In the cache file name. Nothing expires it, so a decoder change needs a bump.
POSE_FORMAT = 6
MOUNT_FORMAT = 5
SKIN_FORMAT = 7
ATLAS_NAME = 'atlas.webp'

def _pose_path(bone_id):
    return _in_cache('poses', '%s-v%d.json' % (_safe_id(bone_id), POSE_FORMAT))


def pose_of(frames):
    """The nodes with how many of the next rows they cover, the matrices, and per
    frame the pairs (node, matrix) in paint order."""
    nodes, places, out = {}, {}, []
    for frame in frames:
        named = [bool(name and matrix) and not name.startswith('carried_')
                 for name, _under, matrix in frame]
        pairs = []
        for at, (name, under, matrix) in enumerate(frame):
            if named[at]:
                node = name, sum(named[at + 1:at + 1 + under])
                place = tuple(round(value, 4) for value in matrix)
                pairs += [nodes.setdefault(node, len(nodes)),
                          places.setdefault(place, len(places))]
        out.append(pairs)
    return {'nodes': list(nodes), 'places': list(places), 'frames': out}


def _draws_pose(data):
    directions = data.get('orientations') if isinstance(data, dict) else None
    if not isinstance(directions, dict) or not directions:
        return False
    return all(isinstance(pose, dict) and pose.get('nodes') and pose.get('places')
               and isinstance(pose.get('frames'), list) and pose['frames'] and all(pose['frames'])
               for pose in directions.values())


def has_pose(bone_id, stamps=None):
    path = _pose_path(bone_id)
    stamp = _stamp(path, stamps)
    return bool(stamp) and _valid_manifest(path, stamp, _draws_pose)


def ensure_pose(bone_id):
    try:
        bone_id = _safe_id(bone_id)
    except UnsafeAssetId:
        return None
    target = _in_cache('poses')
    path = _pose_path(bone_id)
    if os.path.exists(path):
        return path
    bundle = _bone_bundle(bone_id)
    if not bundle or not os.path.exists(bundle):
        return None
    with _lock:
        if os.path.exists(path):
            return path
        bone = Bone(bundle)
        stance = standing(bone)
        shared = _bone_bundle(SHARED_BONES)
        if not stance and CLASS_BONES.match(bone_id) and os.path.exists(shared):
            bone = Bone(shared)
            stance = standing(bone)
        if not stance:
            return None
        os.makedirs(target, exist_ok=True)
        poses = {'frameRate': bone.frame_rate / FRAME_STEP, 'orientations': {
            orientation: pose_of(frames) for orientation, frames in stance.items()}}
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(poses, fh, separators=(',', ':'))
        return path


FOREVER = 'public, max-age=31536000, immutable'


def asset_token():
    """Cache buster: the pieces are id-addressed and kept for a year."""
    from fashionista_version import FASHIONISTA_VERSION
    return '%s-%d-%d-%d' % (FASHIONISTA_VERSION, POSE_FORMAT, MOUNT_FORMAT,
                            SKIN_FORMAT)


def asset_formats():
    """The format numbers the cache file names carry, so the client can ask for
    a file nginx serves from disk."""
    return {'pose': POSE_FORMAT, 'mount': MOUNT_FORMAT, 'skin': SKIN_FORMAT}


def expected_skins():
    """Every skin the site can ask for: class bodies and heads, plus the skin of
    every item in the versions that have art."""
    from chardata.character_look import VERSIONS_WITH_ART, _breed_looks
    from fashionistapulp.structure import get_structure
    wanted = set()
    for entry in _breed_looks().values():
        wanted.update(str(entry[part]) for part in ('body', 'head')
                      if entry.get(part))
    for version in VERSIONS_WITH_ART:
        for item in get_structure(version).get_items_list():
            skin = getattr(item, 'skin', None)
            if skin:
                wanted.add(str(skin))
    return wanted


def cache_report():
    """What the preview would find on this machine. Production ships no bundles
    and bakes nothing, so a missing cache draws nothing and raises nothing."""
    root = os.path.join(cache_dir(), 'parts')
    baked = set()
    try:
        baked = {name for name in os.listdir(root) if has_skin(name)}
    except OSError:
        pass
    try:
        wanted = expected_skins()
    except Exception:
        return {'baked': len(baked), 'expected': None, 'missing': [], 'missing_total': None,
                'can_bake': bool(bundle_dir() and os.path.isdir(bundle_dir()))}
    missing = sorted(wanted - baked, key=lambda s: int(s) if s.isdigit() else 0)
    return {'baked': len(baked), 'expected': len(wanted),
            'missing': missing[:12], 'missing_total': len(missing),
            'can_bake': bool(bundle_dir() and os.path.isdir(bundle_dir()))}


def _texture_ok(path):
    try:
        with open(path, 'rb') as image:
            if path.endswith('.webp'):
                header = image.read(12)
                return (header[:4] == b'RIFF' and header[8:] == b'WEBP' and image.read(3) == b'VP8'
                        and image.seek(0, 2) == 8 + int.from_bytes(header[4:8], 'little'))
            if image.read(8) != b'\x89PNG\r\n\x1a\n':
                return False
            image.seek(-12, 2)
            return image.read() == b'\0\0\0\0IEND\xaeB\x60\x82'
    except OSError:
        return False


def _skin_files(skin, stamps=None):
    path = _manifest_path(skin)
    manifest = _stamp(path, stamps)
    atlas = _stamp(os.path.join(os.path.dirname(path), ATLAS_NAME), stamps)
    return manifest + '-' + atlas if manifest and atlas else ''


@lru_cache(maxsize=64)
def _mount_parts(path, stamp):
    parts = (_read_manifest(path) or {}).get('parts')
    return tuple(parts) if isinstance(parts, dict) else ()


def _mount_files(bone_id, stamps=None, parts=None):
    path = _mount_manifest(bone_id)
    stamp = _stamp(path, stamps)
    if not stamp:
        return ''
    if parts is None:
        parts = _mount_parts(path, stamp)
    if not parts:
        return ''
    folder = os.path.dirname(path)
    version = hashlib.blake2s(stamp.encode(), digest_size=12)
    for part in parts:
        if not part.isdigit():
            return ''
        texture = _stamp(os.path.join(folder, part + '.png'), stamps)
        if not texture:
            return ''
        version.update(('/%s:%s' % (part, texture)).encode())
    return version.hexdigest()


def _skins(look):
    parts = [look.get('stance'), look.get('body'), look.get('head')]
    parts.extend((look.get('gear') or {}).values())
    return dict.fromkeys(str(skin) for skin in parts if skin)


def look_files(look, stamps=None):
    files = {skin: _skin_files(skin, stamps) for skin in _skins(look)}
    if look.get('mount'):
        bone = str(look['mount']['bone'])
        files['mount-' + bone] = _mount_files(bone, stamps)
    for pose in (look, look.get('standing')):
        if pose:
            bones = pose['bones']
            files['pose-' + bones] = _stamp(_pose_path(bones), stamps)
    if look.get('standing', {}).get('stance'):
        stance = look['standing']['stance']
        files[stance] = _skin_files(stance, stamps)
    return files


def preload_links(look):
    """The urls the preview will ask for. They must match the names the client
    builds, or the browser fetches everything twice."""
    if not look:
        return []
    base = '/character'
    stamp = '?v=%s' % quote(asset_token(), safe="!'()*")

    def version(key):
        fingerprint = look.get('files', {}).get(key)
        return stamp + '&art=' + fingerprint if fingerprint else stamp

    bones = look['bones']
    out = [{'url': '%s/poses/%s-v%d.json%s'
                   % (base, bones, POSE_FORMAT, version('pose-' + bones)), 'kind': 'fetch'}]
    mount = look.get('mount')
    if mount:
        bone = str(mount['bone'])
        out.append({'url': '%s/mount/%s/mount-v%d.json%s'
                           % (base, bone, MOUNT_FORMAT, version('mount-' + bone)),
                    'kind': 'fetch'})
    for skin in _skins(look):
        out.append({'url': '%s/parts/%s/parts-v%d.json%s'
                           % (base, skin, SKIN_FORMAT, version(skin)), 'kind': 'fetch'})
        out.append({'url': '%s/parts/%s/%s%s'
                           % (base, skin, ATLAS_NAME, version(skin)), 'kind': 'image'})
    return out


def _versioned(request, fingerprint, response):
    wanted = request.GET.get('art')
    if wanted and wanted != fingerprint:
        response['Cache-Control'] = 'no-store'
    else:
        response['Cache-Control'] = FOREVER if wanted else 'no-cache'
    return response


def _same_format(fmt, current):
    """The format in the url names the file on disk; another one is a stale
    client asking for art this build cannot produce."""
    return fmt is None or fmt == str(current)


def parts_manifest_view(request, skin_id, fmt=None):
    if not _same_format(fmt, SKIN_FORMAT):
        raise Http404
    manifest = ensure_skin(skin_id)
    if not _draws_skin(manifest):
        raise Http404
    skin = _skin_token(skin_id)
    fingerprint = _skin_files(skin)
    if not fingerprint or not _texture_ok(os.path.join(_skin_cache(skin), ATLAS_NAME)):
        raise Http404
    return _versioned(request, fingerprint, JsonResponse(manifest))


def _served(path):
    """The file to hand back, once proven to sit inside the cache."""
    root = os.path.realpath(cache_dir())
    resolved = os.path.realpath(path)
    if not resolved.startswith(root + os.sep):
        raise Http404
    if not os.path.isfile(resolved):
        raise Http404
    return resolved


def _texture(request, path, content_type, fingerprint):
    path = _served(path)
    if not _texture_ok(path):
        raise Http404
    try:
        response = FileResponse(open(path, 'rb'), content_type=content_type)
        return _versioned(request, fingerprint, response)
    except OSError:
        raise Http404


def atlas_view(request, skin_id):
    if not _draws_skin(ensure_skin(skin_id)):
        raise Http404
    skin = _skin_token(skin_id)
    path = os.path.join(_skin_cache(skin), ATLAS_NAME)
    return _texture(request, path, 'image/webp', _skin_files(skin))


def mount_manifest_view(request, bone_id, fmt=None):
    if not _same_format(fmt, MOUNT_FORMAT):
        raise Http404
    manifest = ensure_mount(bone_id)
    parts = (manifest or {}).get('parts')
    if not isinstance(parts, dict) or not parts:
        raise Http404
    for part in parts:
        if not _texture_ok(_mount_part(bone_id, part)):
            raise Http404
    return _versioned(request, _mount_files(bone_id, parts=parts), JsonResponse(manifest))


def _mount_part(bone_id, part):
    if not str(part).isdigit():
        raise Http404
    return os.path.join(_mount_cache(bone_id), '%s.png' % part)


def mount_part_view(request, bone_id, part):
    manifest = ensure_mount(bone_id)
    parts = (manifest or {}).get('parts')
    if not isinstance(parts, dict) or part not in parts:
        raise Http404
    path = _mount_part(bone_id, part)
    return _texture(request, path, 'image/png', _mount_files(bone_id, parts=parts))


def pose_view(request, bone_id, fmt=None):
    if not _same_format(fmt, POSE_FORMAT):
        raise Http404
    path = ensure_pose(bone_id)
    if path is None:
        raise Http404
    try:
        with open(_served(path), 'rb') as pose:
            raw = pose.read()
        data = json.loads(raw)
    except (OSError, ValueError):
        raise Http404
    if not _draws_pose(data):
        raise Http404
    return _versioned(request, _stamp(path), HttpResponse(raw, content_type='application/json'))
