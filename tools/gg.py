"""Minimal client for Geargrafx's MCP mode (Geargrafx.exe --mcp-stdio): start the emulator and call its tools.

    from gg import GG
    g = GG()                      # starts the emulator (its window opens)
    print(g.tools())              # names of the available tools
    g.call('tool_name', arg=...)  # returns the tool's result content
"""
import json, subprocess, threading, queue, os

EXE = r'C:\Users\you\Downloads\Geargrafx-1.8.7-desktop-windows-x64\Geargrafx.exe'

class GG:
    def __init__(self, exe=EXE):
        self.p = subprocess.Popen([exe, '--mcp-stdio'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, cwd=os.path.dirname(exe))
        self.q = queue.Queue(); self.id = 0
        threading.Thread(target=self._reader, daemon=True).start()
        self.rpc('initialize', protocolVersion='2024-11-05', capabilities={},
                 clientInfo=dict(name='gunbuster-tools', version='1'))
        self._send(dict(jsonrpc='2.0', method='notifications/initialized'))

    def _reader(self):
        for line in self.p.stdout:
            line = line.strip()
            if line:
                try: self.q.put(json.loads(line))
                except ValueError: pass

    def _send(self, msg):
        self.p.stdin.write((json.dumps(msg) + '\n').encode()); self.p.stdin.flush()

    def rpc(self, method, timeout=120, **params):
        self.id += 1; i = self.id
        self._send(dict(jsonrpc='2.0', id=i, method=method, params=params))
        while True:
            m = self.q.get(timeout=timeout)
            if m.get('id') == i:
                if 'error' in m: raise RuntimeError(m['error'])
                return m['result']

    def tools(self):
        return self.rpc('tools/list')['tools']

    def call(self, name, timeout=120, **args):
        r = self.rpc('tools/call', timeout=timeout, name=name, arguments=args)
        return r.get('content', r)

    def close(self):
        try: self.p.terminate()
        except Exception: pass

BIOS = r'D:\claude\macross eternal love song\[BIOS] TurboGrafx CD Super System Card (USA) (v3.0).pce'

def shot(g, path):
    """Save the current screen as a PNG file."""
    import base64
    for c in g.call('get_screenshot'):
        if c.get('type') == 'image':
            open(path, 'wb').write(base64.b64decode(c['data'])); return path
    raise RuntimeError('no image')

def text(res):
    return '\n'.join(c.get('text', '') for c in res if c.get('type') == 'text')

def frames(g, n):
    """Run n frames and wait for them."""
    return g.call('debug_step_frame', frames=n, mode='sync', timeout=600)

def press(g, button, hold=4, after=2):
    """Hold a pad button for `hold` frames, then release and run `after` frames."""
    g.call('controller_button', player=1, button=button, action='press'); frames(g, hold)
    g.call('controller_button', player=1, button=button, action='release'); frames(g, after)

def mem(g, area, offset, size):
    """Read memory; returns bytes. area: id from list_memory_areas."""
    import json, re
    t = text(g.call('read_memory', area=area, offset=f'{offset:X}', size=size))
    try:
        j = json.loads(t); h = j.get('data') or j.get('bytes') or j.get('hex')
        if isinstance(h, list): return bytes(int(x, 16) if isinstance(x, str) else x for x in h)
        return bytes.fromhex(re.sub(r'[^0-9a-fA-F]', '', h))
    except Exception:
        return t
