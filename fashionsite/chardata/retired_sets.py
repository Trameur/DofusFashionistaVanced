"""Sets the game removed from a version, read from the record next to its transformed sets."""
import json
from pathlib import Path

from fashionistapulp.game_versions import main_game

ITEMSCRAPER = Path(__file__).resolve().parents[2] / 'itemscraper'
_retired_by_version = {}


def retired_sets_file(game_version):
    """Where the pipeline records a version's removed sets."""
    folder = ITEMSCRAPER if game_version == 'dofus3' else ITEMSCRAPER / game_version
    return folder / 'retired_sets.json'


def retired_sets(game_version):
    """{set id: names by language} of the sets the game removed from this version and its main game, read once per process."""
    cached = _retired_by_version.get(game_version)
    if cached is None:
        cached = {}
        for owner in dict.fromkeys((main_game(game_version), game_version)):
            path = retired_sets_file(owner)
            if path.is_file():
                rows = json.loads(path.read_text(encoding='utf-8'))['sets']
                cached.update({row['ankama_id']: row['names'] for row in rows})
        _retired_by_version[game_version] = cached
    return cached


def retired_set_name(game_version, set_id, language):
    """The removed set's name in language, else English, else any; None when the set was not removed."""
    names = retired_sets(game_version).get(set_id)
    if names is None:
        return None
    return names.get(language) or names.get('en') or next((n for n in names.values() if n), '#%s' % set_id)
