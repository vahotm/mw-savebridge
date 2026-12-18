#!/usr/bin/env python3
"""NFS Most Wanted (2005): PC career save (NFSMW-port or the PC game) -> Xbox 360 / SpeedBreaker.

    python3 pc_to_x360.py <PC save folder or file> [<SpeedBreaker save folder>]

Writes <out>/<NAME>/<NAME> and <out>/<NAME>.xcontent, the layout SpeedBreaker lists saves from.
Settings and the 360's own fields come from an Xbox 360 save (the template): --template, or by
default a whole USA save from SpeedBreaker's save folder (one with the same name first). The
format, and what moves, is described in mwsave.py.

PAL (German / Spanish) SpeedBreaker installs keep their saves in save-pal-de / save-pal-es, and
portable mode in data/save: pass that folder as the output, and a save of that install as --template.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mwsave as mw  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description='Convert a PC NFS Most Wanted save to an Xbox 360 / SpeedBreaker save.')
    ap.add_argument('input', type=Path, help='the PC save: its folder <NAME>/ or the file <NAME>')
    ap.add_argument('output', type=Path, nargs='?', default=mw.X360_SAVE_DIR,
                    help=f'SpeedBreaker save folder to write into (default: {mw.X360_SAVE_DIR or "none, give it"})')
    ap.add_argument('--template', type=Path,
                    help='an Xbox 360 save to take settings from (default: one from the output folder)')
    ap.add_argument('--force', action='store_true', help='replace a save with the same name (a copy goes to backups/)')
    ap.add_argument('--dry-run', action='store_true', help='check and convert, write nothing')
    a = ap.parse_args(argv)
    try:
        mw.need(a.output is not None, 'no usual SpeedBreaker save folder on this system: give it')
        pc, src = mw.read_save(a.input)
        name = mw.profile_name(pc)
        template_path = mw.read_save(a.template)[1] if a.template else mw.find_x360_template(a.output, name)
        warnings = []
        x360 = mw.convert(pc, mw.PC, template_path.read_bytes(), mw.X360, warnings=warnings)
        print(f'source:   {src}')
        print(f'template: {template_path}')
        print('PC  :', mw.summary(pc, mw.PC))
        print('360 :', mw.summary(x360, mw.X360))
        for w in warnings:
            print(f'warning:  {w}')
        target = a.output / name / name
        meta = a.output / f'{name}.xcontent'
        if a.dry_run:
            print(f'dry run: would write {target} and {meta}')
            return 0
        if target.exists() or meta.exists():
            mw.need(a.force, f'a save named {name} already exists in {a.output}; --force replaces it')
            print(f'backup:   {mw.backup([target, meta], mw.X360, name)}')
        mw.write_atomic(target, x360)
        mw.write_atomic(meta, mw.make_xcontent(name))
        print(f'written:  {target}')
        print(f'          {meta}')
        return 0
    except (mw.ConvertError, OSError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
