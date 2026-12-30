"""Reading the mount pages of an item source, whose ids can be the ids of unrelated equipment."""
WILD = 'Wild '


def ridden(mounts):
    """A wild mount is caught to breed, and no other version stores it."""
    return [mount for mount in mounts if not mount['name'].startswith(WILD)]


def names_by_id(mounts):
    return {mount['ankama_id']: mount['name'] for mount in mounts if mount.get('ankama_id') is not None}


def is_the_mount(item, mount_names):
    """On Dofus 2 mount 44 is not the sword 44."""
    return mount_names.get(item.get('ankama_id')) == item.get('name')


def grown_up(effect):
    """Dofus 2 writes a mount bonus from level 0, as '0 to 300 Vitality'."""
    low = None if effect['ignore_int_min'] else effect['int_minimum']
    high = None if effect['ignore_int_max'] else effect['int_maximum']
    if low is not None and high is not None:
        low, high = high, None
    return [low, high, effect['type']['name']]
