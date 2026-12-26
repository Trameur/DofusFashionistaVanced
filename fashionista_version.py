"""Centralized version metadata for Dofus Fashionista."""
from __future__ import annotations

FASHIONISTA_VERSION = "3.8.4.9"
FASHIONISTA_BETA_VERSION = "3.8.8.17"
FASHIONISTA_DOFUS2_VERSION = "2.73.3.14"
FASHIONISTA_RETRO_VERSION = "1.50.2"
FASHIONISTA_TOUCH_VERSION = "1.75.3"
FASHIONISTA_TOUCHBETA_VERSION = "1.75.0"
FASHIONISTA_RETROBETA_VERSION = "1.50.0"

# Each patch entry uses a UTC day.
PATCH_TIMELINE = {
    'dofus3': [
        ('2014-02-11', '2.18'),
        ('2014-04-15', '2.19'),
        ('2014-05-13', '2.20'),
        ('2014-06-13', '2.21'),
        ('2014-08-08', '2.22'),
        ('2014-09-23', '2.23'),
        ('2014-10-10', '2.24'),
        ('2014-11-12', '2.25'),
        ('2014-12-09', '2.26'),
        ('2015-02-16', '2.27'),
        ('2015-04-21', '2.28'),
        ('2015-06-23', '2.29'),
        ('2015-08-31', '2.30'),
        ('2015-10-27', '2.31'),
        ('2015-12-08', '2.32'),
        ('2016-02-02', '2.33'),
        ('2016-04-18', '2.34'),
        ('2016-06-21', '2.35'),
        ('2016-09-20', '2.36'),
        ('2016-10-18', '2.37'),
        ('2016-12-06', '2.39'),
        ('2017-02-10', '2.40'),
        ('2017-04-04', '2.41'),
        ('2017-06-20', '2.42'),
        ('2017-09-05', '2.43'),
        ('2017-12-05', '2.45'),
        ('2018-03-27', '2.46'),
        ('2018-06-26', '2.47'),
        ('2018-09-18', '2.48'),
        ('2018-12-11', '2.49'),
        ('2019-01-29', '2.50'),
        ('2019-04-09', '2.51'),
        ('2019-07-02', '2.52'),
        ('2019-10-01', '2.53'),
        ('2019-12-11', '2.54'),
        ('2020-07-15', '2.56'),
        ('2020-09-21', '2.57'),
        ('2020-12-15', '2.58'),
        ('2021-04-20', '2.59'),
        ('2021-07-06', '2.60'),
        ('2021-09-14', '2.61'),
        ('2021-12-07', '2.62'),
        ('2022-03-22', '2.63'),
        ('2022-06-28', '2.64'),
        ('2022-09-20', '2.65'),
        ('2022-12-06', '2.66'),
        ('2023-03-28', '2.67'),
        ('2023-07-04', '2.68'),
        ('2023-09-28', '2.69'),
        ('2023-12-07', '2.70'),
        ('2024-03-30', '2.71'),
        ('2024-06-18', '2.72'),
        ('2024-11-08', '2.73'),
        ('2024-11-29', '3.0'),
        ('2025-04-22', '3.1'),
        ('2025-07-22', '3.2'),
        ('2025-10-01', '3.3'),
        ('2025-12-09', '3.4'),
        ('2026-03-05', '3.5'),
        ('2026-06-23', '3.6'),
        ('2026-10-08', '3.7'),
        ('2026-12-08', '3.8'),
    ],
    'beta': [
        ('2026-05-22', '3.5'),
        ('2026-06-03', '3.6'),
        ('2026-09-17', '3.7'),
        ('2026-11-20', '3.8'),
    ],
    'dofus2': [
        ('2026-05-27', '2.73'),
    ],
    'retro': [
        ('2026-05-28', '1.48'),
        ('2026-08-18', '1.49'),
        ('2026-12-01', '1.50'),
    ],
    'touch': [
        ('2026-06-07', '1.72'),
        ('2026-07-05', '1.73'),
        ('2026-08-09', '1.74'),
        ('2026-12-02', '1.75'),
    ],
    'touchbeta': [
        ('2026-11-23', '1.75'),
    ],
    'retrobeta': [
        ('2026-11-24', '1.50'),
    ],
}

# The version check also uses the Retro build and Touch bundle IDs.
WATCHED_RETRO_BUILD = "1.50.2.5819.480-8bf05ba"
WATCHED_TOUCH_ASSETS = "3.4.7_x5OucE8IUL1RnYKcauwE5_afL..,*ucE"

WATCHED_TOUCH_BETA_ASSETS = "3.4.4_C_DCP0c*cAXPq_jZFzATAQJ_wgR9YNRn"
WATCHED_RETROBETA_BUILD = "1.50.0.5780.144-ac3a966"
WATCHED_RETROBETA_LANG_ROOT = "https://dofusretro.cdn.ankama.com/static-data/638/lang"
WATCHED_RETROBETA_LANG = {
    'items': '100436',
    'itemstats': '100439',
    'itemsets': '100467',
    'crafts': '100467',
    'effects': '100467',
    'classes': '100465',
    'spells': '100463',
}

# Retro item data comes from the lang CDN.
WATCHED_RETRO_LANG_ROOT = "https://dofusretro.cdn.ankama.com/static-data/612/lang"
WATCHED_RETRO_LANG = {
    'items': '1404',
    'itemstats': '1403',
    'itemsets': '1398',
    'crafts': '1402',
    'effects': '1402',
    'classes': '1402',
    'spells': '1398',
}

# The snapshot covers item icons, sprites, artworks, and spell icons.
# The version checker prints both values with --emit-snapshot.
WATCHED_RETRO_ASSET_DIGEST = "8468271855f166816f8a79f2990a83fb9d5e1e1e"
WATCHED_RETRO_ASSET_COUNT = 9535


def get_version() -> str:
    return FASHIONISTA_VERSION


def get_beta_version() -> str:
    return FASHIONISTA_BETA_VERSION


def get_dofus2_version() -> str:
    return FASHIONISTA_DOFUS2_VERSION


def get_retro_version() -> str:
    return FASHIONISTA_RETRO_VERSION


def get_touch_version() -> str:
    return FASHIONISTA_TOUCH_VERSION


if __name__ == "__main__":
    print(get_version())
