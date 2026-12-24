# Copyright (C) 2026 The Dofus Fashionista, LGPL (see COPYING.LESSER)
"""The read-only boot data, built once in the gunicorn master so the forked workers share it."""
import gc
import logging
import threading

logger = logging.getLogger(__name__)


def warm_encyclopedia_caches():
    try:
        from chardata.encyclopedia_view import warm_caches
        warm_caches()
    except Exception:
        logger.exception('the encyclopedia caches could not be warmed')


def warm_wakfu():
    """The Wakfu item structure, once for every worker, while Wakfu is open."""
    from django.conf import settings
    if not settings.EXPERIMENTS.get('WAKFU'):
        return
    try:
        from fashionistapulp.structure import get_structure
        get_structure('wakfu')
    except Exception:
        logger.exception('the Wakfu items could not be read ahead')


def preload():
    """Build everything a worker reads in this process, then leave it ready to fork."""
    warm_encyclopedia_caches()
    warm_wakfu()
    from django.urls import get_resolver
    get_resolver().url_patterns
    from django.db import connections
    connections.close_all()
    gc.collect()
    # A collection in a worker would write to every tracked object's header and unshare its page
    gc.freeze()


def start(preloaded):
    if preloaded:
        # No thread here: a fork while it holds the structure lock leaves that lock held in the worker
        preload()
    else:
        threading.Thread(target=warm_encyclopedia_caches, daemon=True,
                         name='encyclopedia-warmup').start()
