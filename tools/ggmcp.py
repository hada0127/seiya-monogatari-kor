#!/usr/bin/env python3
"""Tiny MCP stdio client for Geargrafx (--mcp-stdio --headless). No window is opened."""
import base64
import json
import subprocess
from pathlib import Path

GG = Path(__file__).resolve().parent.parent / "temp/ggbin/server/geargrafx"


class GG_MCP:
    def __init__(self, exe=GG):
        self.p = subprocess.Popen([str(exe), "--mcp-stdio", "--headless", "--portable"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  text=True, bufsize=1)
        self.n = 0
        self.rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "seiya-kor", "version": "1"}})
        self.notify("notifications/initialized")

    def notify(self, method, params=None):
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()

    def rpc(self, method, params=None):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}}) + "\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line:
                raise RuntimeError("geargrafx exited")
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if msg.get("id") == self.n:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg["result"]

    def tools(self):
        return self.rpc("tools/list")["tools"]

    def call(self, name, **args):
        res = self.rpc("tools/call", {"name": name, "arguments": args})
        out = []
        for c in res.get("content", []):
            if c["type"] == "text":
                try:
                    out.append(json.loads(c["text"]))
                except ValueError:
                    out.append(c["text"])
            elif c["type"] == "image":
                out.append(base64.b64decode(c["data"]))
        if res.get("isError"):
            raise RuntimeError(out)
        return out[0] if len(out) == 1 else out

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(5)
        except Exception:
            self.p.kill()
