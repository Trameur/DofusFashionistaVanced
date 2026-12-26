# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Keep stored images from shrinking during imports."""
import io
import os
import shutil
from pathlib import Path

from PIL import Image

# update_all.py uses this file and line prefix for its recap.
SKIPPED_FILE_ENV = 'UPDATE_SKIPPED_IMAGES_FILE'
LINE_PREFIX = 'Kept the larger image: '


def size_of(source):
    """Return (width, height) in pixels, or None for unreadable images."""
    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)
    try:
        with Image.open(source) as picture:
            return picture.size
    except (OSError, ValueError):
        return None


def report_line(path, old, new):
    return '%s%s (stored %dx%d, update %dx%d)' % (LINE_PREFIX, Path(path).as_posix(), *old, *new)


def allowed(path, new_size):
    """Report and reject an update if either stored dimension would shrink."""
    if new_size is None or not os.path.isfile(path):
        return True
    old = size_of(path)
    if old is None or (new_size[0] >= old[0] and new_size[1] >= old[1]):
        return True
    line = report_line(path, old, new_size)
    print(line, flush=True)
    target = os.environ.get(SKIPPED_FILE_ENV)
    if target:
        with open(target, 'a', encoding='utf-8', newline='\n') as handle:
            handle.write(line + '\n')
    return False


def write_bytes(path, data):
    if not allowed(path, size_of(data)):
        return False
    partial = '%s.part' % path
    Path(partial).write_bytes(data)
    os.replace(partial, path)
    return True


def save(picture, path, *args, **options):
    if not allowed(path, picture.size):
        return False
    picture.save(path, *args, **options)
    return True


def copy(source, destination):
    if not allowed(destination, size_of(source)):
        return False
    shutil.copy2(source, destination)
    return True
