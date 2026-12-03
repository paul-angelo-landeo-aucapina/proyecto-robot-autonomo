"""Minimal KiCad S-expression parser / printer (pure Python, no pcbnew)."""
import re
_tok = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))')


class Sym(str):
    pass


def parse(text):
    stack, cur = [], []
    pos, n = 0, len(text)
    while pos < n:
        m = _tok.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1):
            stack.append(cur)
            cur = []
        elif m.group(2):
            done = cur
            cur = stack.pop()
            cur.append(done)
        elif m.group(3) is not None:
            cur.append(m.group(3).replace('\\"', '"').replace('\\\\', '\\'))
        elif m.group(4) is not None:
            tok = m.group(4)
            cur.append(Sym(tok))
    return cur[0] if len(cur) == 1 else cur


def _fmt(x):
    if isinstance(x, list):
        return '(' + ' '.join(_fmt(i) for i in x) + ')'
    if isinstance(x, Sym):
        return str(x)
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        return ('%.4f' % x).rstrip('0').rstrip('.') or '0'
    return '"' + str(x).replace('\\', '\\\\').replace('"', '\\"') + '"'


def dumps(x):
    return _fmt(x)


def find(node, head):
    return [c for c in node if isinstance(c, list) and c and c[0] == head]


def find1(node, head):
    r = find(node, head)
    return r[0] if r else None
