"""Field (module B) config-menu labels: SJIS "ロード\\文字速度" at sector 56 + $2AD, 00-terminated,
printed by the module's text engine. Written in place with the module-B encoder, padded with 00."""
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SEC = 2048


def load():
    return json.load(open(os.path.join(ROOT, 'trans/str/ko/cfgmenu.json'), encoding='utf-8'))


def chars():
    return {c for c in load()['ko'] if 0xAC00 <= ord(c) <= 0xD7A3}


def build(t2, enc):
    it = load()
    o = it['sec'] * SEC + int(it['at'], 16)
    old = it['ja'].replace('{n}', '\\').encode('shift_jis').replace(b'\\', b'\x5c') + b'\x00'
    assert bytes(t2[o:o + len(old)]) == old, bytes(t2[o:o + len(old)]).hex()
    data = enc.text(it['ko']) + b'\x00'
    assert len(data) <= len(old), (len(data), len(old))
    t2[o:o + len(old)] = data + bytes(len(old) - len(data))
    return f'config menu: {it["ko"]!r} {len(data)}/{len(old)} bytes'
