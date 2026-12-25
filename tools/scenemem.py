"""Free memory of the field scenes, where their glyphs live.

A scene package is loaded into banks $22da+0..+12 ($68-$74). Bank +1 is empty in most packages but is the song
buffer: script command %44 loads the PSG songs there. The glyphs therefore go into the padding after the data of
the other banks. The table lists padding that is zero in the package and was still zero in the running original
(text, menus, walking) in every scene; the build fails if a place is not zero on the disc.
Every region starts with a 16-byte header; the header of a scene's first region lists all of them for the
renderer (hangul.RENDER): [glyph count (0 = the rest), bank offset, address high byte] ...
"""
HEADER = 16

# scene (1-based): (bank offset, offset in the bank, size), ...
REGIONS = {
    1: ((6, 0x1200, 0x0e00), (4, 0x0a00, 0x0e00)),
    2: ((6, 0x0f00, 0x1100), (4, 0x0a00, 0x0e00)),
    3: ((4, 0x0a00, 0x0e00), (10, 0x1900, 0x0700)),
    4: ((6, 0x1300, 0x0d00), (4, 0x1000, 0x0800)),
    5: ((6, 0x1000, 0x1000), (4, 0x0f00, 0x0900)),
    6: ((4, 0x0e00, 0x0a00), (6, 0x1800, 0x0800), (10, 0x1d00, 0x0300)),
    7: ((6, 0x1400, 0x0c00), (4, 0x1000, 0x0800), (10, 0x1a00, 0x0600)),
    8: ((6, 0x0c00, 0x1400), (4, 0x1000, 0x0800)),
    9: ((4, 0x0600, 0x1200), (6, 0x1100, 0x0f00)),
    10: ((10, 0x0000, 0x2000),),
    11: ((10, 0x0000, 0x2000),),
    12: ((6, 0x1300, 0x0d00), (4, 0x0e00, 0x0a00)),
    13: ((6, 0x0b00, 0x1500),),
    14: ((10, 0x0000, 0x2000),),
    15: ((10, 0x0000, 0x2000),),
    16: ((10, 0x0000, 0x2000),),
    17: ((10, 0x0000, 0x2000),),
    18: ((4, 0x0a00, 0x0e00), (10, 0x1600, 0x0a00)),
    19: ((6, 0x0000, 0x2000),),
    20: ((5, 0x0500, 0x1b00),),
    21: ((4, 0x0d00, 0x0b00), (12, 0x1b00, 0x0500), (2, 0x1d00, 0x0300), (0, 0x1d00, 0x0300)),
    22: ((5, 0x1400, 0x0c00), (2, 0x1900, 0x0700)),
    23: ((4, 0x0300, 0x1500),),
    24: ((6, 0x0b00, 0x1500),),
    25: ((4, 0x0000, 0x1800),),
    26: ((6, 0x1200, 0x0e00), (4, 0x0a00, 0x0e00)),
    27: ((6, 0x0d00, 0x1300), (4, 0x0c00, 0x0c00)),
    28: ((6, 0x0900, 0x1700),),
    29: ((10, 0x0000, 0x2000),),
    30: ((6, 0x0000, 0x2000),),
    31: ((10, 0x0300, 0x1d00),),
    32: ((10, 0x0000, 0x2000),),
    33: ((6, 0x0100, 0x1f00),),
    34: ((6, 0x0000, 0x2000),),
    35: ((4, 0x0000, 0x1800),),
    36: ((10, 0x0000, 0x2000),),
    37: ((6, 0x0000, 0x2000),),
    38: ((6, 0x0000, 0x2000),),
    39: ((10, 0x0000, 0x2000),),
    40: ((10, 0x0000, 0x2000),),
    41: ((10, 0x0000, 0x2000),),
    42: ((10, 0x0000, 0x2000),),
    43: ((6, 0x0000, 0x2000),),
    44: ((10, 0x0900, 0x1700),),
    45: ((10, 0x0000, 0x2000),),
}


def place(scene, data):
    """[(offset in the package, bytes)] for the packed 16-byte glyphs of a scene."""
    parts, pos = [], 0
    for bank, off, size in REGIONS[scene]:
        assert off % 0x100 == 0 and size % 16 == 0
        part = data[pos:pos + min(255 * 16, size - HEADER)]
        parts.append((bank, off, part))
        pos += len(part)
        if pos == len(data):
            break
    if pos != len(data):
        raise ValueError(f'scene {scene}: {len(data) - pos} glyph bytes left over')
    return build(parts)


def build(parts):
    head = b''
    for i, (bank, off, part) in enumerate(parts):
        last = i == len(parts) - 1
        head += bytes([0 if last else len(part) // 16, bank, 0xC0 + (off >> 8)])
    assert len(head) <= HEADER
    return [(bank * 0x2000 + off, (head if i == 0 else b'').ljust(HEADER, b'\0') + part)
            for i, (bank, off, part) in enumerate(parts)]
