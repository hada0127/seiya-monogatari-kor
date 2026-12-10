#!/usr/bin/env python3
"""Rewrite the disc CRC in a geargrafx desktop save state so it loads with the current Korean build.

Desktop states end with a 200-byte GG_SaveState_Header (magic, version, size, ..., rom_crc at +152) and,
from state version 41 on, the body stores the content CRC right after the 1-byte CD-ROM flag (offset 1).
The CRC is CRC32 of track-2 user data sectors 1..64. Anything else (older versions, libretro states,
size mismatch, CRCs that differ) is refused before writing.
Only meaningful for states taken before the modules in those sectors are (re)loaded from disc,
otherwise RAM keeps the old module code/glyphs.
usage: fixstate.py in.state out.state [track02_kor.bin]
"""
import struct
import sys
import zlib

MAGIC = 0x82190619  # GG_SAVESTATE_MAGIC (defines.h)
HDR = 200
CRC_AT = 152

src, dst = sys.argv[1:3]
t2 = open(sys.argv[3] if len(sys.argv) > 3 else 'temp/track02_kor.bin', 'rb').read()
st = bytearray(open(src, 'rb').read())
magic, version, size = struct.unpack_from('<III', st, len(st) - HDR)
if magic != MAGIC or size != len(st) or version < 41:
    sys.exit(f'unsupported state (magic {magic:#x}, version {version}, size {size}/{len(st)})')
foot = len(st) - HDR + CRC_AT
if st[1:5] != st[foot:foot + 4]:
    sys.exit('body and footer CRC differ; refusing')
new = zlib.crc32(t2[2048:65 * 2048]).to_bytes(4, 'little')
st[1:5] = new
st[foot:foot + 4] = new
open(dst, 'wb').write(st)
