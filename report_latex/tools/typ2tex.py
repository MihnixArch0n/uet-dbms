"""Chuyển báo cáo Typst của Nhóm 02 sang dự án LaTeX (định dạng theo báo cáo mẫu).

Dùng: python3 typ2tex.py <thư mục report Typst> <thư mục LaTeX ra>
Chỉ xử lý những cú pháp Typst mà báo cáo của nhóm dùng.
"""
import os
import re
import sys

ROOT = sys.argv[1].rstrip('/') + '/'
OUTDIR = sys.argv[2].rstrip('/') + '/'

TEXTWIDTH_CM = 16.0


# ================================================================ bộ phân tích (giống typ2md)
class P:
    def __init__(self, s):
        self.s = s
        self.i = 0

    def peek(self, k=0):
        j = self.i + k
        return self.s[j] if j < len(self.s) else ''

    def eof(self):
        return self.i >= len(self.s)


def read_balanced(p, open_c, close_c):
    assert p.peek() == open_c, (p.s[p.i:p.i + 40])
    depth = 0
    start = p.i + 1
    in_str = False
    while True:
        c = p.peek()
        if c == '':
            raise ValueError('unbalanced ' + p.s[start - 1:start + 60])
        if c == '\\':
            p.i += 2
            continue
        if p.s.startswith('```', p.i):
            p.i = p.s.index('```', p.i + 3) + 3
            continue
        if c == '`' and open_c == '[':
            p.i = p.s.index('`', p.i + 1) + 1
            continue
        if c == '"' and open_c == '(':
            in_str = not in_str
        elif not in_str:
            if c in '([':
                depth += 1
            elif c in ')]':
                depth -= 1
                if depth == 0:
                    p.i += 1
                    return p.s[start:p.i - 1]
        p.i += 1


def split_args(body):
    out, cur, depth, i, in_str = [], '', 0, 0, False
    while i < len(body):
        c = body[i]
        if body.startswith('```', i):
            e = body.index('```', i + 3) + 3
            cur += body[i:e]
            i = e
            continue
        if c == '\\':
            cur += body[i:i + 2]
            i += 2
            continue
        if c == '`' and depth > 0:
            e = body.index('`', i + 1) + 1
            cur += body[i:e]
            i = e
            continue
        if c == '"' and depth == 0:
            in_str = not in_str
        if not in_str:
            if c in '([{':
                depth += 1
            elif c in ')]}':
                depth -= 1
            elif c == ',' and depth == 0:
                out.append(cur.strip())
                cur = ''
                i += 1
                continue
        cur += c
        i += 1
    if cur.strip():
        out.append(cur.strip())
    return out


def parse_args(body):
    pos, named = [], {}
    for a in split_args(body or ''):
        m = re.match(r'^([a-z][a-z-]*)\s*:\s*(.*)$', a, re.S)
        if m and not a.startswith('['):
            named[m.group(1)] = m.group(2).strip()
        else:
            pos.append(a)
    return pos, named


def parse_call(p):
    m = re.match(r'[A-Za-z_][\w.-]*', p.s[p.i:])
    if not m:
        return None
    name = m.group(0)
    while name.endswith('.') or name.endswith('-'):
        name = name[:-1]
    p.i += len(name)
    args = None
    trail = []
    if p.peek() == '(':
        args = read_balanced(p, '(', ')')
    while p.peek() == '[':
        trail.append(read_balanced(p, '[', ']'))
    return name, args, trail


def take_label(p):
    j = p.i
    while j < len(p.s) and p.s[j] in ' \t':
        j += 1
    m = re.match(r'<([A-Za-z0-9_:.-]+)>', p.s[j:])
    if m:
        p.i = j + m.end()
        return m.group(1)
    return None


def flatten(fn):
    s = open(ROOT + fn, encoding='utf-8').read()
    return re.sub(r'^[ \t]*#include "([^"]+)"[ \t]*$', lambda m: flatten(m.group(1)), s, flags=re.M)


# ================================================================ trạng thái
class St:
    mode = 'front'          # front | intro | body | appx
    labels = {}             # nhãn -> loại: chap | appx | sec | fig | tab | code
    short = None


# ================================================================ thoát ký tự
TEXT_ESC = {'&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}',
            '~': r'\textasciitilde{}', '^': r'\textasciicircum{}', '\\': r'\textbackslash{}'}
# Ký hiệu Unicode -> lệnh LaTeX (biên dịch được bằng cả pdfLaTeX và XeLaTeX)
SYMS = {'×': r'$\times$', '→': r'$\rightarrow$', '✓': r'$\checkmark$', '∈': r'$\in$', '∖': r'$\setminus$',
        '∪': r'$\cup$', '≥': r'$\geq$', '≤': r'$\leq$', '±': r'$\pm$', '≈': r'$\approx$', '−': r'$-$',
        'Δ': r'$\Delta$', '…': r'\ldots{}', '–': '--', '—': '---'}
TEXT_ESC.update(SYMS)


def esc_text(c):
    return TEXT_ESC.get(c, c)


def esc_code(s):
    out = []
    for c in s:
        if c == '\\':
            out.append(r'\textbackslash{}')
        elif c in '&%$#{}':
            out.append('\\' + c)
        elif c == '_':
            out.append(r'\_\allowbreak{}')
        elif c == '~':
            out.append(r'\textasciitilde{}')
        elif c == '^':
            out.append(r'\textasciicircum{}')
        elif c in SYMS:
            out.append(SYMS[c])
        elif c in '/|,':
            out.append(c + r'\allowbreak{}')
        elif c == '-':
            out.append(r'-{}')
        else:
            out.append(c)
    return ''.join(out)


def math_tex(m):
    m = re.sub(r'_"([^"]+)"', r'_{\\text{\1}}', m)
    m = re.sub(r'"([^"]+)"', r'\\text{\1}', m)
    return '$' + m.strip() + '$'


# ================================================================ bảng
def ncols_spec(spec):
    spec = spec.strip()
    if spec.startswith('('):
        return split_args(spec[1:-1])
    try:
        return ['auto'] * int(spec)
    except ValueError:
        return ['1fr']


def parse_align(spec, n):
    if not spec:
        return ['left'] * n
    spec = spec.strip()
    if spec.startswith('('):
        a = [x.strip() for x in split_args(spec[1:-1])]
        if all(re.match(r'^(left|right|center)', x) for x in a):
            return [x.split()[0].split('+')[0] for x in a] + ['left'] * (n - len(a))
        return ['left'] * n
    if re.match(r'^(left|right|center)', spec):
        return [spec.split('+')[0].strip()] * n
    return ['left'] * n


def cell_tex(arg):
    arg = arg.strip()
    if arg.startswith('table.cell'):
        q = P(arg)
        _, a, tr = parse_call(q)
        return conv(tr[0], inline=True).strip() if tr else ''
    return content_of(arg, inline=True).strip()


def plain_len(t):
    t = re.sub(r'\\[a-zA-Z]+\*?(\[[^\]]*\])?', '', t)
    t = re.sub(r'[{}]', '', t)
    return len(t)


def table_tex(args, caption=None, label=None, short=None):
    pos, named = parse_args(args)
    cols = ncols_spec(named.get('columns', '1'))
    n = len(cols)
    aligns = parse_align(named.get('align'), n)
    header = None
    cells = []
    for a in pos:
        if a.startswith('table.header'):
            q = P(a)
            _, hargs, _ = parse_call(q)
            header = [cell_tex(x) for x in split_args(hargs)]
        elif a.startswith('table.hline') or a.startswith('table.vline'):
            continue
        else:
            cells.append(cell_tex(a))
    rows = [cells[k:k + n] for k in range(0, len(cells), n)]
    rows = [r + [''] * (n - len(r)) for r in rows]

    # độ dài lớn nhất của từng cột, để quyết định auto -> l/r/c hay X
    allrows = ([header] if header else []) + rows
    maxlen = [max((plain_len(r[k]) for r in allrows), default=0) for k in range(n)]
    hasbreak = [any('\\newline' in r[k] for r in allrows) for k in range(n)]

    kinds = []                       # ('fix', cm) | ('fr', w) | ('auto',)
    for k, c in enumerate(cols):
        c = c.strip()
        m = re.match(r'^([\d.]+)cm$', c)
        if m:
            kinds.append(('fix', float(m.group(1))))
        elif c.endswith('fr'):
            kinds.append(('fr', float(c[:-2])))
        else:
            if maxlen[k] <= 22 and not hasbreak[k]:
                kinds.append(('auto',))
            else:
                kinds.append(('fr', 1.0))
    frs = [k[1] for k in kinds if k[0] == 'fr']
    tot = sum(frs)
    nX = len(frs)
    spec = []
    for k, kd in enumerate(kinds):
        al = aligns[k]
        if kd[0] == 'fix':
            letter = {'left': 'L', 'right': 'R', 'center': 'C'}[al]
            spec.append('%s{%.2fcm}' % (letter, kd[1] - 0.25))
        elif kd[0] == 'auto':
            spec.append({'left': 'l', 'right': 'r', 'center': 'c'}[al])
        else:
            h = kd[1] / tot * nX
            ra = {'left': r'\raggedright', 'right': r'\raggedleft', 'center': r'\centering'}[al]
            spec.append(r'>{\hsize=%.3f\hsize%s\arraybackslash}X' % (h, ra))
    colspec = ' '.join(spec)
    nrows = len(rows)
    long_table = nrows > 14
    env = 'xltabular' if long_table else ('tabularx' if nX else 'tabular')

    def row(r):
        return ' & '.join(r) + r' \\'
    hdr = row(['\\textbf{%s}' % h if not h.startswith('\\textbf') else h for h in header]) if header else None

    lines = []
    capline = ''
    if caption is not None:
        capline = r'\caption[{%s}]{%s}' % (short, caption) if short else r'\caption{%s}' % caption
        if label:
            capline += r'\label{%s}' % label
    small = r'\small' if n < 6 else (r'\footnotesize\setlength{\tabcolsep}{5pt}' if n < 8 else r'\footnotesize\setlength{\tabcolsep}{3.5pt}')
    if long_table:
        lines.append(r'{\renewcommand{\arraystretch}{1.22}' + small)
        lines.append(r'\begin{xltabular}{\linewidth}{%s}' % colspec)
        if capline:
            lines.append(capline + r' \\')
        lines.append(r'\toprule')
        if hdr:
            lines.append(hdr)
            lines.append(r'\midrule')
        lines.append(r'\endfirsthead')
        if caption is not None:
            lines.append(r'\multicolumn{%d}{l}{\textit{(tiếp theo)}} \\' % n)
        lines.append(r'\toprule')
        if hdr:
            lines.append(hdr)
            lines.append(r'\midrule')
        lines.append(r'\endhead')
        lines.append(r'\bottomrule')
        lines.append(r'\endlastfoot')
        lines.extend(row(r) for r in rows)
        lines.append(r'\end{xltabular}}')
        return '\n\n' + '\n'.join(lines) + '\n\n'
    if caption is not None:
        lines.append(r'\begin{table}[!htb]')
        lines.append(r'\centering')
        lines.append(capline)
    else:
        lines.append(r'\begin{center}')
    lines.append(r'\renewcommand{\arraystretch}{1.22}' + small)
    if env == 'tabular':
        lines.append(r'\begin{tabular}{%s}' % colspec)
    else:
        lines.append(r'\begin{tabularx}{\linewidth}{%s}' % colspec)
    lines.append(r'\toprule')
    if hdr:
        lines.append(hdr)
        lines.append(r'\midrule')
    lines.extend(row(r) for r in rows)
    lines.append(r'\bottomrule')
    lines.append(r'\end{%s}' % env)
    lines.append(r'\end{table}' if caption is not None else r'\end{center}')
    return '\n\n' + '\n'.join(lines) + '\n\n'


# ================================================================ hình, bảng, mã
def register(label, kind):
    if label:
        St.labels[label] = kind


def do_figure(args, label):
    pos, named = parse_args(args)
    body = pos[0].strip()
    cap = content_of(named.get('caption', '[]'), inline=True).strip()
    short = St.short
    St.short = None
    kind = named.get('kind', '').strip()
    if body.startswith('table('):
        q = P(body)
        _, targs, _ = parse_call(q)
        register(label, 'tab')
        return table_tex(targs, cap, label, short)
    if body.startswith('image('):
        ipos, inamed = parse_args(body[6:-1])
        register(label, 'fig')
        return image_tex(ipos[0].strip('"'), inamed.get('width'), cap, label, short)
    if kind == 'raw' or body.startswith('```') or body.startswith('block('):
        register(label, 'code')
        return code_tex(body, cap, label, short)
    return conv(body)


def image_tex(path, width, cap, label, short):
    if getattr(St, 'in_grid', False):
        fn = os.path.basename(path)
        capc = r'\caption[{%s}]{%s}' % (short, cap) if short else r'\caption{%s}' % cap
        lab = r'\label{%s}' % label if label else ''
        return '\\includegraphics[width=\\linewidth]{%s}\n%s%s\n' % (fn, capc, lab)
    w = 0.9
    if width and width.strip().endswith('%'):
        w = float(width.strip()[:-1]) / 100
    fn = os.path.basename(path)
    capc = r'\caption[{%s}]{%s}' % (short, cap) if short else r'\caption{%s}' % cap
    lab = r'\label{%s}' % label if label else ''
    return ('\n\n\\begin{figure}[!htb]\n\\centering\n\\includegraphics[width=%.2f\\linewidth]{%s}\n%s%s\n\\end{figure}\n\n'
            % (w, fn, capc, lab))


LANGS = {'sql': 'SQL', 'python': 'Python', 'py': 'Python', 'bash': 'bash', 'sh': 'bash', 'ini': '', 'yaml': '', 'cnf': ''}


def raw_parts(body):
    m = re.search(r'```(\w*)\n?(.*?)```', body, re.S)
    lang, code = m.group(1), m.group(2)
    code = re.sub(r'\n\s*$', '', code)
    lines = code.split('\n')
    ind = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    return lang, '\n'.join(l[ind:] for l in lines)


def code_tex(body, cap, label, short):
    lang, code = raw_parts(body)
    opts = []
    if LANGS.get(lang.lower(), ''):
        opts.append('language=%s' % LANGS[lang.lower()])
    if cap is not None:
        opts.append('caption={%s%s}' % ('[%s]' % short if short else '', cap))
    if label:
        opts.append('label={%s}' % label)
    need = '\\Needspace{%d\\baselineskip}\n' % (min(code.count('\n') + 1, 30) * 0.8 // 1 + 4)
    return '\n\n' + need + '\\begin{lstlisting}[%s]\n%s\n\\end{lstlisting}\n\n' % (','.join(opts), code)


def do_shot(args, label):
    pos, named = parse_args(args)
    cap = content_of(pos[1], inline=True).strip()
    short = St.short
    St.short = None
    register(label, 'fig')
    return image_tex(pos[0].strip('"'), named.get('w'), cap, label, short)


def do_code(args, label):
    pos, named = parse_args(args)
    cap = content_of(pos[1], inline=True).strip()
    short = St.short
    St.short = None
    register(label, 'code')
    return code_tex(pos[0], cap, label, short)


# ================================================================ tiêu đề
CMDS = {1: 'chapter', 2: 'section', 3: 'subsection', 4: 'subsubsection'}


def heading(level, text, label, numbered=True, outlined=True):
    cmd = CMDS[level]
    if numbered and St.mode in ('body', 'appx'):
        if level == 1:
            register(label, 'appx' if St.mode == 'appx' else 'chap')
        else:
            register(label, 'sec')
        out = '\\%s{%s}' % (cmd, text)
        if label:
            out += '\\label{%s}' % label
        pre = '\n\n\\clearpage\n' if level == 1 else '\n\n\\FloatBarrier\n\\Needspace{6\\baselineskip}\n'
        return pre + out + '\n\n'
    # tiêu đề không đánh số
    out = '\\%s*{%s}' % (cmd, text)
    if level > 1:
        out = '\\FloatBarrier\n\\Needspace{6\\baselineskip}\n' + out
    if level == 1:
        out = '\\clearpage\n\\phantomsection\n\\addcontentsline{toc}{chapter}{%s}\n%s\n\\markboth{%s}{%s}' % (text, out, text, text)
    elif outlined:
        out = '\\phantomsection\n%s\n\\addcontentsline{toc}{%s}{%s}' % (out, cmd, text)
    return '\n\n' + out + '\n\n'


# ================================================================ chuyển markup
def content_of(arg, inline=True):
    arg = arg.strip()
    if arg.startswith('['):
        return conv(arg[1:-1], inline=inline)
    if arg.startswith('"'):
        return ''.join(esc_text(c) for c in arg[1:-1])
    return conv('#' + arg, inline=inline)


def conv(s, inline=False):
    p = P(s)
    out = []
    bold = False
    ital = False
    line_start = True
    while not p.eof():
        c = p.peek()
        if line_start and not inline:
            j = p.i
            while j < len(s) and s[j] in ' \t':
                j += 1
            rest = s[j:]
            if rest.startswith('//'):
                e = s.find('\n', j)
                p.i = len(s) if e < 0 else e + 1
                continue
            m = re.match(r'(=+) (.*?)(?:\s*<([A-Za-z0-9_:.-]+)>)?\s*$', rest.split('\n')[0])
            if m:
                out.append(heading(len(m.group(1)), conv(m.group(2), inline=True).strip(), m.group(3)))
                e = s.find('\n', j)
                p.i = len(s) if e < 0 else e + 1
                continue
            m = re.match(r'(\+|-|\d+\.) ', rest)
            if m:
                ind = j - p.i
                typ = 'itemize' if m.group(1) == '-' else 'enumerate'
                out.append('\x00LI%d|%s\x00' % (ind, typ))
                p.i = j + len(m.group(0))
                line_start = False
                continue
            line_start = False
        if c == '\n':
            out.append('\n')
            p.i += 1
            line_start = True
            continue
        if s.startswith('//', p.i) and (p.i == 0 or s[p.i - 1] in ' \t'):
            e = s.find('\n', p.i)
            p.i = len(s) if e < 0 else e
            continue
        if s.startswith('```', p.i):
            e = s.index('```', p.i + 3) + 3
            out.append(code_tex(s[p.i:e], None, None, None))
            p.i = e
            continue
        if c == '`':
            e = s.index('`', p.i + 1)
            out.append(r'\texttt{%s}' % esc_code(s[p.i + 1:e]))
            p.i = e + 1
            continue
        if c == '\\':
            nx = p.peek(1)
            if nx in ' \n' or nx == '':
                out.append(r'\newline ' if inline else '\\\\\n')
                p.i += 2 if nx in '\n ' else 1
                continue
            out.append(esc_text(nx))
            p.i += 2
            continue
        if c == '$':
            e = s.index('$', p.i + 1)
            out.append(math_tex(s[p.i + 1:e]))
            p.i = e + 1
            continue
        if c in '*_' and p.i > 0 and s[p.i - 1].isalnum() and p.peek(1).isalnum():
            out.append(esc_text(c))
            p.i += 1
            continue
        if c == '*':
            out.append('}' if bold else r'\textbf{')
            bold = not bold
            p.i += 1
            continue
        if c == '_':
            out.append('}' if ital else r'\textit{')
            ital = not ital
            p.i += 1
            continue
        if c == '~':
            out.append('~')
            p.i += 1
            continue
        if c == '"':
            prev = s[p.i - 1] if p.i > 0 else ' '
            out.append('``' if (prev in ' \t\n([' or p.i == 0) else "''")
            p.i += 1
            continue
        if c == '@':
            m = re.match(r'@([A-Za-z0-9_:.-]*[A-Za-z0-9_-])', s[p.i:])
            if m:
                out.append('\x01REF:%s\x01' % m.group(1))
                p.i += m.end()
                continue
        if c == '<':
            m = re.match(r'<([A-Za-z0-9_:.-]+)>', s[p.i:])
            if m:
                p.i += m.end()
                continue
        if c == '#':
            p.i += 1
            if p.peek() == '[':
                inner = read_balanced(p, '[', ']')
                out.append(conv(inner, inline=inline))
                continue
            r = parse_call(p)
            if r is None:
                out.append(r'\#')
                continue
            out.append(call_tex(r, p, inline))
            continue
        out.append(esc_text(c))
        p.i += 1
    return ''.join(out)


def call_tex(r, p, inline):
    name, args, trail = r
    if name in ('set', 'show', 'let', 'import'):
        e = p.s.find('\n', p.i)
        p.i = len(p.s) if e < 0 else e
        return ''
    if name == 'v':
        return '\n\\vspace{%s}\n' % (args or '0pt').strip()
    if name == 'h':
        return '\\hspace{%s}' % (args or '0pt').strip()
    if name in ('pagebreak', 'colbreak', 'place') or name.startswith('counter'):
        return ''
    if name == 'grid':
        pos, named = parse_args(args or '')
        cells = [x for x in pos if x.strip().startswith('[')]
        St.in_grid = True
        parts = [conv(c.strip()[1:-1], inline=True).strip() for c in cells]
        St.in_grid = False
        w = 0.98 / max(len(parts), 1)
        body = '\\hfill\n'.join('\\begin{minipage}[b]{%.2f\\textwidth}\n\\centering\n%s\n\\end{minipage}\n' % (w, x) for x in parts)
        return '\n\n\\begin{figure}[!htb]\n\\centering\n' + body + '\\end{figure}\n\n'
    if name == 'figure':
        return do_figure(args, take_label(p))
    if name == 'shot':
        return do_shot(args, take_label(p))
    if name == 'code':
        return do_code(args, take_label(p))
    if name == 'table':
        return table_tex(args)
    if name == 'heading':
        pos, named = parse_args(args or '')
        level = int(named.get('level', '1'))
        numbered = named.get('numbering', '') != 'none'
        outlined = named.get('outlined', 'true') != 'false'
        text = conv(trail[0], inline=True).strip() if trail else content_of(pos[0])
        return heading(level, text, take_label(p), numbered, outlined)
    if name == 'link':
        pos, _ = parse_args(args)
        url = pos[0].strip('"')
        if trail:
            return r'\href{%s}{%s}' % (url, conv(trail[0], inline=True))
        return r'\url{%s}' % url
    if name == 'ref':
        return '\x01REF:%s\x01' % args.strip().strip('<>')
    if name == 'fcap':
        pos, _ = parse_args(args)
        St.short = content_of(pos[0], inline=True).strip()
        return content_of(pos[1], inline=True)
    if name == 'ref-item':
        return '\x02BIB%s\x02%s\x03' % (args.strip(), conv(trail[0], inline=True).strip())
    if name in ('align', 'par', 'block', 'pad', 'box', 'text', 'emph', 'strong'):
        body = conv(trail[0], inline=inline) if trail else ''
        if name == 'strong':
            return r'\textbf{%s}' % body.strip()
        if name == 'emph':
            return r'\textit{%s}' % body.strip()
        if name == 'align' and args and 'right' in args:
            lines = [l.strip() for l in body.strip().split('\n') if l.strip()]
            lines = [l[:-2].strip() if l.endswith('\\\\') else l for l in lines]
            return '\n\n\\begin{flushright}\n' + ' \\\\\n'.join(lines) + '\n\\end{flushright}\n\n'
        return body
    raise ValueError('Hàm chưa hỗ trợ: #%s(%s)' % (name, (args or '')[:60]))


# ================================================================ hậu xử lý danh sách
def lists(tex):
    out = []
    stack = []        # (indent, env)
    for line in tex.split('\n'):
        m = re.match(r'^\x00LI(\d+)\|(\w+)\x00(.*)$', line)
        if m:
            ind, env, rest = int(m.group(1)), m.group(2), m.group(3)
            while stack and stack[-1][0] > ind:
                out.append('\\end{%s}' % stack.pop()[1])
            if stack and stack[-1][0] == ind and stack[-1][1] != env:
                out.append('\\end{%s}' % stack.pop()[1])
            if not stack or stack[-1][0] < ind:
                out.append('\\begin{%s}' % env)
                stack.append((ind, env))
            out.append('  \\item ' + rest)
            continue
        if stack:
            if not line.strip():
                out.append(line)
                continue
            ind = len(line) - len(line.lstrip())
            if ind <= stack[-1][0]:
                while stack:
                    out.append('\\end{%s}' % stack.pop()[1])
        out.append(line)
    while stack:
        out.append('\\end{%s}' % stack.pop()[1])
    # bỏ dòng trống ngay trước \end{itemize} / \item
    res = '\n'.join(out)
    res = re.sub(r'\n\s*\n(\s*\\end\{(?:itemize|enumerate)\})', r'\n\1', res)
    res = re.sub(r'\n\s*\n(\s*\\item )', r'\n\1', res)
    return res


REFNAME = {'chap': 'Chương', 'appx': 'Phụ lục', 'sec': 'mục', 'fig': 'Hình', 'tab': 'Bảng', 'code': 'Đoạn mã'}


def resolve_refs(tex):
    def rep(m):
        lab = m.group(1)
        if lab not in St.labels:
            print('THIẾU NHÃN:', lab, file=sys.stderr)
            return lab
        return '%s~\\ref{%s}' % (REFNAME[St.labels[lab]], lab)
    return re.sub('\x01REF:([^\x01]+)\x01', rep, tex)


def tidy(tex):
    tex = re.sub(r'[ \t]+\n', '\n', tex)
    tex = re.sub(r'\n{3,}', '\n\n', tex)
    return tex.strip() + '\n'


# ================================================================ ghép
def front_abbrev():
    s = open(ROOT + 'bao_cao_tong_hop.typ', encoding='utf-8').read()
    a = s.index('#heading(level: 1, numbering: none)[Danh mục các từ viết tắt]')
    b = s.index('#heading(level: 1, numbering: none)[Danh mục hình vẽ]')
    return s[a:b]


def bibliography(raw):
    items = re.findall('\x02BIB(\\d+)\x02(.*?)\x03', raw, re.S)
    lines = ['\\clearpage', '\\phantomsection', '\\addcontentsline{toc}{chapter}{TÀI LIỆU THAM KHẢO}',
             '\\renewcommand{\\bibname}{Tài liệu tham khảo}', '\\begin{thebibliography}{99}', '']
    for n, body in items:
        lines.append('\\bibitem{ref%s}\n%s\n' % (n, re.sub(r'\s+', ' ', body).strip()))
    lines.append('\\end{thebibliography}')
    return '\n'.join(lines) + '\n'


def main():
    files = {}
    St.mode = 'front'
    files['cover/loi-cam-on-tom-tat.tex'] = conv(flatten('mo_dau_tom_tat.typ'))
    files['cover/viet-tat.tex'] = conv(front_abbrev())
    St.mode = 'intro'
    files['chapter/Chap0_MoDau.tex'] = conv(flatten('mo_dau.typ'))
    St.mode = 'body'
    for fn, out in [('ch1_postgresql.typ', 'Chap1_GioiThieuPostgreSQL'), ('ch2_co_che.typ', 'Chap2_CoCheDoBen'),
                    ('ch3_phuong_phap.typ', 'Chap3_PhuongPhap'), ('ch4_ket_qua.typ', 'Chap4_KetQua'),
                    ('ch5_ket_luan.typ', 'Chap5_KetLuan')]:
        files['chapter/%s.tex' % out] = conv(flatten(fn))
    St.mode = 'appx'
    files['appendix/PhuLuc.tex'] = conv(flatten('phu_luc.typ'))
    St.mode = 'front'
    files['chapter/TaiLieuThamKhao.tex'] = bibliography(conv(flatten('tai_lieu_tham_khao.typ')))
    for k, v in files.items():
        v = resolve_refs(lists(v))
        path = OUTDIR + k
        os.makedirs(os.path.dirname(path), exist_ok=True)
        open(path, 'w', encoding='utf-8').write(tidy(v))
        print('đã ghi', k)


main()
