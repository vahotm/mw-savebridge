"""Need for Speed: Most Wanted (2005) career saves: Xbox 360 / SpeedBreaker <-> PC v1.3.

The shared core of x360_to_pc.py and pc_to_x360.py.

Xbox 360: EA "MC02", big-endian, 0xF4E0 bytes, version 269. SpeedBreaker keeps it as
          <NAME>/<NAME> with <NAME>.xcontent (308 bytes) beside the folder.
PC:       "20CM", little-endian, 0xF86C bytes, version 269, kept as
          "NFS Most Wanted"/<NAME>/<NAME> (NFSMW-port: in ~/Library/Application Support/NFSMW-port).

What moves (both ways):
  - what NFSMW-CrossSave moves between GameCube and PC (in-game tested there): the gameplay block
    (world state, milestones, bounty bins, Lua activity tables), current car, Blacklist position,
    cash, career flags, case file ID, race records, the two state tables before the profile name,
    the name, the player's cars, their customizations, pursuit records and pursuit history;
  - and, typed after dbalatoni13/nfsmw's structures: the rest of CareerSettings (adaptive
    difficulty, the SMS messages and which were read), "career completed once", the
    HighScoresDatabase (Rap Sheet: top 5 pursuits, pursuit totals, race counts, records) and
    the car picked for each quick race type. Two guards keep the template's data instead, with
    a warning: SMS messages if the platforms number them differently, quick race cars if one
    is not in the garage.
Everything else (options, controls, EA Trax playlist, the platform's own database tag) comes
from a save of the destination platform: the template.

Layout notes (checked against real files, not assumed):
  - The Xbox 360 profile has the PC's offsets up to file 0x5B55. There the 360's options hold
    two more floats (8 bytes), so every later field sits 8 bytes further on; the 360 has no
    controller-binding tail at the end, which the PC has, and the totals come out level.
  - The stock car rows (81) and stock customization part indices (31 records) are identical on
    both, so car and part indices mean the same thing on both.
  - GameCube (CrossSave's source) is shifted by 0x3C there instead: its offsets are not used.
  - Bitfields are MSB-first on the 360 (as on GameCube), LSB-first on PC.
  - Padding bytes are 0xAA on the 360 and 0xCD on PC.

Format research credit: NFSMW-CrossSave by ChatProductions (MIT, see LICENSE-CrossSave.txt),
https://github.com/ChatProductions/NFSMW-CrossSave ; container checks after SpeedBreaker's
runtime/kernel/save_import.h. pc_template.z is CrossSave's neutral PC scaffold.
This is an independent implementation; no code from either project is imported.
"""
from __future__ import annotations

import hashlib
import os
import struct
import sys
import time
import zlib
from functools import lru_cache
from pathlib import Path

X360_BYTES = 0xF4E0
PC_BYTES = 0xF86C
SAVE_VERSION = 269
X360_BLOB = 0xF4BC
PC_BLOB = 0xF848
SHIFT_FROM = 0x5B55          # file offset (PC) from which the 360 is 8 bytes further on
SHIFT = 8
NAME_AT = 0x5A31             # 32-byte profile name (same on both)
CASE_AT = 0x429D             # 16 bytes: "MW-<n>-<name>" + padding
TAG_AT = 0x5A2D              # the platform's frontend database tag (kept from the template)
X360_TAG = 0x55ADA3B6        # every USA / PAL-ES 360 save carries it (SpeedBreaker save_import.h)
XCONTENT_BYTES = 308

def _default_dirs() -> tuple[Path | None, Path | None]:
    """Where the PC game and SpeedBreaker keep saves on this system (None: no usual place).
    macOS: NFSMW-port and SpeedBreaker. Windows: the PC game's Documents folder and SpeedBreaker.
    Linux: SpeedBreaker (its portable mode keeps data/save in its own folder instead)."""
    home = Path.home()
    if sys.platform == 'darwin':
        support = home / 'Library/Application Support'
        return support / 'NFSMW-port/NFS Most Wanted', support / 'SpeedBreaker/save'
    if sys.platform == 'win32':
        local = Path(os.environ.get('LOCALAPPDATA') or home / 'AppData/Local')
        return home / 'Documents/NFS Most Wanted', local / 'SpeedBreaker/save'
    data = Path(os.environ.get('XDG_DATA_HOME') or home / '.local/share')
    return None, data / 'speedbreaker/save'


PC_SAVE_DIR, X360_SAVE_DIR = _default_dirs()


class ConvertError(ValueError):
    pass


def need(cond, message):
    if not cond:
        raise ConvertError(message)


class Platform:
    def __init__(self, key, label, order, magic, size, blob, game_tag, pad):
        self.key, self.label, self.order, self.magic = key, label, order, magic
        self.size, self.blob, self.game_tag, self.pad = size, blob, game_tag, pad

    def offset(self, pc_offset: int) -> int:
        """Where a field at this PC file offset sits on this platform."""
        return pc_offset + (SHIFT if self.key == 'x360' and pc_offset >= SHIFT_FROM else 0)


X360 = Platform('x360', 'Xbox 360', '>', b'MC02', X360_BYTES, X360_BLOB, b'emaG', 0xAA)
PC = Platform('pc', 'PC', '<', b'20CM', PC_BYTES, PC_BLOB, b'Game', 0xCD)


# ---- EA CRC-32 (polynomial 04C11DB7, MSB first, first 4 bytes inverted, result inverted) ----
@lru_cache(maxsize=1)
def _crc_table():
    table = []
    for i in range(256):
        c = i << 24
        for _ in range(8):
            c = ((c << 1) ^ 0x04C11DB7) & 0xFFFFFFFF if c & 0x80000000 else (c << 1) & 0xFFFFFFFF
        table.append(c)
    return table


def ea_crc32(data: bytes) -> int:
    need(len(data) >= 4, 'CRC region too small')
    t = _crc_table()
    c = ~int.from_bytes(data[:4], 'big') & 0xFFFFFFFF
    for b in data[4:]:
        c = (((c << 8) & 0xFFFFFFFF) | b) ^ t[c >> 24]
    return ~c & 0xFFFFFFFF


CRC_FIELDS = ((0x10, 0x1C, 0x24), (0x14, 0x24, None), (0x18, 0, 0x18))


def check_container(buf: bytes, p: Platform, what: str, sums=True):
    need(len(buf) == p.size, f'{what}: expected {p.size} bytes, got {len(buf)} (not a {p.label} save?)')
    need(buf[:4] == p.magic, f'{what}: no {p.magic.decode()} signature (not a {p.label} save?)')
    total, part1, part2 = struct.unpack_from(p.order + '3I', buf, 4)
    need((total, part1, part2) == (p.size, 8, p.blob), f'{what}: header sizes {total}/{part1}/{part2} unexpected')
    version, blob_size = struct.unpack_from(p.order + '2I', buf, 0x1C)
    need(version == SAVE_VERSION and blob_size == p.blob, f'{what}: version {version} / blob {blob_size} is not Most Wanted\'s')
    if not sums:        # the built-in PC template: unsealed, its career blocks empty until filled
        return
    need(buf[0x44:0x48] == p.game_tag, f'{what}: gameplay block is not version 8')
    for field, start, end in CRC_FIELDS:
        stored = struct.unpack_from(p.order + 'I', buf, field)[0]
        need(stored == ea_crc32(buf[start:end]), f'{what}: CRC at 0x{field:X} does not match (damaged)')
    need(hashlib.md5(buf[0x34:-16]).digest() == buf[-16:], f'{what}: profile MD5 does not match (damaged)')
    need(hashlib.md5(buf[0x44:0x4034]).digest() == buf[0x34:0x44], f'{what}: gameplay MD5 does not match (damaged)')


def seal(buf: bytearray, p: Platform):
    """Recompute the profile MD5 and the three CRCs (MD5 first: the CRCs cover it)."""
    buf[-16:] = hashlib.md5(buf[0x34:-16]).digest()
    for field, start, end in CRC_FIELDS:
        struct.pack_into(p.order + 'I', buf, field, ea_crc32(buf[start:end]))


def flip(buf: bytearray, pos: int, width: int):
    buf[pos:pos + width] = buf[pos:pos + width][::-1]


# ---- gameplay block (0x4000 bytes at file 0x34) ----
def _lua_tag(b: int, src: Platform):
    """(kind, bool, packed, key, valid) of a Lua tag byte as the source platform lays it out."""
    if src is X360:
        return b >> 4, (b >> 3) & 1, (b >> 2) & 1, (b >> 1) & 1, b & 1
    return b & 15, (b >> 4) & 1, (b >> 5) & 1, (b >> 6) & 1, (b >> 7) & 1


def _lua_pack(kind, boolean, packed, key, valid, dst: Platform) -> int:
    if dst is X360:
        return (kind << 4) | (boolean << 3) | (packed << 2) | (key << 1) | valid
    return kind | (boolean << 4) | (packed << 5) | (key << 6) | (valid << 7)


def _lua_table(buf: bytearray, start: int, size: int, src: Platform, dst: Platform):
    """Serialized Lua table: one tag byte per key/value; numbers (kind 3, not packed) are 4-byte.
    A table must parse exactly one way; anything ambiguous is refused, not guessed."""
    stop = start + size
    need(0 <= start <= stop <= len(buf), 'Lua table outside the gameplay block')

    @lru_cache(None)
    def parses(at, want_key):
        if at == stop:
            return ((),) if want_key else ()
        if at > stop:
            return ()
        kind, _, packed, key, valid = _lua_tag(buf[at], src)
        if not valid:
            return ((),) if want_key and at == stop - 1 and buf[at] == 0 else ()
        if bool(key) != want_key or kind not in (1, 3, 4):
            return ()
        if kind == 4:   # string, NUL-terminated
            ends = [k + 1 for k in range(at + 1, stop) if buf[k] == 0]
            if not packed:
                ends = ends[:1]
        elif kind == 3:
            ends = [at + 1 + (1 if packed else 4)]
        else:
            ends = [at + 1]
        found = []
        for end in ends:
            for rest in parses(end, not want_key):
                cand = ((at, kind, packed),) + rest
                if found and len(cand) < len(found[0]):
                    continue
                if found and len(cand) > len(found[0]):
                    found.clear()
                if len(found) < 2:
                    found.append(cand)
        return tuple(found)

    options = parses(start, True)
    need(len(options) == 1, f'Lua table at file 0x{start + 0x34:X} is ambiguous or not understood')
    for pos, kind, packed in options[0]:
        buf[pos] = _lua_pack(*_lua_tag(buf[pos], src), dst)
        if kind == 3 and not packed:
            flip(buf, pos + 1, 4)


def convert_gameplay(raw: bytes, src: Platform, dst: Platform) -> bytes:
    need(len(raw) == 0x4000, 'gameplay block size')
    b = bytearray(raw)
    o = src.order
    need(b[16:20] == src.game_tag, 'gameplay block: no "Game" tag')
    (_, version, activities, timers, types, milestones, traps, gates, hiding_bits, bin_bytes,
     sms) = struct.unpack_from(o + '11I', b, 16)
    need(version == 8 and activities <= 256 and timers <= 64 and types <= 128 and milestones <= 256
         and traps <= 128 and gates <= 256 and sms <= 256, 'gameplay block: unexpected counts')
    for off in range(16, 60, 4):
        flip(b, off, 4)
    off = 0x80
    for _ in range(activities):
        need(off + 16 <= len(b), 'gameplay: truncated activity')
        _, rec = struct.unpack_from(o + 'II', b, off)
        need(rec >= 8 and off + rec + 8 <= len(b), 'gameplay: bad activity record')
        table = struct.unpack_from(o + 'H', b, off + 14)[0]
        need(table == rec - 8, 'gameplay: unknown activity layout')
        for d, w in ((0, 4), (4, 4), (8, 4), (12, 2), (14, 2)):
            flip(b, off + d, w)
        if table:
            _lua_table(b, off + 16, table, src, dst)
        off += (rec + 8 + 15) & ~15

    def align(n):
        return (n + 7) & ~7
    for _ in range(timers):
        flip(b, off, 4); flip(b, off + 8, 4); off += 32
    off = align(off)
    for _ in range(types):
        for d in (0, 4, 8, 12):
            flip(b, off + d, 4)
        off += 16
    off = align(off)
    for _ in range(milestones):
        for d, w in ((0, 4), (4, 4), (10, 2), (12, 4), (16, 4)):
            flip(b, off + d, w)
        off += 20
    off = align(off)
    for _ in range(traps):
        for d, w in ((0, 2), (2, 2), (4, 4), (8, 4), (12, 4), (16, 4)):
            flip(b, off + d, w)
        off += 20
    off = align(off)
    for _ in range(gates):
        flip(b, off, 4); off += 4
    off = align(off)
    hiding = (hiding_bits + 7) // 8
    need(hiding % 4 == 0, 'gameplay: hiding-spot bits')
    for d in range(0, hiding, 4):
        flip(b, off + d, 4)
    off = align(off + hiding)
    need(bin_bytes >= 4 and off + bin_bytes <= len(b), 'gameplay: bin stats')
    count = struct.unpack_from(o + 'I', b, off)[0]
    need(bin_bytes == 4 + 8 * count, 'gameplay: bin stats count')
    flip(b, off, 4)
    for d in range(4, bin_bytes, 2):
        flip(b, off + d, 2)
    off = align(off + bin_bytes)
    for _ in range(sms):
        flip(b, off, 4); off += 4
    off = align(off)
    need(off + 32 <= len(b), 'gameplay: footer outside the block')
    for d in (8, 24):
        flip(b, off + d, 4)
    b[:16] = hashlib.md5(b[16:]).digest()
    return bytes(b)


# ---- FE database pieces ----
def _pad(b: bytearray, pos: int, n: int, src: Platform, dst: Platform):
    if b[pos:pos + n] == bytes([src.pad]) * n:
        b[pos:pos + n] = bytes([dst.pad]) * n


def convert_raw(raw, src, dst):
    return raw


def convert_u32s(raw: bytes, src, dst) -> bytes:
    need(len(raw) % 4 == 0, 'misaligned 32-bit region')
    return b''.join(raw[k:k + 4][::-1] for k in range(0, len(raw), 4))


def convert_races(raw: bytes, src, dst) -> bytes:
    need(len(raw) == 4 + 300 * 16, 'race table size')
    b = bytearray(raw)
    flip(b, 0, 4)
    for pos in range(4, len(b), 16):
        for d, w in ((0, 4), (4, 4), (8, 4), (12, 2), (14, 2)):
            flip(b, pos + d, w)
    return bytes(b)


def convert_cars(raw: bytes, src, dst) -> bytes:
    need(len(raw) == 119 * 20, 'car list size')
    b = bytearray(raw)
    for pos in range(0, len(b), 20):        # handle, frontend key, vehicle key, flags; 2 bytes; pad
        for d in (0, 4, 8, 12):
            flip(b, pos + d, 4)
        _pad(b, pos + 18, 2, src, dst)
    return bytes(b)


def convert_customizations(raw: bytes, src, dst) -> bytes:
    need(len(raw) == 44 * 0x198, 'customization size')
    b = bytearray(raw)
    for pos in range(0, len(b), 0x198):     # 139 part indices (u16), pad, 31 u32, ...
        for d in range(0, 0x116, 2):
            flip(b, pos + d, 2)
        _pad(b, pos + 0x116, 2, src, dst)
        for d in range(0x118, 0x194, 4):
            flip(b, pos + d, 4)
        _pad(b, pos + 0x195, 3, src, dst)
    return bytes(b)


def convert_pursuits(raw: bytes, src, dst) -> bytes:
    need(len(raw) == 25 * 0x38, 'pursuit record size')
    b = bytearray(raw)
    for pos in range(0, len(b), 0x38):
        for d in (1, 10, 11):
            if b[pos + d] == src.pad:
                b[pos + d] = dst.pad
        if b[pos] == 0xFF:                   # unused record: more padding
            for d in list(range(2, 10)) + list(range(12, 24)):
                if b[pos + d] == src.pad:
                    b[pos + d] = dst.pad
        for d in (12, 16):
            flip(b, pos + d, 4)
        for d in range(20, 56, 2):
            flip(b, pos + d, 2)
    return bytes(b)


def convert_history(raw: bytes, src, dst) -> bytes:
    need(len(raw) == 40, 'pursuit history size')
    return raw[:4][::-1] + b''.join(raw[k:k + 2][::-1] for k in range(4, 40, 2))


def convert_case(raw: bytes, src, dst) -> bytes:
    if raw == bytes([src.pad]) * 16:         # career not started: no case file yet
        return bytes([dst.pad]) * 16
    return raw[:13] + bytes([dst.pad]) * 3


def convert_career_settings(raw: bytes, src, dst) -> bytes:
    """CareerSettings from AdaptiveDifficulty on (layout: dbalatoni13/nfsmw FEDatabase.hpp):
    int16 AdaptiveDifficulty, uint32 SpecialFlags (career started, ...), SMSMessage[150]
    {u8 Handle, u8 Flags, u16 SortOrder}, uint16 SMSSortOrder."""
    need(len(raw) == 608, 'career settings size')
    b = bytearray(raw)
    flip(b, 0, 2)
    flip(b, 2, 4)
    for pos in range(6, 606, 4):
        flip(b, pos + 2, 2)
    flip(b, 606, 2)
    return bytes(b)


def sms_ids(block: bytes) -> bytes:
    return bytes(block[6 + 4 * k] for k in range(150))


def convert_high_scores(raw: bytes, src, dst) -> bytes:
    """HighScoresDatabase (0xBD8; layout: dbalatoni13/nfsmw RaceDB.hpp): TrackHighScore[320]
    {i16 track, i8 laps, i8 direction, i32 best lap}, then 32-bit counters and records, of
    which TopEvadedPursuitDetail[5] each start with a 12-byte case file name."""
    need(len(raw) == 0xBD8, 'high scores size')
    b = bytearray(raw)
    for pos in range(0, 0xA00, 8):
        flip(b, pos, 2)
        flip(b, pos + 4, 4)
    names = {0xA2C + k * 0x38 + d for k in range(5) for d in range(0, 12, 4)}
    for pos in range(0xA00, 0xBD8, 4):
        if pos not in names:
            flip(b, pos, 4)
    return bytes(b)


QUICK_RACE_AT = 0xF466   # 11 u32: the car picked for each quick race type (a car handle)


# (PC file offset, size, converter); Platform.offset() gives the 360's.
REGIONS = (
    (0x34, 0x4000, convert_gameplay),
    (0x4034, 4, convert_u32s),        # current car handle
    (0x4038, 1, convert_raw),         # Blacklist position
    (0x4039, 4, convert_u32s),        # cash
    (0x403D, 608, convert_career_settings),  # difficulty, career flags, SMS messages
    (CASE_AT, 16, convert_case),      # case file ID
    (0x42AD, 4804, convert_races),    # race records
    (0x5571, 456, convert_raw),
    (0x5739, 756, convert_u32s),
    (NAME_AT, 36, convert_raw),       # profile name
    (0x6219, 119 * 20, convert_cars),
    (0x9CCD, 44 * 0x198, convert_customizations),
    (0xE2ED, 25 * 0x38, convert_pursuits),
    (0xE865, 40, convert_history),
    (0xE88D, 1, convert_raw),         # career completed at least once
    (0xE88E, 0xBD8, convert_high_scores),     # Rap Sheet: top pursuits, totals, records
    (QUICK_RACE_AT, 44, convert_u32s),
)


def profile_name(buf: bytes) -> str:
    raw = buf[NAME_AT:NAME_AT + 32].split(b'\0', 1)[0]
    need(raw and len(raw) <= 31 and raw[0:1] != b'.' and raw[-1:] not in (b' ', b'.')
         and all(32 <= c < 127 and chr(c) not in '\\/:*?"<>|' for c in raw),
         'profile name is empty or not a plain ASCII file name')
    return raw.decode('ascii')


def summary(buf: bytes, p: Platform) -> dict:
    o = p.order
    return {
        'name': profile_name(buf),
        'cash': struct.unpack_from(o + 'I', buf, 0x4039)[0],
        'blacklist': buf[0x4038],
        'career_flags': hex(struct.unpack_from(o + 'I', buf, 0x403F)[0]),
        'sms_read': sum(1 for k in range(150) if buf[0x4043 + 4 * k + 1]),
        'top_pursuits': [buf[p.offset(0xE88E) + 0xA2C + k * 0x38:][:12].split(b'\0')[0].decode('ascii', 'replace')
                         for k in range(5) if buf[p.offset(0xE88E) + 0xA2C + k * 0x38]],
        'pursuit_totals': list(struct.unpack_from(o + '8i', buf, p.offset(0xE88E) + 0xB44)),
        'current_car': hex(struct.unpack_from(o + 'I', buf, 0x4034)[0]),
        'race_records': struct.unpack_from(o + 'I', buf, 0x42AD)[0],
        'cars': sum(1 for i in range(119) if struct.unpack_from(o + 'I', buf, p.offset(0x6219) + i * 20)[0] != 0xFFFFFFFF),
    }


def check_layout(buf: bytes, p: Platform, what: str):
    """The 360's +8 shift is a finding about this layout: check each file actually has it.
    Car rows and customizations carry the platform's padding at fixed places; a career
    that was started has its case file ID there."""
    for i in range(119):
        row = p.offset(0x6219) + i * 20
        need(buf[row + 18:row + 20] == bytes([p.pad]) * 2, f'{what}: car row {i} has an unexpected layout')
    for i in range(44):
        rec = p.offset(0x9CCD) + i * 0x198
        need(buf[rec + 0x116:rec + 0x118] == bytes([p.pad]) * 2, f'{what}: customization {i} has an unexpected layout')
    case = buf[CASE_AT:CASE_AT + 16]
    need((case[:3] == b'MW-' and case[13:] == bytes([p.pad]) * 3) or case == bytes([p.pad]) * 16,
         f'{what}: the case file ID has an unexpected layout')


def fe_handles(buf: bytes, p: Platform) -> set[int]:
    base = p.offset(0x5BC5)
    return {struct.unpack_from(p.order + 'I', buf, base + 20 * i)[0] for i in range(200)}


def convert(source: bytes, src: Platform, template: bytes, dst: Platform, template_sealed=True,
            warnings: list | None = None) -> bytes:
    """warnings, if given, collects regions kept from the template because they did not fit."""
    warnings = [] if warnings is None else warnings
    check_container(source, src, f'{src.label} save')
    check_layout(source, src, f'{src.label} save')
    check_container(template, dst, f'{dst.label} template', template_sealed)
    if dst is X360:
        need(struct.unpack_from('>I', template, TAG_AT)[0] == X360_TAG,
             'Xbox 360 template: not a USA / PAL-ES save (its database tag differs)')
    out = bytearray(template)
    for at, size, fn in REGIONS:
        s, d = src.offset(at), dst.offset(at)
        new = fn(source[s:s + size], src, dst)
        if fn is convert_career_settings and sms_ids(new) != sms_ids(template[d:d + size]):
            warnings.append('SMS messages: the two platforms number them differently; kept the template\'s')
            new = new[:6] + template[d + 6:d + 606] + new[606:]
        out[d:d + size] = new
    d = dst.offset(QUICK_RACE_AT)
    handles = fe_handles(out, dst)
    picked = struct.unpack_from(dst.order + '11I', out, d)
    if not all(h in handles for h in picked):
        warnings.append('quick race cars: a picked car is not in the garage; kept the template\'s')
        out[d:d + 44] = template[d:d + 44]
    seal(out, dst)
    out = bytes(out)
    check_container(out, dst, f'converted {dst.label} save')
    check_layout(out, dst, f'converted {dst.label} save')
    if dst is PC:
        need(out[0x24:0x34] == bytes(16), 'converted save must carry no NFSMW-port car marker')
    skip = {'sms_read'} if any(w.startswith('SMS') for w in warnings) else set()
    a, b = summary(out, dst), summary(source, src)
    need({k: v for k, v in a.items() if k not in skip} == {k: v for k, v in b.items() if k not in skip},
         'converted career does not read back the same')
    return out


# ---- files ----
def read_save(path: Path) -> tuple[bytes, Path]:
    """A save given as its folder <NAME>/ or as the file itself."""
    if path.is_dir():
        inner = path / path.name
        if not inner.is_file():
            files = [p for p in path.iterdir() if p.is_file() and not p.name.startswith('.')]
            need(len(files) == 1, f'{path}: expected the save file {path.name} inside')
            inner = files[0]
        path = inner
    return path.read_bytes(), path


def builtin_pc_template() -> bytes:
    return zlib.decompress((Path(__file__).resolve().parent / 'pc_template.z').read_bytes())


def find_x360_template(save_dir: Path, prefer: str) -> Path:
    """A whole USA 360 save in SpeedBreaker's folder: the one named `prefer` if there is one."""
    candidates = []
    if save_dir.is_dir():
        for d in sorted(save_dir.iterdir(), key=lambda p: (p.name != prefer, p.name.lower())):
            f = d / d.name
            if d.is_dir() and f.is_file():
                try:
                    data = f.read_bytes()
                    check_container(data, X360, 'template')
                    if struct.unpack_from('>I', data, TAG_AT)[0] == X360_TAG:
                        candidates.append(f)
                except (ConvertError, OSError):
                    pass
    need(candidates, f'no Xbox 360 save to take settings from in {save_dir}: start a career once in '
                     'SpeedBreaker and save, or give one with --template')
    return candidates[0]


def make_xcontent(name: str) -> bytes:
    """XCONTENT_DATA as SpeedBreaker stores it: device 1, content type 1 (saved game), the display
    name (UTF-16BE, 128), the file name (42), 2 bytes of padding; 308 bytes, big-endian."""
    x = bytearray(XCONTENT_BYTES)
    x[3] = 1
    x[7] = 1
    for i, ch in enumerate(name[:127]):
        struct.pack_into('>H', x, 8 + 2 * i, ord(ch))
    enc = name.encode('ascii')[:41]
    x[0x108:0x108 + len(enc)] = enc
    return bytes(x)


def write_atomic(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


BACKUP_DIR = Path(__file__).resolve().parent / 'backups'


def backup(paths: list[Path], platform: Platform, name: str) -> Path | None:
    """Copy what is about to be replaced to backups/<platform>/<NAME>-<time>/ next to this tool:
    not beside the save, where the game (or SpeedBreaker's save import) would see the copy."""
    existing = [p for p in paths if p.exists()]
    if not existing:
        return None
    to = BACKUP_DIR / platform.key / f'{name}-{time.strftime("%Y%m%d-%H%M%S")}'
    to.mkdir(parents=True, exist_ok=False)
    for p in existing:
        (to / p.name).write_bytes(p.read_bytes())
    return to
