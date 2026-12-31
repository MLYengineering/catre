"""H-165. Compare the direction of scalar header changes in local Session 2 saves.

Read only the H-150 driver, never release identifier values or timestamps.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from zipfile import ZipFile

from catre.graph import compact_at
from catre.scope import need
from tools import crosscheck150 as c, harvest130, scalar165, session2


def pair(source, driver):
    row = source.rows[driver]
    header = scalar165._header(source.data, row)
    need(header['clock'][0] == 0x80, 'clock width')
    return tuple(compact_at(header[field], 0)[0] for field in ('ident', 'clock'))


def report(folder):
    groups = {}
    with ZipFile(session2.SHIPPED/session2.BUNDLE) as inputs:
        for group, cases in [('harvest', harvest130.BY_KEY), ('pairs', session2.PAIRS)]:
            counts = Counter()
            for case in cases:
                generated = group == 'pairs'
                key = 'n_'+case.lower() if generated else 'h_'+case
                source = c.local(folder, key, 'opened' if generated else 'built')
                driver = source.generated(cases[case]['access']) if generated else source.harvest(case)
                row = source.rows[driver]
                if row.kind not in ('LENGTH', 'ANGLE'):
                    counts['other_driver'] += 1
                    continue
                pending = c.local(folder, key, 'pending')
                other = pending.rows[driver]
                need((row.kind, row.role) == (other.kind, other.role), 'driver changed')
                old, before = pair(source, driver)
                new, after = pair(pending, driver)
                counts['scalars'] += 1
                counts['id_changed'] += int(old != new)
                counts['earlier' if after < before else 'later' if after > before else 'same'] += 1
                if generated:
                    original = c.Source(inputs.read(cases[case]['original']['file']))
                    original_driver = original.generated(cases[case]['access'])
                    counts['opened_clock_matches_input'] += int(pair(original, original_driver)[1] == before)
            groups[group] = dict(counts)
    return groups


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    try:
        print(json.dumps(report(parser.parse_args().folder), sort_keys=True))
    except (OSError, KeyError, ValueError, IndexError):
        parser.error('incomplete or unsupported local session')
