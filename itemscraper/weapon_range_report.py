"""Say which weapons a transform left without a range, so a source that stops giving one is not silent."""

SHOWN = 20


def report_weapons_without_range(equipment):
    """Print how many weapons carry no range and which ids, capped. Returns the ids."""
    skipped = sorted(record['ankama_id'] for record in equipment
                     if record.get('weapon_type') and 'range' not in record)
    if skipped:
        more = ' (+%d more)' % (len(skipped) - SHOWN) if len(skipped) > SHOWN else ''
        print('skipped %d weapons with no valid range (min <= max, both >= 0): ids %s%s'
              % (len(skipped), ', '.join(str(i) for i in skipped[:SHOWN]), more))
    else:
        print('skipped 0 weapons for range')
    return skipped
