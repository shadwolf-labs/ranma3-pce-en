"""Reliable 'run until the CPU executes address A with the expected code there' for the Geargrafx MCP."""
import json
from gg import frames, mem, text


def _status(g):
    return json.loads(text(g.rpc('tools/call', name='debug_get_status', arguments={}).get('content')))


def stop_at(g, addr, want=None, max_frames=3000):
    """set an execute breakpoint at addr, run until it is hit with `want` bytes mapped there (else continue)."""
    g.rpc('tools/call', name='set_breakpoint', arguments=dict(address='%04X' % addr, execute=True))
    try:
        for n in range(max_frames):
            g.rpc('tools/call', name='debug_step_frame', arguments=dict(frames=1, mode='sync'))
            st = _status(g)
            if st.get('at_breakpoint'):
                pc = int(str(st.get('pc', '0')).replace('$', ''), 16)
                if pc == addr and (want is None or bytes.fromhex(mem(g, 14, addr, len(want)).hex()) == want):
                    st['frames'] = n
                    return st
        raise RuntimeError('breakpoint %04X not reached' % addr)
    finally:
        g.rpc('tools/call', name='remove_breakpoint', arguments=dict(address='%04X' % addr))


def resume(g):
    g.rpc('tools/call', name='debug_continue', arguments={})
