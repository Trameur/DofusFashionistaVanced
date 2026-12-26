#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sort raw datacenter tags by their numeric parts."""
import os


def version_key(tag):
    parts = []
    for chunk in str(tag).split('.'):
        try:
            parts.append(int(chunk))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def latest_tag(raw_root):
    tags = [name for name in os.listdir(raw_root)
            if os.path.isdir(os.path.join(raw_root, name))]
    if not tags:
        raise SystemExit('no datacenter dump under %s' % raw_root)
    return max(tags, key=version_key)
