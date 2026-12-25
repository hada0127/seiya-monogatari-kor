"""temp/track02.bin = 2048-byte user data of data track 2 of the original image (input of every tool)."""
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
T2_OFF, T2_SECS = 9800784, 21016


def load():
    p = os.path.join(ROOT, 'temp/track02.bin')
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(os.path.join(ROOT, 'original/seiya.iso'), 'rb') as f:
            f.seek(T2_OFF)
            raw = f.read(T2_SECS * 2352)
        with open(p, 'wb') as f:
            f.write(b''.join(raw[i * 2352 + 16:i * 2352 + 2064] for i in range(T2_SECS)))
    return open(p, 'rb').read()
