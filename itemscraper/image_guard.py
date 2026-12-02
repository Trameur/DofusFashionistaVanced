# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Writes that never replace a stored image with a smaller one.

An import writes a new file, or a file as large as the stored one or larger.
A smaller one is skipped and reported: printed, and appended to the file named
by SKIPPED_FILE_ENV so that update_all.py lists it in its RECAP.
"""
import io
import os
import shutil
from pathlib import Path

from PIL import Image

SKIPPED_FILE_ENV = 'UPDATE_SKIPPED_IMAGES_FILE'
LINE_PREFIX = 'Kept the larger image: '


def size_of(source):
    """(width, height) of a path or of encoded bytes, None when unreadable."""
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
    """False, after reporting it, when new_size is smaller than the image stored at path."""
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
    Path(path).write_bytes(data)
    return True


def save(picture, path, *args, **options):
    """picture.save(path, ...) for a Pillow image, unless it would shrink the stored file."""
    if not allowed(path, picture.size):
        return False
    picture.save(path, *args, **options)
    return True


def copy(source, destination):
    if not allowed(destination, size_of(source)):
        return False
    shutil.copy2(source, destination)
    return True
