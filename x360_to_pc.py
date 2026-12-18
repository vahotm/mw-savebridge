#!/usr/bin/env python3
"""NFS Most Wanted (2005): Xbox 360 / SpeedBreaker career save -> PC save (PC v1.3 / NFSMW-port).

    python3 x360_to_pc.py <360 save folder or file> [<PC "NFS Most Wanted" folder>]

Writes <out>/<NAME>/<NAME>. Settings and controls come from a PC template (built-in neutral
one, or --template). The format, and what moves, is described in mwsave.py.
"""
from __future__ import annotations

import argparse
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mwsave as mw  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description='Convert an Xbox 360 / SpeedBreaker NFS Most Wanted save to a PC save.')
    ap.add_argument('input', type=Path, help='the 360 save: its folder <NAME>/ or the file <NAME>')
    ap.add_argument('output', type=Path, nargs='?', default=mw.PC_SAVE_DIR,
                    help=f'the PC "NFS Most Wanted" folder to write <NAME>/<NAME> into '
                         f'(default: {mw.PC_SAVE_DIR or "none on this system, give it"})')
    ap.add_argument('--template', type=Path, help='a PC save to take settings from (default: built-in neutral one)')
    ap.add_argument('--force', action='store_true', help='replace a profile with the same name (a copy goes to backups/)')
    ap.add_argument('--dry-run', action='store_true', help='check and convert, write nothing')
    a = ap.parse_args(argv)
    try:
        mw.need(a.output is not None, 'no usual PC save folder on this system: give the folder to write into')
        x360, src = mw.read_save(a.input)
        template = mw.read_save(a.template)[0] if a.template else mw.builtin_pc_template()
        warnings = []
        pc = mw.convert(x360, mw.X360, template, mw.PC, template_sealed=bool(a.template), warnings=warnings)
        name = mw.profile_name(pc)
        print(f'source:   {src}')
        print(f'template: {a.template or "built-in neutral PC settings"}')
        print('360 :', mw.summary(x360, mw.X360))
        print('PC  :', mw.summary(pc, mw.PC))
        for w in warnings:
            print(f'warning:  {w}')
        target = a.output / name / name
        if a.dry_run:
            print(f'dry run: would write {target}')
            return 0
        if target.exists():
            mw.need(a.force, f'{target} already exists (a profile with this name); --force replaces it')
            print(f'backup:   {mw.backup([target], mw.PC, name)}')
        mw.write_atomic(target, pc)
        print(f'written:  {target}')
        return 0
    except (mw.ConvertError, OSError, zlib.error) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
