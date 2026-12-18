# mw-savebridge

Convert **Need for Speed: Most Wanted (2005)** career saves between the **Xbox 360** (as
[SpeedBreaker](https://github.com/SpeedBreakerProject/speedbreaker) keeps them, or taken off a
console) and **PC v1.3** (the PC game, or the NFSMW-port Mac port), **both ways**.

- Your career comes across: Blacklist position, cash, bounty and world state, career events and
  SMS, cars with their customizations, pursuit records and the Rap Sheet.
- A save that goes 360 → PC → 360 (or PC → 360 → PC) comes back **byte for byte** the same.
- Every input is checked the way the game checks it (CRCs, MD5s, layout) before anything is
  written; nothing is overwritten without `--force`, and then a copy is kept in `backups/`.

> Unofficial fan tool. Not affiliated with or endorsed by Electronic Arts. No game files are
> included; you need your own saves.

## Requirements

Python 3.8 or later. No packages to install.

## Xbox 360 / SpeedBreaker → PC

```bash
python3 x360_to_pc.py "<SpeedBreaker save folder>/NAME"
```

Writes `NFS Most Wanted/NAME/NAME` into the PC game's save folder. Settings and controls come from
a built-in neutral PC profile, or from one of your PC saves with `--template`.

## PC → Xbox 360 / SpeedBreaker

```bash
python3 pc_to_x360.py "<PC save folder>/NAME"
```

Writes `NAME/NAME` and `NAME.xcontent` into SpeedBreaker's save folder, where it lists saves from.
The 360's own fields come from an Xbox 360 save: `--template`, or by default a save already in
that folder (the one with the same name first). If there is none, start a career in SpeedBreaker
once and save.

## Options and save folders

| Option | |
| --- | --- |
| second argument | the folder to write into, instead of the usual one |
| `--template` | a save of the destination platform to take settings from |
| `--dry-run` | check and convert, write nothing |
| `--force` | replace a save with the same name (a copy goes to `backups/` first) |

| | PC saves | SpeedBreaker saves |
| --- | --- | --- |
| macOS | `~/Library/Application Support/NFSMW-port/NFS Most Wanted` | `~/Library/Application Support/SpeedBreaker/save` |
| Windows | `Documents\NFS Most Wanted` | `%LOCALAPPDATA%\SpeedBreaker\save` |
| Linux | give the folder (e.g. in a Wine prefix) | `~/.local/share/speedbreaker/save` |

SpeedBreaker's German and Spanish PAL installs use `save-pal-de` / `save-pal-es`, and its portable
mode `data/save`: pass that folder, with a save of that install as `--template`. Close the game
before converting.

## What moves

**Converted:**
- gameplay world state, milestones, bounty bins;
- current car, Blacklist position, cash, career flags, adaptive difficulty, SMS messages;
- case file ID, race records, profile name;
- the player's cars, their customizations, pursuit records and history;
- "career completed once";
- the Rap Sheet (top 5 pursuits, pursuit totals, race counts, records);
- the car picked for each quick race type.

**Kept from the template:** options, controls, EA Trax playlist, and the platform's own database
tag.

## Checking it on your own save

```bash
python3 self_test.py "<SpeedBreaker save folder>/NAME"
```

Runs 360 → PC → 360 and PC → 360 → PC in memory and checks both come back byte for byte. It also
checks the `.xcontent` and that a damaged save is refused. Nothing is written.

## How it works

The 360 file is EA's `MC02` (big-endian); the PC's is `20CM` (little-endian). Both are version
269 and both hold the same profile structures. The 360 has 8 more bytes of options from file
offset `0x5B55` on, and the PC a controller-binding tail at the end. So every later field sits 8
bytes further on in the 360 file, and the totals come out level.

Each region is byte-swapped field by field: 16- and 32-bit values, Lua tables in the gameplay
block (bitfields MSB-first on the 360), padding bytes `0xAA` ⇄ `0xCD`. Then the checksums are
rebuilt: two MD5s and EA's three CRC-32s.

The stock car table and the stock customization part indices are identical on both platforms,
so cars and parts mean the same thing. Details are in [`mwsave.py`](mwsave.py).

## Credits

- [NFSMW-CrossSave](https://github.com/ChatProductions/NFSMW-CrossSave) by ChatProductions (MIT),
  a PC ⇄ GameCube converter. This project relies on its save-format research, and its neutral PC
  profile ships here as `pc_template.z`. See [`LICENSE-CrossSave.txt`](LICENSE-CrossSave.txt).
- [dbalatoni13/nfsmw](https://github.com/dbalatoni13/nfsmw): the decompilation's structure
  layouts (CareerSettings, HighScoresDatabase).
- [SpeedBreaker](https://github.com/SpeedBreakerProject/speedbreaker): its save import's
  description of the `MC02` container and the `.xcontent` file.

This is an independent implementation; no code from these projects is included.

## License

[MIT](LICENSE). `pc_template.z` is under [CrossSave's MIT license](LICENSE-CrossSave.txt).

---

### По-русски

Конвертирует сейвы карьеры NFS Most Wanted (2005) между Xbox 360 / SpeedBreaker и PC v1.3 (в том
числе Mac-портом NFSMW-port) в обе стороны:

- `python3 x360_to_pc.py <сейв 360>`: из Xbox 360 в PC.
- `python3 pc_to_x360.py <PC-сейв>`: из PC в Xbox 360.

Переносится вся карьера. Настройки и управление берутся из шаблона платформы, в которую
конвертируешь. Сейв с тем же именем без `--force` не перезаписывается, а с `--force` старый файл
сначала копируется в `backups/`. Перед конвертацией закрой игру.
