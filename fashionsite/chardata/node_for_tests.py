# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""Runs a script of the site with node, for tests."""

import json
import shutil
import subprocess

NODE = shutil.which('node')


def run_node(harness, source, options):
    done = subprocess.run([NODE, '-e', harness, source, json.dumps(options)], capture_output=True, text=True, timeout=60)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout)
