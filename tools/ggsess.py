"""Convenience session over GG_MCP."""
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
from ggmcp import GG_MCP

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


class Sess:
    def __init__(self, cue=None, state=None):
        self.g = GG_MCP()
        self.g.call('load_bios', file_path=os.path.join(ROOT, 'original/sys/syscard3.pce'), type='syscard')
        self.g.call('load_media', file_path=os.path.abspath(cue or os.path.join(ROOT, 'original/seiya.cue')))
        if state:
            self.g.call('load_state_file', file_path=os.path.abspath(state))

    def c(self, name, **kw):
        return self.g.call(name, **kw)

    def frames(self, n):
        while n > 0:
            k = min(n, 1000)
            self.g.call('debug_step_frame', frames=k, mode='sync')
            n -= k

    def tap(self, b, wait=20, hold=14):
        self.g.call('controller_button', player=1, button=b, action='press')
        self.frames(hold)
        self.g.call('controller_button', player=1, button=b, action='release')
        self.frames(wait)

    def shot(self, p):
        img = self.g.call('get_screenshot')
        if isinstance(img, list):
            img = [x for x in img if isinstance(x, bytes)][0]
        open(p, 'wb').write(img)

    def save(self, p):
        self.g.call('save_state_file', file_path=os.path.abspath(p))

    def load(self, p):
        self.g.call('load_state_file', file_path=os.path.abspath(p))

    def close(self):
        self.g.close()
