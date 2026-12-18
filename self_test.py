#!/usr/bin/env python3
"""Round trips on a real Xbox 360 save, in memory (nothing is written):

    python3 self_test.py <360 save folder or file> [<PC save made from it earlier>]

  1. 360 -> PC -> 360, with the original as the 360 template, gives the original byte for byte.
  2. PC -> 360 -> PC, with the built-in PC template, gives the same PC file byte for byte.
  3. The .xcontent written for SpeedBreaker has its layout (308 bytes, type 1, names).
  4. Optionally: the PC file equals one converted earlier (the same output as before).
  5. Damaged input is refused: one flipped byte in the career breaks the MD5.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mwsave as mw  # noqa: E402


def main(argv):
    x360, src = mw.read_save(Path(argv[1]))
    tpl_pc = mw.builtin_pc_template()

    pc = mw.convert(x360, mw.X360, tpl_pc, mw.PC, template_sealed=False)
    back = mw.convert(pc, mw.PC, x360, mw.X360)
    assert back == x360, f'360 -> PC -> 360 differs at {next(i for i in range(len(x360)) if back[i] != x360[i]):#x}'
    print('ok  360 -> PC -> 360 is byte-identical')

    pc2 = mw.convert(back, mw.X360, tpl_pc, mw.PC, template_sealed=False)
    assert pc2 == pc, 'PC -> 360 -> PC differs'
    print('ok  PC -> 360 -> PC is byte-identical')

    name = mw.profile_name(pc)
    x = mw.make_xcontent(name)
    assert len(x) == 308 and struct.unpack_from('>II', x, 0) == (1, 1)
    assert x[8:8 + 2 * len(name)].decode('utf-16-be') == name and x[0x108:0x108 + len(name)].decode() == name
    original = src.parent.parent / f'{src.name}.xcontent'
    if original.is_file():
        o = original.read_bytes()
        assert o[:8] == x[:8] and o[8:8 + 2 * len(name) + 2] == x[8:8 + 2 * len(name) + 2] \
            and o[0x108:0x108 + len(name) + 1] == x[0x108:0x108 + len(name) + 1], 'xcontent fields differ from the original'
    print(f'ok  .xcontent for {name}')

    if len(argv) > 2:
        earlier = mw.read_save(Path(argv[2]))[0]
        assert earlier == pc, 'PC output differs from the earlier conversion'
        print('ok  PC output equals the earlier conversion')

    bad = bytearray(x360)
    bad[0x4039] ^= 1
    try:
        mw.convert(bytes(bad), mw.X360, tpl_pc, mw.PC, template_sealed=False)
        raise AssertionError('a damaged save was accepted')
    except mw.ConvertError as e:
        print(f'ok  damaged save refused ({e})')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
