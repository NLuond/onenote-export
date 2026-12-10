"""
OneNote-Export (.one -> HTML + Bilder)

Benutzung:
  * Doppelklick auf "OneNote exportieren.bat" (oder diese Datei) -> Dateiauswahl
  * oder .one-Datei auf die .bat ziehen
  * oder:  python onenote_export.py Datei.one [Zielordner]

Ergebnis (neben der .one-Datei):  <Name>_export/
  index.html      Alle Seiten: Layout-Ansicht (wie in OneNote, inkl. Handschrift) + Leseansicht
  seiten/*.html   Jede Seite einzeln
  bilder/         Alle Bilder ohne Duplikate; Ausdrucke scharf aus dem Original-PDF neu gerendert
  handschrift/    Handschrift (Ink) je Seite als SVG
  anhaenge/       Eingebettete Dateien / Original-PDFs der Ausdrucke
  for_claude/     Token-sparsame Leseversion fuer Claude (Text je Seite + Handschrift-Ausschnitte)
  daten.json      Strukturierte Rohdaten (maschinenlesbar)
Ordnernamen in der Sprache des Nutzers (de: seiten/bilder/handschrift/anhänge, en: pages/images/handwriting/attachments).
Nur Python-Standardbibliothek noetig.
"""
import hashlib
import html
import json
import os
import re
import struct
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from onestore import OneStore, ExtGUID, PropertySet  # noqa: E402
from i18n import t, lang, d, OLD_DIRS  # noqa: E402

PX = 48.0            # Pixel pro OneNote-Einheit (1/2 Zoll) bei 96 dpi
HIMETRIC = 1270.0    # HIMETRIC (1/100 mm) pro 1/2 Zoll
MIN_ORPHAN_BYTES = 5 * 1024

# ============================================================ Hilfsfunktionen


def u16(b):
    if not b:
        return ""
    if isinstance(b, str):
        return b
    return b.decode("utf-16-le", "replace").rstrip("\x00")


def f32(b, default=None):
    if isinstance(b, (bytes, bytearray)) and len(b) == 4:
        return struct.unpack("<f", b)[0]
    return default


def u32(b, default=None):
    if isinstance(b, (bytes, bytearray)) and len(b) == 4:
        return struct.unpack("<I", b)[0]
    if isinstance(b, int):
        return b
    return default


def filetime(b):
    if isinstance(b, (bytes, bytearray)) and len(b) == 8:
        v, = struct.unpack("<Q", b)
        if v:
            try:
                return datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=v // 10)
            except OverflowError:
                return None
    return None


def time32(b):
    v = u32(b)
    if v:
        return datetime(1980, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=v)
    return None


def fmt_dt(d):
    if not d:
        return ""
    return d.astimezone().strftime("%d.%m.%Y %H:%M")


def safe_name(s, maxlen=60):
    s = unicodedata.normalize("NFKC", s or "")
    s = re.sub(r"[^\w\s.-]", " ", s)          # nur Buchstaben, Ziffern, _ . -
    s = re.sub(r"[\s_]+", "_", s.strip())
    s = s.strip("._")
    return (s[:maxlen].rstrip("._")) or "ohne_titel"


def colorref(b):
    """COLORREF (R,G,B,flag) -> '#rrggbb' oder None (automatisch)."""
    if not isinstance(b, (bytes, bytearray)) or len(b) != 4:
        return None
    if b[3] == 0xFF or b == b"\xff\xff\xff\xff":
        return None
    return "#%02x%02x%02x" % (b[0], b[1], b[2])


def sniff_ext(data, fallback=""):
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if data[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return ".gif"
    if data[:2] == b"BM":
        return ".bmp"
    if data[:4] in (b"II*\x00", b"MM\x00*"):
        return ".tif"
    if data[:4] == b"%PDF":
        return ".pdf"
    if data[:4] == b"\x01\x00\x00\x00" and data[40:44] == b" EMF":
        return ".emf"
    if data[:4] == b"\xd7\xcd\xc6\x9a":
        return ".wmf"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    if data[:2] == b"PK":
        return fallback or ".zip"
    return fallback or ".bin"


IMAGE_EXT = {".png", ".jpg", ".gif", ".bmp", ".webp", ".tif"}

# ============================================================ Formeln (Office Math -> LaTeX)

GREEK = {
    "α": r"\alpha", "β": r"\beta", "γ": r"\gamma", "δ": r"\delta", "ε": r"\varepsilon", "ϵ": r"\epsilon",
    "ζ": r"\zeta", "η": r"\eta", "θ": r"\theta", "ϑ": r"\vartheta", "ι": r"\iota", "κ": r"\kappa",
    "λ": r"\lambda", "μ": r"\mu", "ν": r"\nu", "ξ": r"\xi", "π": r"\pi", "ρ": r"\rho", "σ": r"\sigma",
    "τ": r"\tau", "υ": r"\upsilon", "φ": r"\varphi", "ϕ": r"\phi", "χ": r"\chi", "ψ": r"\psi",
    "ω": r"\omega", "Γ": r"\Gamma", "Δ": r"\Delta", "Θ": r"\Theta", "Λ": r"\Lambda", "Ξ": r"\Xi",
    "Π": r"\Pi", "Σ": r"\Sigma", "Φ": r"\Phi", "Ψ": r"\Psi", "Ω": r"\Omega",
}
SYM = {
    "⋅": r"\cdot ", "·": r"\cdot ", "×": r"\times ", "÷": r"\div ", "−": "-", "→": r"\to ", "←": r"\leftarrow ",
    "⇒": r"\Rightarrow ", "⇔": r"\Leftrightarrow ", "≈": r"\approx ", "≠": r"\neq ", "≤": r"\le ",
    "≥": r"\ge ", "∞": r"\infty ", "±": r"\pm ", "∓": r"\mp ", "ⅆ": r"\mathrm{d}", "∂": r"\partial ",
    "∈": r"\in ", "∉": r"\notin ", "∀": r"\forall ", "∃": r"\exists ", "∑": r"\sum ", "∏": r"\prod ",
    "∫": r"\int ", "√": r"\sqrt ", "°": r"^{\circ}", "≡": r"\equiv ", "∝": r"\propto ", "∠": r"\angle ",
    "⊥": r"\perp ", "∥": r"\parallel ", "∪": r"\cup ", "∩": r"\cap ", "⊂": r"\subset ", "⊆": r"\subseteq ",
    "ℝ": r"\mathbb{R}", "ℕ": r"\mathbb{N}", "ℤ": r"\mathbb{Z}", "ℚ": r"\mathbb{Q}", "ℂ": r"\mathbb{C}",
    "…": r"\ldots ", "⋯": r"\cdots ", "∘": r"\circ ", "′": "'", "″": "''", "ℏ": r"\hbar ", "∇": r"\nabla ",
    "⁡": "", "⁢": "", "⁣": ",", "⁤": "", "​": "", "{": r"\{", "}": r"\}",
    "%": r"\%", "#": r"\#", "&": "&", "~": r"\sim ", "⟨": r"\langle ", "⟩": r"\rangle ", "∖": r"\setminus ",
    " ": " ", " ": r"\,", " ": r"\;", " ": r"\;", " ": r"\quad ",
}
FUNCS = {"sin", "cos", "tan", "cot", "sec", "csc", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh",
         "ln", "log", "exp", "lim", "max", "min", "sup", "inf", "det", "deg", "dim", "gcd", "arg", "lg"}
ACCENT = {0x0307: r"\dot", 0x0308: r"\ddot", 0x0302: r"\hat", 0x20D7: r"\vec", 0x0303: r"\tilde",
          0x0304: r"\bar", 0x0305: r"\overline", 0x0301: r"\acute", 0x0300: r"\grave", 0x030C: r"\check",
          0x0306: r"\breve", 0x20DB: r"\dddot"}
NARY = {0x222B: r"\int", 0x222C: r"\iint", 0x222D: r"\iiint", 0x222E: r"\oint", 0x2211: r"\sum",
        0x220F: r"\prod", 0x2210: r"\coprod", 0x22C3: r"\bigcup", 0x22C2: r"\bigcap"}
BRACKET = {40: "(", 41: ")", 91: "[", 93: "]", 123: r"\{", 125: r"\}", 124: "|", 0x2016: r"\|",
           0x27E8: r"\langle", 0x27E9: r"\rangle", 0x230A: r"\lfloor", 0x230B: r"\rfloor",
           0x2308: r"\lceil", 0x2309: r"\rceil"}


def latex_char(c):
    if c in SYM:
        return SYM[c]
    n = unicodedata.normalize("NFKC", c)
    if n in GREEK:
        return GREEK[n] + " "
    if n in SYM:
        return SYM[n]
    if n == "\\":
        return r"\backslash "
    if n == "_":
        return r"\_"
    if n == "^":
        return r"\hat{}"
    if n == "$":
        return r"\$"
    return n


class MathObj:
    __slots__ = ("kind", "props", "args")

    def __init__(self, kind, props):
        self.kind, self.props, self.args = kind, props, [[]]


def parse_math(chars):
    """chars: Liste (zeichen, runprops). Liefert Baum aus str und MathObj."""
    root = []
    stack = []
    cur = root
    for ch, rp in chars:
        if ch == "﷐":
            kind = u32(rp.get("0x1400344F"), 0) if rp else 0
            obj = MathObj(kind, rp or {})
            cur.append(obj)
            stack.append((obj, cur))
            cur = obj.args[0]
        elif ch == "﷮" and stack:
            obj = stack[-1][0]
            obj.args.append([])
            cur = obj.args[-1]
        elif ch == "﷯" and stack:
            obj, parent = stack.pop()
            cur = parent
        else:
            cur.append(ch)
    return root


def seq_latex(seq):
    out = []
    buf = ""

    def flush():
        nonlocal buf
        if buf:
            out.append(text_latex(buf))
            buf = ""
    for it in seq:
        if isinstance(it, str):
            buf += it
        else:
            flush()
            out.append(obj_latex(it))
    flush()
    return "".join(out)


def text_latex(s):
    # Funktionsnamen erkennen
    norm = "".join(unicodedata.normalize("NFKC", c) if not (c in SYM or unicodedata.normalize("NFKC", c) in GREEK) else c for c in s)
    res = []
    i = 0
    while i < len(norm):
        m = re.match(r"(arcsin|arccos|arctan|sinh|cosh|tanh|sin|cos|tan|cot|ln|log|exp|lim|max|min|det)(?![a-zA-Z])", norm[i:])
        if m and (i == 0 or not norm[i - 1].isalpha()):
            res.append("\\" + m.group(1) + " ")
            i += len(m.group(1))
            continue
        res.append(latex_char(norm[i]))
        i += 1
    return "".join(res)


def grp(x):
    return "{" + x + "}"


def obj_latex(o):
    a = [seq_latex(x) for x in o.args]
    a0 = a[0] if a else ""
    k = o.kind
    ch = u32(o.props.get("0x10003453"), 0) if o.props.get("0x10003453") is not None else 0
    ch2 = o.props.get("0x10003454")
    ch2 = u32(ch2, 0) if ch2 is not None else None
    if k == 16:   # Bruch
        return r"\frac" + grp(a0) + grp(a[1] if len(a) > 1 else "")
    if k == 26:   # schraeger Bruch
        return a0 + "/" + (a[1] if len(a) > 1 else "")
    if k == 31:   # hoch
        return grp(a0) + "^" + grp(a[1] if len(a) > 1 else "")
    if k == 29:   # tief
        return grp(a0) + "_" + grp(a[1] if len(a) > 1 else "")
    if k == 30:   # tief+hoch
        return grp(a0) + "_" + grp(a[1] if len(a) > 1 else "") + "^" + grp(a[2] if len(a) > 2 else "")
    if k == 18:   # links tief+hoch
        return "{}_" + grp(a0) + "^" + grp(a[1] if len(a) > 1 else "") + grp(a[2] if len(a) > 2 else "")
    if k in (13, 14):  # Klammern
        op = BRACKET.get(ch, "(") if ch else "("
        if ch2 is None:
            cl = {"(": ")", "[": "]", r"\{": r"\}", "|": "|", r"\|": r"\|", r"\langle": r"\rangle",
                  r"\lfloor": r"\rfloor", r"\lceil": r"\rceil"}.get(op, ")")
        else:
            cl = BRACKET.get(ch2, ".") if ch2 else "."
        sep = r" \mid " if k == 14 else ""
        inner = (", " if k == 14 else "").join(a) if k == 14 else "".join(a)
        return r"\left" + op + " " + inner + r" \right" + cl + sep[:0]
    if k == 17:   # Funktion
        name = a0.strip()
        arg = a[1] if len(a) > 1 else ""
        plain = re.sub(r"[\\{} ]", "", name)
        if plain in FUNCS and not name.startswith("\\"):
            name = "\\" + plain
        elif not name.startswith("\\") and re.fullmatch(r"[A-Za-z]{2,}", plain or ""):
            name = r"\operatorname{" + plain + "}"
        return name + " " + arg
    if k == 19:   # untere Grenze (lim)
        base = a0.strip()
        if re.sub(r"[\\ ]", "", base) in FUNCS:
            return "\\" + re.sub(r"[\\ ]", "", base) + "_" + grp(a[1] if len(a) > 1 else "")
        return r"\underset" + grp(a[1] if len(a) > 1 else "") + grp(a0)
    if k == 33:   # obere Grenze
        return r"\overset" + grp(a[1] if len(a) > 1 else "") + grp(a0)
    if k == 21:   # n-aer (Integral, Summe)
        op = NARY.get(ch or 0x222B, r"\int")
        lo = a[0] if len(a) > 0 else ""
        hi = a[1] if len(a) > 1 else ""
        body = a[2] if len(a) > 2 else ""
        s = op
        if lo.strip():
            s += "_" + grp(lo)
        if hi.strip():
            s += "^" + grp(hi)
        return s + " " + body
    if k == 25:   # Wurzel
        if len(a) >= 2:
            deg, base = a[0], a[1]
            return (r"\sqrt[" + deg + "]" if deg.strip() else r"\sqrt") + grp(base)
        return r"\sqrt" + grp(a0)
    if k == 10:   # Akzent
        return ACCENT.get(ch, r"\hat") + grp(a0)
    if k == 23:
        return r"\overline" + grp(a0)
    if k == 32:
        return r"\underline" + grp(a0)
    if k == 12:
        return r"\boxed" + grp(a0)
    if k == 15:   # Gleichungsarray
        return r"\begin{aligned}" + r" \\ ".join(a) + r"\end{aligned}"
    if k == 20:   # Matrix
        return r"\begin{matrix}" + " & ".join(a) + r"\end{matrix}"
    if k == 27:   # Stapel
        return r"\genfrac{}{}{0pt}{}" + grp(a0) + grp(a[1] if len(a) > 1 else "")
    if k == 28:   # Klammer ueber/unter
        return r"\underbrace" + grp(a0) if ch in (0x23DF, 0x23B5) else r"\overbrace" + grp(a0)
    return "".join(a)


def math_to_latex(chars):
    s = seq_latex(parse_math(chars))
    s = re.sub(r"[ ]{2,}", " ", s).strip()
    return s

# ============================================================ Text eines Absatzes


STYLE_KEYS = ("Bold", "Italic", "Underline", "Strikethrough", "Superscript", "Subscript", "Font",
              "FontSize", "FontColor", "Highlight", "Hyperlink", "Hidden", "MathFormatting", "WzHyperlinkUrl")


def style_of(obj):
    d = {}
    if obj is None or not obj.props:
        return d
    for k in STYLE_KEYS:
        v = obj.get(k)
        if v is not None:
            d[k] = v
    return d


def paragraph_segments(sp, rt):
    """RichTextOENode -> (Liste von Segmenten, paragraph_style_id).
    Segment: dict(t=text|math|br, text, style, url)"""
    p = rt.props
    raw = p.get("RichEditTextUnicode")
    if raw is not None:
        text = raw.decode("utf-16-le", "surrogatepass") if isinstance(raw, bytes) else ""
    else:
        raw = p.get("TextExtendedAscii")
        text = raw.decode("cp1252", "replace") if isinstance(raw, bytes) else ""
    text = text.rstrip("\x00")
    pstyle_obj = sp.get(p.get("ParagraphStyle"))
    pstyle = style_of(pstyle_obj)
    style_id = u16(pstyle_obj.get("ParagraphStyleId")) if pstyle_obj else ""
    idx = p.get("TextRunIndex")
    idx = list(struct.unpack("<%dI" % (len(idx) // 4), idx)) if idx else []
    fmts = p.get("TextRunFormatting") or []
    rdata = p.get("TextRunData") or []
    # Zeichen in UTF-16-Einheiten zaehlen
    chars = []
    unit = 0
    run = 0
    # Python-Zeichen iterieren (surrogatpaare bleiben zusammen)
    try:
        text = text.encode("utf-16-le", "surrogatepass").decode("utf-16-le")
    except UnicodeDecodeError:
        pass
    for c in text:
        while run < len(idx) and unit >= idx[run]:
            run += 1
        chars.append((c, run))
        unit += 2 if ord(c) > 0xFFFF else 1
    run_styles = []
    nruns = max(len(idx) + 1, len(fmts), 1)
    for r in range(nruns):
        st = dict(pstyle)
        if r < len(fmts):
            st.update(style_of(sp.get(fmts[r])))
        rd = rdata[r].props if r < len(rdata) and isinstance(rdata[r], PropertySet) else {}
        run_styles.append((st, rd))

    has_link_flags = any(st.get("Hyperlink") for st, _ in run_styles)

    def is_math(r):
        st, rd = run_styles[min(r, len(run_styles) - 1)]
        return bool(st.get("MathFormatting")) or "0x1400344F" in rd

    segs = []
    i = 0
    n = len(chars)
    link_url = None
    while i < n:
        c, r = chars[i]
        st, rd = run_styles[min(r, len(run_styles) - 1)]
        # Hyperlink-Feldcode: ﷟HYPERLINK "url"
        if c == "﷟":
            rest = "".join(ch for ch, _ in chars[i:i + 2100])
            m = re.match(r'﷟HYPERLINK\s+"([^"]*)"', rest)
            if m:
                link_url = m.group(1)
                i += len(m.group(0))
                continue
            i += 1
            continue
        if is_math(r):
            j = i
            zone = []
            while j < n and is_math(chars[j][1]):
                ch, rr = chars[j]
                zone.append((ch, run_styles[min(rr, len(run_styles) - 1)][1]))
                j += 1
            plain = "".join(ch for ch, _ in zone if ch not in "﷐﷮﷯")
            segs.append(dict(t="math", text=plain, latex=math_to_latex(zone), style=st))
            i = j
            continue
        j = i
        buf = []
        while j < n and chars[j][1] == r and chars[j][0] != "﷟":
            buf.append(chars[j][0])
            j += 1
        s = "".join(buf)
        url = st.get("WzHyperlinkUrl")
        url = u16(url) if url else None
        if st.get("Hyperlink") and link_url:
            url = link_url
        elif not st.get("Hyperlink"):
            # Ohne Hyperlink-Markierung im Absatz gilt der Link fuer das naechste sichtbare Textstueck,
            # sonst nur fuer markierte Stuecke. Danach endet er.
            if link_url and not url and s.strip() and not has_link_flags:
                url = link_url
            if s.strip():
                link_url = None
        if st.get("Hidden"):
            i = j
            continue
        parts = re.split(r"(\x0b|\r\n|\r|\n)", s)
        for part in parts:
            if part in ("\x0b", "\r\n", "\r", "\n"):
                segs.append(dict(t="br"))
            elif part:
                segs.append(dict(t="text", text=part, style=st, url=url))
        i = j
    return segs, style_id

# ============================================================ Seitenmodell


class Ctx:
    def __init__(self, store, sp, media, page_no):
        self.store, self.sp, self.media, self.page_no = store, sp, media, page_no
        self.strokes = []          # (punkte[(x,y) in HIMETRIC seitenabsolut], stil)
        self.ink_words = []   # (erkannter Text, {Strich-IDs})
        self.img_counter = 0
        self.attachments = []


def pos(o):
    return (f32(o.get("OffsetFromParentHoriz"), 0.0) or 0.0, f32(o.get("OffsetFromParentVert"), 0.0) or 0.0)


def decode_ink_path(data):
    vals = []
    i = 0
    n = len(data)
    while i < n:
        v = 0
        sh = 0
        while i < n:
            b = data[i]
            i += 1
            v |= (b & 0x7F) << sh
            sh += 7
            if not b & 0x80:
                break
        vals.append(-(v >> 1) if v & 1 else v >> 1)
    return vals


X_GUID = "598a6a8f-52c0-4ba0-93af-af357411a561"
Y_GUID = "b53f9f75-04e0-4498-a7ee-c30dbb5a9011"


def read_ink(ctx, cont, ox, oy):
    sp = ctx.sp
    data = sp.get(cont.get("0x20003415"))
    if data is None:
        return 0
    sx = f32(cont.get("0x14001C46"), 1.0) or 1.0
    sy = f32(cont.get("0x14001C47"), 1.0) or 1.0
    cx, cy = pos(cont)
    bx = (ox + cx) * HIMETRIC
    by = (oy + cy) * HIMETRIC
    count = 0
    for sid in data.get("0x24003416") or []:
        st = sp.get(sid)
        if st is None or st.get("0x1C00340B") is None:
            continue
        pr = sp.get(st.get("0x20003409"))
        dims = []
        if pr is not None and pr.get("0x1C00340A"):
            d = pr.get("0x1C00340A")
            import uuid as _u
            for k in range(0, len(d) - 31, 32):
                dims.append(str(_u.UUID(bytes_le=bytes(d[k:k + 16]))))
        nd = len(dims) or 2
        v = decode_ink_path(st.get("0x1C00340B"))
        if not v:
            continue
        cnt = v[0]
        pts = v[1:1 + cnt]
        N = len(pts) // nd
        if N == 0:
            continue
        xi = dims.index(X_GUID) if X_GUID in dims else 0
        yi = dims.index(Y_GUID) if Y_GUID in dims else 1
        xs, ys = pts[xi * N:(xi + 1) * N], pts[yi * N:(yi + 1) * N]
        ax = ay = 0
        out = []
        for dx, dy in zip(xs, ys):
            ax += dx
            ay += dy
            out.append((bx + ax * sx, by + ay * sy))
        style = {"color": "#000000", "w": 50.0, "h": 50.0, "hl": False, "alpha": 1.0}
        if pr is not None:
            c = pr.get("0x1400340F")
            if isinstance(c, bytes) and len(c) == 4:
                style["color"] = "#%02x%02x%02x" % (c[0], c[1], c[2])
            style["w"] = f32(pr.get("0x1400340C"), 50.0) or 50.0
            style["h"] = f32(pr.get("0x1400340D"), style["w"]) or style["w"]
            rop = pr.get("0x0C003413")
            tr = pr.get("0x0C003414")
            if rop == 9:
                style["hl"] = True
            if isinstance(tr, int) and tr:
                style["alpha"] = max(0.15, 1.0 - tr / 255.0)
        ctx.strokes.append((out, style, sid))
        count += 1
    return count


def walk_outline_elements(ctx, oe_ids, level, ox, oy, blocks):
    """Wandelt OutlineElements in Bloecke um (Absatz, Tabelle, Bild, Datei, Liste)."""
    sp = ctx.sp
    for oid in oe_ids or []:
        oe = sp.get(oid)
        if oe is None:
            continue
        if oe.type == "OutlineGroup":
            walk_outline_elements(ctx, oe.get("ElementChildNodes"), level, ox, oy, blocks)
            continue
        if oe.type != "OutlineElementNode":
            add_content(ctx, oe, level, ox, oy, blocks, None)
            continue
        lst = None
        for ln in oe.get("ListNodes") or []:
            lo = sp.get(ln)
            if lo is not None:
                fmt = u16(lo.get("NumberListFormat"))
                body = fmt[1:] if fmt else ""
                numbered = not (len(body) <= 1 and not body.isdigit()) or "�" in body
                lst = dict(numbered=numbered, fmt=body)
        first = True
        for cid in oe.get("ContentChildNodes") or []:
            co = sp.get(cid)
            if co is None:
                continue
            add_content(ctx, co, level, ox, oy, blocks, lst if first else None)
            first = False
        if first and lst:   # leerer Listenpunkt
            blocks.append(dict(kind="para", level=level, segs=[], list=lst, style_id=""))
        walk_outline_elements(ctx, oe.get("ElementChildNodes"), level + 1, ox, oy, blocks)


def add_content(ctx, co, level, ox, oy, blocks, lst):
    sp = ctx.sp
    if co.type == "RichTextOENode":
        segs, sid = paragraph_segments(sp, co)
        blocks.append(dict(kind="para", level=level, segs=segs, list=lst, style_id=sid,
                           sb=f32(co.get("ParagraphSpaceBefore"), 0.0) or 0.0,
                           sa=f32(co.get("ParagraphSpaceAfter"), 0.0) or 0.0))
    elif co.type == "TableNode":
        rows = []
        for rid in co.get("ElementChildNodes") or []:
            ro = sp.get(rid)
            if ro is None:
                continue
            cells = []
            for cid in ro.get("ElementChildNodes") or []:
                ce = sp.get(cid)
                cb = []
                if ce is not None:
                    walk_outline_elements(ctx, ce.get("ElementChildNodes"), 0, ox, oy, cb)
                cells.append(dict(blocks=cb, shade=colorref(ce.get("CellShadingColor")) if ce else None))
            rows.append(cells)
        widths = co.get("TableColumnWidths")
        cw = []
        if isinstance(widths, bytes) and widths:
            n = widths[0]
            cw = [struct.unpack_from("<f", widths, 1 + 4 * k)[0] for k in range(n) if 1 + 4 * k + 4 <= len(widths)]
        blocks.append(dict(kind="table", level=level, rows=rows, borders=bool(co.get("TableBordersVisible")), colw=cw, list=lst))
    elif co.type == "ImageNode":
        im = image_info(ctx, co)
        im.update(kind="image", level=level, list=lst)
        blocks.append(im)
    elif co.type == "EmbeddedFileNode":
        fi = embedded_info(ctx, co)
        fi.update(kind="file", level=level, list=lst)
        blocks.append(fi)
    elif co.type == "0x00060014":   # Ink im Text
        read_ink(ctx, co, ox, oy)
    else:
        blocks.append(dict(kind="unknown", level=level, type=co.type, list=lst))


def image_info(ctx, im):
    sp = ctx.sp
    ctx.img_counter += 1
    fname = u16(im.get("ImageFilename"))
    pc = sp.get(im.get("PictureContainer"))
    wpc = sp.get(im.get("WebPictureContainer14"))
    pick = pc or wpc
    if pc is not None and wpc is not None:
        pc_ext = ctx.media.probe_ext(pc)
        wpc_ext = ctx.media.probe_ext(wpc)
        if pc_ext not in (IMAGE_EXT | {".emf", ".wmf"}) and wpc_ext in (IMAGE_EXT | {".emf", ".wmf"}):
            pick = wpc
            ctx.media.mark_used(pc)
        else:
            ctx.media.mark_used(wpc)
    media = None
    if pick is not None and pick.file_ref:
        media = ctx.media.add(pick, "bild", ctx.page_no, fname or t("c_image"), pick.ext)
    src_pdf = None
    po = sp.get(im.get("0x200035C1"))
    if po is not None and po.file_ref:
        base = re.sub(r"_\d+(\.pdf)$", r"\1", fname or "Ausdruck.pdf", flags=re.I)
        src_pdf = ctx.media.add(po, "anhang", ctx.page_no, base, po.ext or ".pdf")
    video = None
    for cid in im.get("ContentChildNodes") or []:
        vo = sp.get(cid)
        if vo is not None and vo.get("0x1C0035F3"):
            video = u16(vo.get("0x1C0035F3"))
    ocr = im.get("RichEditTextUnicode")
    ocr = u16(ocr).strip() if ocr else ""
    x, y = pos(im)
    # angezeigte Groesse (LayoutMax*) – PictureWidth/Height ist die Originalgroesse
    w = f32(im.get("LayoutMaxWidth")) or f32(im.get("PictureWidth"))
    h = f32(im.get("LayoutMaxHeight")) or f32(im.get("PictureHeight"))
    return dict(media=media, filename=fname, alt=u16(im.get("ImageAltText")).strip(), ocr=ocr,
                background=bool(im.get("IsBackground")), x=x, y=y, w=w, h=h, pdf=src_pdf, video=video,
                printpage=u32(im.get("DisplayedPageNumber")))


def embedded_info(ctx, eo):
    sp = ctx.sp
    name = u16(eo.get("EmbeddedFileName")) or "Datei"
    fc = sp.get(eo.get("EmbeddedFileContainer"))
    media = None
    if fc is not None and fc.file_ref:
        media = ctx.media.add(fc, "anhang", ctx.page_no, name, os.path.splitext(name)[1] or fc.ext)
    x, y = pos(eo)
    return dict(media=media, name=name, source=u16(eo.get("SourceFilepath")), x=x, y=y)


def ink_recognition(ctx, page):
    sp = ctx.sp
    root = sp.get(page.get("0x200035D7"))
    paras = []
    if root is None:
        return paras
    for pid in root.get("0x240035D9") or []:
        po = sp.get(pid)
        if po is None:
            continue
        lines = []
        for lid in po.get("0x240035D9") or []:
            lo = sp.get(lid)
            if lo is None:
                continue
            words = []
            for wid in lo.get("0x240035D9") or []:
                wo = sp.get(wid)
                if wo is None:
                    continue
                alts = u16(wo.get("0x1C0035DA")).split("\x00") if wo.get("0x1C0035DA") else []
                alts = [a for a in alts if a]
                if alts:
                    words.append(alts[0])
                    ids = set()
                    d = wo.get("0x1C0035DF")
                    if isinstance(d, bytes):
                        import uuid as _u
                        for k in range(0, len(d) - 19, 20):
                            ids.add(ExtGUID(_u.UUID(bytes_le=bytes(d[k:k + 16])), struct.unpack_from("<I", d, k + 16)[0]))
                    ctx.ink_words.append((alts[0], ids))
            if words:
                lines.append(" ".join(words))
        if lines:
            paras.append(lines)
    return paras


def build_page(store, gosid, media, page_no):
    sp = store.spaces[gosid]
    meta = sp.root(2)
    manifest = sp.root(1)
    pg = dict(no=page_no, id=str(gosid.guid), title="", level=1, created=None, modified=None,
              author="", elements=[], strokes=[], ink_text=[], conflict=False, warnings=[])
    if meta is not None:
        pg["title"] = u16(meta.get("CachedTitleString")).strip()
        pg["level"] = u32(meta.get("PageLevel"), 1) or 1
        pg["created"] = filetime(meta.get("TopologyCreationTimeStamp"))
        pg["conflict"] = meta.type == "ConflictPageMetaData"
    rm = sp.root(4)
    if rm is not None:
        pg["modified"] = filetime(rm.get("LastModifiedTimeStamp"))
    page = None
    if manifest is not None:
        for cid in manifest.get("ContentChildNodes") or []:
            o = sp.get(cid)
            if o is not None and o.type == "PageNode":
                page = o
                break
    if page is None:
        pg["warnings"].append("Kein Seiteninhalt gefunden")
        return pg
    pg["author"] = u16(page.get("Author"))
    pg["width"] = f32(page.get("PageWidth"))
    pg["height"] = f32(page.get("PageHeight"))
    ctx = Ctx(store, sp, media, page_no)
    title_blocks = []
    for tid in page.get("StructureElementChildNodes") or []:
        to = sp.get(tid)
        if to is None or to.type != "TitleNode":
            continue
        tx, ty = pos(to)
        for oid in to.get("ElementChildNodes") or []:
            ol = sp.get(oid)
            if ol is None:
                continue
            ox, oy = pos(ol)
            blocks = []
            walk_outline_elements(ctx, ol.get("ElementChildNodes"), 0, tx + ox, ty + oy, blocks)
            title_blocks.append(dict(kind="outline", title=True, x=tx + ox, y=ty + oy,
                                     w=f32(ol.get("LayoutMaxWidth")), blocks=blocks))
    if len(title_blocks) > 1:   # Titel, Datum, Uhrzeit untereinander
        merged = dict(title_blocks[0])
        merged["blocks"] = [b for tb in title_blocks for b in tb["blocks"]]
        merged["w"] = max(tb.get("w") or 0 for tb in title_blocks) or None
        title_blocks = [merged]
    pg["elements"].extend(title_blocks)
    ink_count = 0
    for eid in page.get("ElementChildNodes") or []:
        el = sp.get(eid)
        if el is None:
            continue
        x, y = pos(el)
        if el.type == "OutlineNode":
            blocks = []
            walk_outline_elements(ctx, el.get("ElementChildNodes"), 0, x, y, blocks)
            pg["elements"].append(dict(kind="outline", title=False, x=x, y=y,
                                       w=f32(el.get("LayoutMaxWidth")), maxh=f32(el.get("LayoutMaxHeight")), blocks=blocks))
        elif el.type == "ImageNode":
            im = image_info(ctx, el)
            im["kind"] = "image"
            pg["elements"].append(im)
        elif el.type == "EmbeddedFileNode":
            fi = embedded_info(ctx, el)
            fi["kind"] = "file"
            pg["elements"].append(fi)
        elif el.type == "0x00060014":
            ink_count += read_ink(ctx, el, 0.0, 0.0)
        else:
            pg["elements"].append(dict(kind="unknown", type=el.type, x=x, y=y))
    # Titeltext aus Titel-Outline (genauer als CachedTitleString)
    if title_blocks and not pg["title"]:
        pg["title"] = plain_text(title_blocks[0]["blocks"][:1]).strip()
    pg["title_date"] = ""
    if title_blocks:
        bl = title_blocks[0]["blocks"]
        if len(bl) > 1:
            pg["title_date"] = " ".join(plain_text([b]).strip() for b in bl[1:] if b.get("kind") == "para").strip()
    pg["strokes"] = ctx.strokes
    pg["ink_text"] = ink_recognition(ctx, page)
    pg["ink_words"] = ctx.ink_words
    return pg


def plain_text(blocks):
    out = []
    for b in blocks:
        if b.get("kind") == "para":
            out.append("".join(s.get("text", "") if s["t"] != "br" else "\n" for s in b["segs"]))
        elif b.get("kind") == "table":
            for r in b["rows"]:
                out.append(" | ".join(plain_text(c["blocks"]) for c in r))
    return "\n".join(out)

# ============================================================ Medienverwaltung


class Media:
    def __init__(self, store, outdir):
        self.store = store
        self.outdir = outdir
        self.by_hash = {}     # sha -> info
        self.by_guid = {}     # file guid -> info
        self.used_guids = set()
        self.names = set()
        self.dupes = 0
        self.missing = 0
        self.vector = []      # EMF/WMF -> werden zusaetzlich als PNG gespeichert

    def _guid(self, ref):
        m = re.search(r"\{([0-9A-Fa-f-]{36})\}", ref or "")
        if not m:
            return None
        import uuid
        return uuid.UUID(m.group(1))

    def mark_used(self, obj):
        if obj is not None and getattr(obj, "file_ref", None):
            g = self._guid(obj.file_ref)
            if g is not None:
                self.used_guids.add(g)

    def probe_ext(self, obj):
        if obj is None or not getattr(obj, "file_ref", None):
            return None
        g = self._guid(obj.file_ref)
        if g is None or g not in self.store.file_data:
            return None
        data = self.store.file_bytes(g)
        if not data:
            return ""
        return sniff_ext(data, (obj.ext or "").lower())

    def add(self, obj, kind, page_no, name, ext):
        g = self._guid(obj.file_ref)
        if g is None or g not in self.store.file_data:
            return None
        self.used_guids.add(g)
        if g in self.by_guid:
            info = self.by_guid[g]
            info["refs"] += 1
            return info
        data = self.store.file_bytes(g)
        if not data:
            info = dict(path=None, size=0, missing=True, is_image=False, ext=ext, refs=1, kind=kind, dims=None)
            self.by_guid[g] = info
            self.missing += 1
            return info
        sha = hashlib.sha256(data).hexdigest()
        if sha in self.by_hash:
            self.dupes += 1
            info = self.by_hash[sha]
            info["refs"] += 1
            self.by_guid[g] = info
            return info
        real_ext = sniff_ext(data, (ext or "").lower())
        stem = os.path.splitext(name)[0] if name else kind
        folder = d("images") if kind == "bild" else (d("attachments") if kind == "anhang" else d("unused"))
        if kind == "anhang":
            fname = safe_name(stem, 80) + real_ext
        else:
            fname = "S%02d_%s%s" % (page_no, safe_name(stem, 50), real_ext)
        base, e = os.path.splitext(fname)
        k = 2

        def taken(fn):
            st = os.path.splitext(fn)[0]
            keys = [fn] + ([st + ".png"] if e in (".emf", ".wmf") else []) + ([st + ".emf", st + ".wmf"] if e == ".png" else [])
            return any((folder + "/" + x).lower() in self.names for x in keys)
        while taken(fname):
            fname = "%s_%d%s" % (base, k, e)
            k += 1
        self.names.add((folder + "/" + fname).lower())
        if e in (".emf", ".wmf"):
            self.names.add((folder + "/" + os.path.splitext(fname)[0] + ".png").lower())
        path = os.path.join(self.outdir, folder, fname)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(data)
        info = dict(path=folder + "/" + fname, size=len(data), sha256=sha, ext=real_ext,
                    is_image=real_ext in IMAGE_EXT, refs=1, kind=kind, dims=image_size(data))
        if real_ext in (".emf", ".wmf"):
            info["original"] = info["path"]
            self.vector.append(info)
        self.by_hash[sha] = info
        self.by_guid[g] = info
        return info

    def convert_vector(self):
        """EMF/WMF koennen Browser nicht anzeigen -> mit Windows-Bordmitteln (GDI+) als PNG speichern."""
        if not self.vector or os.name != "nt":
            return
        import subprocess
        lines = ["Add-Type -AssemblyName System.Drawing"]
        for info in self.vector:
            src = os.path.join(self.outdir, info["original"])
            dst = os.path.splitext(src)[0] + ".png"
            lines.append("try{$i=[System.Drawing.Image]::FromFile('%s');$b=New-Object System.Drawing.Bitmap($i.Width,$i.Height);"
                         "$g=[System.Drawing.Graphics]::FromImage($b);$g.Clear([System.Drawing.Color]::White);"
                         "$g.DrawImage($i,0,0,$i.Width,$i.Height);$b.Save('%s',[System.Drawing.Imaging.ImageFormat]::Png);"
                         "$g.Dispose();$b.Dispose();$i.Dispose()}catch{}" % (src.replace("'", "''"), dst.replace("'", "''")))
        try:
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ";".join(lines)],
                           timeout=60, capture_output=True)
        except Exception:
            return
        for info in self.vector:
            png = os.path.splitext(info["original"])[0] + ".png"
            full = os.path.join(self.outdir, png)
            if os.path.exists(full) and os.path.getsize(full) > 0:
                with open(full, "rb") as fh:
                    info["dims"] = image_size(fh.read(32))
                info["path"], info["ext"], info["is_image"] = png, ".png", True

    def orphans(self):
        """Dateien im Datenspeicher, die auf keiner aktuellen Seite verwendet werden."""
        res = []
        skipped_small = 0
        for g, (off, ln) in self.store.file_data.items():
            if g in self.used_guids:
                continue
            data = self.store.file_bytes(g)
            sha = hashlib.sha256(data).hexdigest()
            if sha in self.by_hash:
                continue
            if ln < MIN_ORPHAN_BYTES:
                skipped_small += 1
                continue

            class _O:
                file_ref = "{%s}" % g
            info = self.add(_O, "orphan", 0, "unbenutzt", sniff_ext(data))
            if info:
                res.append(info)
        return res, skipped_small


def image_size(data):
    try:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return struct.unpack(">II", data[16:24])
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return struct.unpack("<HH", data[6:10])
        if data[:2] == b"BM":
            w, h = struct.unpack("<ii", data[18:26])
            return (w, abs(h))
        if data[:3] == b"\xff\xd8\xff":
            i = 2
            while i < len(data) - 9:
                if data[i] != 0xFF:
                    i += 1
                    continue
                m = data[i + 1]
                if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", data[i + 5:i + 9])
                    return (w, h)
                ln, = struct.unpack(">H", data[i + 2:i + 4])
                i += 2 + ln
    except struct.error:
        pass
    return None

# ============================================================ Links

from urllib.parse import unquote as _unquote
PAGE_INDEX = {}   # normalisierter Seitentitel -> Seite (fuer onenote:-Links)


def _tnorm(t):
    return re.sub(r"[^0-9a-zA-ZäöüÄÖÜß]", "", unicodedata.normalize("NFKC", t or "")).lower()


def page_link(url, kind):
    """onenote:#Seitentitel&section-id=... -> Link auf die exportierte Seite (falls in diesem Abschnitt)."""
    if not url or not url.lower().startswith("onenote:"):
        return None
    m = re.match(r"onenote:[^#]*#([^&]*)", url)
    if not m:
        return None
    key = _tnorm(_unquote(m.group(1)))
    pg = PAGE_INDEX.get(key)
    if pg is None:
        for k, v in PAGE_INDEX.items():   # Titel in Links sind manchmal gekuerzt
            if key and len(key) >= 12 and k.startswith(key):
                pg = v
                break
    if pg is None:
        return None
    return pg["html"]


def reading_order(elements):
    """Titel zuerst, dann nach Position (oben -> unten, links -> rechts)."""
    titles = [e for e in elements if e.get("title")]
    rest = [e for e in elements if not e.get("title")]
    rest.sort(key=lambda e: (round(e.get("y") or 0, 1), e.get("x") or 0))
    return titles + rest


# ============================================================ Ausgabe: Handschrift-SVG


def ink_bounds(strokes):
    xs0 = ys0 = 1e18
    xs1 = ys1 = -1e18
    for stroke in strokes:
        pts, st = stroke[0], stroke[1]
        pad = max(st["w"], st["h"])
        for x, y in pts:
            if x < xs0:
                xs0 = x
            if x > xs1:
                xs1 = x
            if y < ys0:
                ys0 = y
            if y > ys1:
                ys1 = y
        xs0 -= 0
    return xs0, ys0, xs1, ys1


def write_ink_svg(path, strokes, W, H):
    """W,H in OneNote-Einheiten (1/2 Zoll). Koordinaten in HIMETRIC."""
    vw, vh = int(W * HIMETRIC) + 1, int(H * HIMETRIC) + 1
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" '
             'fill="none" stroke-linecap="round" stroke-linejoin="round">\n' % (vw, vh, int(W * PX), int(H * PX))]
    # Textmarker zuerst (liegen unter dem Stift)
    order = sorted(range(len(strokes)), key=lambda i: 0 if strokes[i][1]["hl"] else 1)
    groups = {}
    for i in order:
        pts, st = strokes[i][0], strokes[i][1]
        if not pts:
            continue
        key = (st["color"], round(max(st["w"], st["h"]) if st["hl"] else (st["w"] + st["h"]) / 2), st["hl"], round(st["alpha"], 2))
        d = ["M%d %d" % (round(pts[0][0]), round(pts[0][1]))]
        px, py = round(pts[0][0]), round(pts[0][1])
        if len(pts) == 1:
            d.append("l0 0")
        else:
            seg = []
            for x, y in pts[1:]:
                x, y = round(x), round(y)
                seg.append("%d %d" % (x - px, y - py))
                px, py = x, y
            d.append("l" + " ".join(seg))
        groups.setdefault(key, []).append("".join(d))
    for (color, w, hl, alpha), ds in groups.items():
        extra = ' stroke-opacity="%.2f"' % (0.45 if hl else alpha) if hl or alpha < 1 else ""
        cap = ' stroke-linecap="square"' if hl else ""
        parts.append('<path stroke="%s" stroke-width="%d"%s%s d="%s"/>\n' % (color, max(w, 10), extra, cap, " ".join(ds)))
    parts.append("</svg>\n")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(parts))

# ============================================================ Ausgabe: HTML


def h(s):
    return html.escape(s or "", quote=True)


def css_style(st):
    css = []
    if st.get("Bold"):
        css.append("font-weight:bold")
    if st.get("Italic"):
        css.append("font-style:italic")
    deco = []
    if st.get("Underline"):
        deco.append("underline")
    if st.get("Strikethrough"):
        deco.append("line-through")
    if deco:
        css.append("text-decoration:" + " ".join(deco))
    fnt = u16(st.get("Font")) if st.get("Font") else ""
    if fnt:
        css.append("font-family:'%s',sans-serif" % fnt.replace("'", ""))
    fs = st.get("FontSize")
    if isinstance(fs, int) and fs:
        css.append("font-size:%.1fpt" % (fs / 2.0))
    c = colorref(st.get("FontColor"))
    if c:
        css.append("color:" + c)
    hl = colorref(st.get("Highlight"))
    if hl:
        css.append("background:" + hl)
    return ";".join(css)


def html_segs(segs):
    out = []
    for s in segs:
        if s["t"] == "br":
            out.append("<br>")
        elif s["t"] == "math":
            if s["latex"]:
                out.append('<span class="math" title="%s">\\(%s\\)</span>' % (h(s["text"]), h(s["latex"])))
        else:
            t = h(s["text"])
            st = s.get("style", {})
            if st.get("Superscript"):
                t = "<sup>" + t + "</sup>"
            if st.get("Subscript"):
                t = "<sub>" + t + "</sub>"
            css = css_style(st)
            if css:
                t = '<span style="%s">%s</span>' % (css, t)
            if s.get("url"):
                t = '<a href="%s"%s>%s</a>' % (h(page_link(s["url"], "html") or s["url"]), "" if page_link(s["url"], "html") else ' target="_blank"', t)
            out.append(t)
    return "".join(out) or "&#8203;"


def html_blocks(blocks):
    out = []
    i = 0
    while i < len(blocks):
        b = blocks[i]
        k = b["kind"]
        lv = b.get("level", 0)
        pad = ' style="margin-left:%.2fem"' % (lv * 1.6) if lv else ""
        if k == "para":
            sid = (b.get("style_id") or "").lower()
            body = html_segs(b["segs"])
            if b.get("list"):
                tag = "ol" if b["list"]["numbered"] else "ul"
                items = []
                j = i
                while j < len(blocks) and blocks[j]["kind"] == "para" and blocks[j].get("list") and \
                        blocks[j].get("level", 0) == lv and blocks[j]["list"]["numbered"] == b["list"]["numbered"]:
                    items.append("<li>%s</li>" % html_segs(blocks[j]["segs"]))
                    j += 1
                out.append("<%s%s>%s</%s>" % (tag, pad, "".join(items), tag))
                i = j
                continue
            if re.fullmatch(r"h[1-6]", sid):
                out.append("<%s%s>%s</%s>" % (sid, pad, body, sid))
            elif sid == "code":
                out.append("<pre%s>%s</pre>" % (pad, body))
            elif sid in ("quote", "cite"):
                out.append("<blockquote%s>%s</blockquote>" % (pad, body))
            else:
                sp_css = ""
                if b.get("sb") or b.get("sa"):
                    sp_css = "margin-top:%.1fpx;margin-bottom:%.1fpx" % ((b.get("sb") or 0) * PX, (b.get("sa") or 0) * PX)
                if sp_css:
                    pad = (pad[:-1] + ";" if pad else ' style="') + sp_css + '"'
                out.append("<p%s>%s</p>" % (pad, body))
        elif k == "table":
            rows = []
            for r in b["rows"]:
                cells = []
                for c in r:
                    sh = ' style="background:%s"' % c["shade"] if c.get("shade") else ""
                    cells.append("<td%s>%s</td>" % (sh, html_blocks(c["blocks"])))
                rows.append("<tr>%s</tr>" % "".join(cells))
            cls = "tbl" + ("" if b.get("borders") else " noborder")
            cols = "".join('<col style="width:%dpx">' % int(w * PX) for w in b.get("colw") or [])
            out.append('<table class="%s"%s><colgroup>%s</colgroup>%s</table>' % (cls, pad, cols, "".join(rows)))
        elif k == "image":
            out.append(html_image_inline(b, pad))
        elif k == "file":
            out.append(html_file(b, pad))
        i += 1
    return "".join(out)


def html_image_inline(b, pad=""):
    m = b.get("media")
    extra = ""
    if b.get("video"):
        extra += '<div class="cap">🎬 <a href="%s" target="_blank">%s</a></div>' % (h(b["video"]), h(b["video"]))
    if not m or m.get("missing"):
        if b.get("w") and b.get("h"):
            pad = (pad[:-1] + ";" if pad else ' style="') + 'width:%dpx;min-height:%dpx"' % (b["w"] * PX, b["h"] * PX)
        return '<div%s class="missing">[%s – %s]%s</div>%s' % (
            pad, h(b.get("filename") or "Bild"), t("h_missing"),
            ("<br><small>%s%s</small>" % (t("h_img_textin"), h(b["ocr"][:300]))) if b.get("ocr") else "", extra)
    w = ' width="%d"' % int(b["w"] * PX) if b.get("w") else ""
    if m["is_image"]:
        return '<div%s><img src="%s"%s loading="lazy" alt="%s" title="%s"></div>%s' % (
            pad, h(m["path"]), w, h(b.get("alt") or b.get("filename")), h(b.get("filename")), extra)
    return '<div%s class="missing"><a href="%s">%s (%s, %s)</a></div>%s' % (
        pad, h(m["path"]), h(b.get("filename") or m["path"]), m["ext"], t("h_nobrowser"), extra)


def html_file(b, pad=""):
    if b.get("media"):
        return '<div%s class="file">📎 <a href="%s">%s</a></div>' % (pad, h(b["media"]["path"]), h(b["name"]))
    return '<div%s class="file">📎 %s (%s)</div>' % (pad, h(b["name"]), t("h_filemissing"))


def page_extent(pg):
    W = (pg.get("width") or 16.0)
    H = (pg.get("height") or 20.0)
    for el in pg["elements"]:
        x, y = el.get("x") or 0, el.get("y") or 0
        w = el.get("w") or 0
        hh = el.get("h") or 0
        W = max(W, x + w + 0.5)
        H = max(H, y + hh + 0.5)
    if pg.get("strokes"):
        x0, y0, x1, y1 = ink_bounds(pg["strokes"])
        W = max(W, x1 / HIMETRIC + 0.5)
        H = max(H, y1 / HIMETRIC + 0.5)
    return W, H


def page_layout_html(pg):
    W, H = pg["extent"]
    parts = ['<div class="canvas" style="width:%dpx;height:%dpx">' % (W * PX, H * PX)]
    els = sorted(pg["elements"], key=lambda e: (0 if e.get("background") else 1))
    for el in els:
        x, y = (el.get("x") or 0) * PX, (el.get("y") or 0) * PX
        k = el["kind"]
        if k == "image":
            m = el.get("media")
            w = (el.get("w") or 0) * PX
            hh = (el.get("h") or 0) * PX
            size = "width:%dpx;height:%dpx;" % (w, hh) if w and hh else ""
            if m and m.get("is_image"):
                parts.append('<img class="abs%s" style="left:%dpx;top:%dpx;%s" src="%s" loading="lazy" title="%s">' % (
                    " bg" if el.get("background") else "", x, y, size, h(m["path"]), h(el.get("filename"))))
            elif m and not m.get("missing"):
                parts.append('<div class="abs missing" style="left:%dpx;top:%dpx;%s"><a href="%s">%s (%s, %s)</a></div>' % (
                    x, y, size, h(m["path"]), h(el.get("filename") or m["path"]), h(m["ext"]), t("h_nobrowser")))
            else:
                parts.append('<div class="abs missing" style="left:%dpx;top:%dpx;%s">%s – %s</div>' % (
                    x, y, size, h(el.get("filename") or "Bild"), t("h_missing")))
            if el.get("video"):
                parts.append('<div class="abs cap" style="left:%dpx;top:%dpx">🎬 <a href="%s" target="_blank">Video</a></div>' % (
                    x, y + hh + 2, h(el["video"])))
        elif k == "outline":
            w = (el.get("w") or 0) * PX
            parts.append('<div class="abs outline%s" style="left:%dpx;top:%dpx;%s">%s</div>' % (
                " title" if el.get("title") else "", x, y, "width:%dpx;" % w if w else "", html_blocks(el["blocks"])))
        elif k == "file":
            parts.append('<div class="abs" style="left:%dpx;top:%dpx">%s</div>' % (x, y, html_file(el)))
    if pg.get("ink_svg"):
        parts.append('<img class="abs ink" style="left:0;top:0;width:%dpx;height:%dpx" src="%s" loading="lazy">' % (
            W * PX, H * PX, h(pg["ink_svg"])))
    parts.append("</div>")
    return "".join(parts)


def page_read_html(pg):
    out = []
    for el in reading_order(pg["elements"]):
        if el.get("title"):
            continue
        k = el["kind"]
        if k == "outline":
            out.append('<div class="flow">%s</div>' % html_blocks(el["blocks"]))
        elif k == "image":
            out.append('<div class="flow">%s' % html_image_inline(dict(el, w=None)))
            if el.get("pdf"):
                out.append('<div class="cap">' + t("h_printout") + ' <a href="%s">%s</a>%s</div>' % (
                    h(el["pdf"]["path"]), h(os.path.basename(el["pdf"]["path"])),
                    t("h_printpage", el["printpage"]) if el.get("printpage") else ""))
            if el.get("ocr"):
                out.append('<details class="ocr"><summary>' + t("h_ocr") + '</summary><pre>%s</pre></details>' % h(el["ocr"]))
            out.append("</div>")
        elif k == "file":
            out.append(html_file(el))
    if pg.get("ink_text"):
        out.append('<details class="ocr"><summary>' + t("h_inkrec") + '</summary><pre>%s</pre></details>'
                   % h("\n\n".join("\n".join(p) for p in pg["ink_text"])))
    return "".join(out)


HTML_HEAD = """<!DOCTYPE html>
<html lang="%(lang)s"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>%(title)s</title>
<script>window.MathJax={tex:{inlineMath:[['\\\\(','\\\\)']]},svg:{fontCache:'global'},startup:{pageReady:function(){return MathJax.startup.defaultPageReady().then(function(){if(window.fit)fit();});}}};</script>
<script async src="https://cdn.jsdelivr.net/npm/mathjax@3/es5/tex-svg.js"></script>
<style>
:root{--side:290px}
*{box-sizing:border-box}
body{margin:0;font-family:"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Ubuntu,Arial,sans-serif;background:#eceff3;color:#1d1d1f}
#side{position:fixed;left:0;top:0;bottom:0;width:var(--side);overflow:auto;background:#fff;border-right:1px solid #d5d9e0;padding:14px 10px}
#side h1{font-size:17px;margin:0 6px 4px}
#side .sub{font-size:12px;color:#666;margin:0 6px 10px}
#side a{display:block;color:#222;text-decoration:none;padding:4px 6px;border-radius:5px;font-size:13.5px;line-height:1.3}
#side a:hover{background:#eef2ff}
#side a.l2{padding-left:20px}#side a.l3{padding-left:34px}#side a.l4{padding-left:48px}
#side .tools{margin:8px 6px 12px;display:flex;gap:6px;flex-wrap:wrap}
button{font:inherit;font-size:12.5px;padding:5px 9px;border:1px solid #c3c8d2;background:#f7f8fa;border-radius:6px;cursor:pointer}
button.on{background:#3b5bdb;color:#fff;border-color:#3b5bdb}
#main{margin-left:var(--side);padding:18px 22px 80px}
.page{background:#fff;border-radius:8px;box-shadow:0 1px 4px rgba(0,0,0,.12);margin:0 auto 34px;padding:16px 20px;max-width:1400px}
.page>header h2{margin:0 0 2px;font-size:22px}
.page>header .meta{font-size:12.5px;color:#666;margin-bottom:10px}
.page>header .meta a{color:#666}
.fit{position:relative;overflow:hidden}
.canvas{position:relative;transform-origin:0 0;background:#fff}
.abs{position:absolute}
.canvas img.abs{display:block}
.canvas img.ink{pointer-events:none}
.outline{font-family:Calibri,sans-serif;font-size:11pt;line-height:normal}
.outline p{margin:0}
.outline.title{font-size:20pt;width:max-content !important;max-width:none}
.outline ul,.outline ol{margin:0;padding-left:1.4em}
table.tbl{border-collapse:collapse;margin:2px 0}
table.tbl td{border:1px solid #9aa3ad;padding:1px 4px;vertical-align:top}
table.noborder td{border:1px dashed #e0e0e0}
.missing{background:#fff3cd;border:1px dashed #d4a72c;padding:6px;font-size:12px}
.cap{font-size:12px;color:#555;margin:2px 0 8px}
.file{margin:4px 0}
.view-read .layout{display:none}.view-layout .read{display:none}
.read .flow{margin:0 0 12px;font-size:15px;line-height:1.45}
.read .flow img{max-width:100%%;height:auto;border:1px solid #e1e4e8}
.read p{margin:0 0 6px}
details.ocr{font-size:13px;margin:4px 0 10px}
details.ocr pre{white-space:pre-wrap;background:#f6f8fa;padding:8px;border-radius:6px;font-family:inherit}
.noink img.ink{display:none}
.single #main{margin:0}.topbar{position:sticky;top:0;z-index:5;background:#fff;border-bottom:1px solid #d5d9e0;padding:8px 16px;font-size:14px}
.topbar a{margin-right:14px}.topbar .tools{float:right;display:flex;gap:6px}
@media print{#side{display:none}#main{margin:0}.page{box-shadow:none;page-break-after:always}}
</style></head>
"""

HTML_SCRIPT = """
<script>
function measure(c){ if(!c.dataset.w){c.dataset.w=parseFloat(c.style.width);c.dataset.h=parseFloat(c.style.height);}
  var w=+c.dataset.w, hh=+c.dataset.h;
  for(var i=0;i<c.children.length;i++){var e=c.children[i]; if(e.classList.contains('ink'))continue;
    w=Math.max(w,e.offsetLeft+Math.max(e.offsetWidth,e.scrollWidth)+10); hh=Math.max(hh,e.offsetTop+Math.max(e.offsetHeight,e.scrollHeight)+10);}
  c.style.width=w+'px'; c.style.height=hh+'px'; return [w,hh];}
function fit(){document.querySelectorAll('.fit').forEach(function(f){
  var c=f.firstElementChild; c.style.transform='none'; var m=measure(c); var w=m[0], hh=m[1];
  var avail=f.parentElement.clientWidth-2; var s=Math.min(1,avail/w);
  c.style.transform='scale('+s+')'; f.style.height=(hh*s)+'px'; f.style.width=(w*s)+'px';});}
function view(v){document.body.classList.remove('view-read','view-layout');document.body.classList.add('view-'+v);
  document.getElementById('bL').classList.toggle('on',v=='layout');document.getElementById('bR').classList.toggle('on',v=='read');
  localStorage.setItem('onview',v);fit();}
function ink(){document.body.classList.toggle('noink');document.getElementById('bI').classList.toggle('on');}
var _t;function refit(){clearTimeout(_t);_t=setTimeout(fit,150);}
window.addEventListener('resize',refit);window.addEventListener('load',fit);
document.addEventListener('load',function(e){if(e.target.tagName=='IMG')refit();},true);
document.addEventListener('DOMContentLoaded',function(){view(localStorage.getItem('onview')||'layout');});
</script>
"""


def page_section_html(pg):
    meta = []
    if pg.get("title_date"):
        meta.append(h(pg["title_date"]))
    elif pg.get("created"):
        meta.append(t("h_created") + " " + fmt_dt(pg["created"]))
    if pg.get("modified"):
        meta.append(t("h_modified") + " " + fmt_dt(pg["modified"]))
    if pg.get("strokes"):
        meta.append("%d %s" % (len(pg["strokes"]), t("h_strokes")))
    meta.append('<a href="%s">%s</a>' % (h(pg["html"]), t("h_single")))
    return ('<section class="page" id="p%d"><header><h2>%s</h2><div class="meta">' + t("h_page") + ' %d · %s</div></header>'
            '<div class="layout"><div class="fit">%s</div></div><div class="read">%s</div></section>') % (
        pg["no"], h(pg["title"] or t("h_notitle")), pg["no"], " · ".join(meta), page_layout_html(pg), page_read_html(pg))


def write_page_html(path, section, pg, prev, nxt):
    o = [HTML_HEAD.replace("<head>", '<head><base href="../">', 1) % {"title": h(pg["title"] or section), "lang": lang()}]
    o.append(('<body class="view-layout single"><nav class="topbar"><a href="index.html#p%d">' + t("h_overview") + '</a>%s%s'
             '<span class="tools"><button id="bL" onclick="view(&quot;layout&quot;)">' + t("h_layout") + '</button>'
             '<button id="bR" onclick="view(&quot;read&quot;)">' + t("h_read") + '</button>'
             '<button id="bI" class="on" onclick="ink()">' + t("h_ink") + '</button></span></nav><main id="main">') % (
                 pg["no"], (' <a href="%s">%s</a>' % (h(prev["html"]), t("h_prev"))) if prev else "",
                 (' <a href="%s">%s</a>' % (h(nxt["html"]), t("h_next"))) if nxt else ""))
    o.append(page_section_html(pg))
    o.append("</main>" + HTML_SCRIPT + "</body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(o))


def write_html(path, section, pages, stats, orphans):
    o = [HTML_HEAD % {"title": h(section), "lang": lang()}]
    o.append(('<body class="view-layout"><nav id="side"><h1>%s</h1><div class="sub">%s</div>'
             '<div class="tools"><button id="bL" onclick="view(\'layout\')">' + t("h_layout") + '</button>'
             '<button id="bR" onclick="view(\'read\')">' + t("h_read") + '</button>'
             '<button id="bI" class="on" onclick="ink()">' + t("h_ink") + '</button></div>') % (h(section), h(stats)))
    for pg in pages:
        o.append('<a class="l%d" href="#p%d">%s</a>' % (min(pg["level"], 4), pg["no"], h(pg["title"] or t("h_notitle"))))
    o.append("</nav><main id=\"main\">")
    for pg in pages:
        o.append(page_section_html(pg))
    if orphans:
        o.append('<section class="page" id="orph"><header><h2>' + t("h_orphans") + '</h2>'
                 '<div class="meta">' + t("h_orphans_sub") + '</div></header><div class="read" style="display:block">')
        for m in orphans:
            if m["is_image"]:
                o.append('<div class="flow"><img src="%s" loading="lazy" style="max-width:100%%"><div class="cap">%s</div></div>' % (h(m["path"]), h(m["path"])))
            else:
                o.append('<div class="file">📎 <a href="%s">%s</a></div>' % (h(m["path"]), h(m["path"])))
        o.append("</div></section>")
    o.append("</main>" + HTML_SCRIPT + "</body></html>")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("".join(o))

# ============================================================ Scharfe Ausdrucke

# OneNote speichert Ausdrucke nur mit ~96 dpi. Das Original-PDF steckt aber mit in der .one-Datei:
# daraus werden die Seiten mit der in Windows eingebauten PDF-Engine (Windows.Data.Pdf) neu gerendert.
PDF_RENDER_PS = r'''
param([string]$Pdf, [string]$Jobs)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$m = [System.WindowsRuntimeSystemExtensions].GetMethods()
$asOp = ($m | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$asAct = ($m | Where-Object { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncAction' })[0]
function Await($op, $type) { $t = $asOp.MakeGenericMethod($type).Invoke($null, @($op)); if (-not $t.Wait(30000)) { throw 'timeout' }; $t.Result }
function AwaitAction($a) { $t = $asAct.Invoke($null, @($a)); if (-not $t.Wait(30000)) { throw 'timeout' } }
[Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime] | Out-Null
[Windows.Data.Pdf.PdfDocument, Windows.Data.Pdf, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.InMemoryRandomAccessStream, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
[Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime] | Out-Null
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($Pdf)) ([Windows.Storage.StorageFile])
$doc = Await ([Windows.Data.Pdf.PdfDocument]::LoadFromFileAsync($file)) ([Windows.Data.Pdf.PdfDocument])
foreach ($line in [System.IO.File]::ReadAllLines($Jobs)) {
  $p = $line.Split("`t"); $idx = [int]$p[0] - 1
  if ($idx -lt 0 -or $idx -ge $doc.PageCount) { "SKIP $line"; continue }
  try {
    $page = $doc.GetPage($idx)
    $o = New-Object Windows.Data.Pdf.PdfPageRenderOptions
    $o.DestinationWidth = [uint32]$p[1]
    $o.DestinationHeight = [uint32]([double]$p[1] * $page.Size.Height / $page.Size.Width)
    $s = New-Object Windows.Storage.Streams.InMemoryRandomAccessStream
    AwaitAction ($page.RenderToStreamAsync($s, $o))
    $size = [uint32]$s.Size
    $r = New-Object Windows.Storage.Streams.DataReader($s.GetInputStreamAt(0))
    $null = Await ($r.LoadAsync($size)) ([uint32])
    $bytes = New-Object byte[] $size; $r.ReadBytes($bytes)
    [System.IO.File]::WriteAllBytes($p[2], $bytes)
    $r.Dispose(); $s.Dispose(); $page.Dispose()
    "OK $line"
  } catch { "ERR $line $_" }
}
"END"
[Console]::Out.Flush()
# WinRT haengt beim Beenden manchmal -> Prozess hart beenden
[System.Diagnostics.Process]::GetCurrentProcess().Kill()
'''


def iter_images(elements):
    for e in elements:
        if e.get("kind") == "image":
            yield e
        for b in iter_images(e.get("blocks") or []):
            yield b
        for r in e.get("rows") or []:
            for c in r:
                for b in iter_images(c.get("blocks") or []):
                    yield b


PNG_END = b"IEND\xaeB`\x82"   # vollstaendig geschriebenes PNG


def _finish_sharpen(jobs, out_dir, done, total, log):
    # gleiche PDF-Seite mehrfach ausgedruckt -> nach dem Rendern identisch -> nur einmal behalten
    seen = {}
    for items in jobs.values():
        for mp, (no, w, m) in items.items():
            if not m.get("hires"):
                continue
            full = os.path.join(out_dir, m["path"])
            with open(full, "rb") as fh:
                sha = hashlib.sha256(fh.read()).hexdigest()
            if sha in seen and seen[sha]["path"] != m["path"]:
                os.remove(full)
                m["path"] = seen[sha]["path"]
                done -= 1
            else:
                seen[sha] = m
            m["sha256"] = sha
    if done:
        if lang() == "de":
            log("Ausdrucke aus den Original-PDFs neu gerendert (scharf): %d" % done +
                ("" if done >= total else " von %d (Zeitlimit; Rest in OneNote-Qualität)" % total))
        else:
            log("Printouts re-rendered from the original PDFs (sharp): %d" % done +
                ("" if done >= total else " of %d (time limit; rest in OneNote quality)" % total))
    return done


def _sharpen_pdfium(jobs, out_dir, log, pdfium):
    """Rendert Ausdruck-Seiten mit pypdfium2 (Windows, macOS, Linux)."""
    import time as _time
    deadline = _time.time() + 60
    total = sum(len(v) for v in jobs.values())
    done = 0
    for pdf_path, items in jobs.items():
        if _time.time() > deadline:
            break
        try:
            doc = pdfium.PdfDocument(os.path.join(out_dir, pdf_path))
        except Exception:
            continue
        try:
            for mp, (no, w, m) in items.items():
                if _time.time() > deadline:
                    break
                if not 1 <= no <= len(doc):
                    continue
                try:
                    page = doc[no - 1]
                    pw, ph = page.get_size()
                    img = page.render(scale=w / pw).to_pil()
                    page.close()
                except Exception:
                    continue
                ow, oh = m["dims"]
                if abs(img.height / img.width - oh / ow) > 0.02:     # gleiches Seitenverhaeltnis?
                    continue
                img.convert("RGB").save(os.path.join(out_dir, m["path"]), "PNG", compress_level=6)
                m.update(dims=[img.width, img.height], size=os.path.getsize(os.path.join(out_dir, m["path"])),
                         hires=True, lowres_dims=[ow, oh])
                done += 1
        finally:
            doc.close()
    return _finish_sharpen(jobs, out_dir, done, total, log)


def sharpen_printouts(pages, out_dir, log, factor=2.5, max_w=4200):
    """Ersetzt Ausdruck-Bilder durch hochaufloesende Renderings der Original-PDF-Seiten."""
    import subprocess
    import tempfile
    jobs = {}   # pdf -> {media_path: (seite, breite, media)}
    for pg in pages:
        for im in iter_images(pg.get("elements") or []):
            m, pdf, no = im.get("media"), im.get("pdf"), im.get("printpage")
            if not (m and pdf and no and m.get("is_image") and m.get("dims") and pdf.get("path")) or m.get("hires"):
                continue
            w = min(max_w, int(m["dims"][0] * factor))
            jobs.setdefault(pdf["path"], {})[m["path"]] = (no, w, m)
    if not jobs:
        return 0
    try:
        import pypdfium2 as pdfium          # in den Installern enthalten: auf allen Systemen nutzbar
        return _sharpen_pdfium(jobs, out_dir, log, pdfium)
    except ImportError:
        pass
    if os.name != "nt":                     # ohne pypdfium2 nur unter Windows (eingebaute PDF-Engine)
        return 0
    tmp = tempfile.mkdtemp(prefix="onenote_render_")
    script = os.path.join(tmp, "render.ps1")
    with open(script, "w", encoding="utf-8-sig") as fh:
        fh.write(PDF_RENDER_PS)
    # in Pakete aufteilen, damit mehrere Prozesse parallel rendern
    ncpu = max(2, min(12, os.cpu_count() or 4))
    total = sum(len(v) for v in jobs.values())
    per = max(2, -(-total // ncpu))
    chunks = []
    for pdf_path, items in jobs.items():
        lst = list(items.items())
        for i in range(0, len(lst), per):
            chunks.append((pdf_path, dict(lst[i:i + per])))
    import time as _time
    deadline = _time.time() + 60           # Zeitbudget: Export soll in ~1 Minute fertig sein
    done = 0

    def run_round(chunks, rnd):
        nonlocal done
        procs = []
        for k, (pdf_path, items) in enumerate(chunks):
            jf = os.path.join(tmp, "jobs%d_%d.txt" % (rnd, k))
            with open(jf, "w", encoding="utf-8") as fh:
                for mp, (no, w, m) in items.items():
                    fh.write("%d\t%d\t%s\n" % (no, w, os.path.join(tmp, "r%d_%d_%d.png" % (rnd, k, no))))
            procs.append((k, pdf_path, items, subprocess.Popen(
                ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script,
                 "-Pdf", os.path.normpath(os.path.abspath(os.path.join(out_dir, pdf_path))), "-Jobs", jf],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))))
        missing = {}
        for k, pdf_path, items, pr in procs:
            try:
                pr.communicate(timeout=max(0.2, deadline - _time.time()))
            except Exception:
                pr.kill()   # haengender Render-Prozess: bisher fertige Seiten trotzdem uebernehmen
            for mp, (no, w, m) in items.items():
                src = os.path.join(tmp, "r%d_%d_%d.png" % (rnd, k, no))
                data = b""
                if os.path.exists(src):
                    with open(src, "rb") as fh:
                        data = fh.read()
                dims = image_size(data) if data.endswith(PNG_END) else None
                ow, oh = m["dims"]
                # Sicherheitscheck: vollstaendiges PNG mit gleichem Seitenverhaeltnis wie der OneNote-Ausdruck
                if not dims or abs(dims[1] / dims[0] - oh / ow) > 0.02:
                    if not dims:
                        missing.setdefault(pdf_path, {})[mp] = (no, w, m)
                    continue
                with open(os.path.join(out_dir, m["path"]), "wb") as fh:
                    fh.write(data)
                m.update(dims=dims, size=len(data), hires=True, lowres_dims=[ow, oh])
                done += 1
        return missing

    missing = run_round(chunks, 0)
    if missing and _time.time() < deadline - 10:   # ein Neuversuch fuer haengengebliebene Seiten
        missing = run_round([(pp, it) for pp, it in missing.items()], 1)
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return _finish_sharpen(jobs, out_dir, done, total, log)


# ============================================================ Hauptablauf


def section_pages(store):
    sec = store.spaces.get(store.root_gosid)
    order = []
    if sec is not None and sec.root() is not None:
        for ps in sec.root().get("ElementChildNodes") or []:
            pso = sec.get(ps)
            if pso is None:
                continue
            for g in pso.get("ChildGraphSpaceElementNodes") or []:
                if g in store.spaces and g not in order:
                    order.append(g)
    # Seiten, die nicht in der Seitenreihenfolge stehen (sollte nicht vorkommen) anhaengen
    for g in store.space_order:
        if g != store.root_gosid and g not in order and store.spaces[g].root(1) is not None:
            order.append(g)
    return order


VERSION = "1.1"


def export(one_path, out_dir=None, log=print, claude=True):
    t0 = time.time()
    one_path = os.path.abspath(one_path)
    section = os.path.splitext(os.path.basename(one_path))[0]
    if out_dir is None:
        out_dir = os.path.join(os.path.dirname(one_path), safe_name(section, 80) + "_export")
    if os.path.isdir(out_dir):
        import shutil
        for sub in OLD_DIRS:
            shutil.rmtree(os.path.join(out_dir, sub), ignore_errors=True)
    os.makedirs(out_dir, exist_ok=True)
    log(("Lese %s ..." if lang() == "de" else "Reading %s ...") % one_path)
    store = OneStore(one_path)
    if store.encrypted:
        raise SystemExit(t("encrypted"))
    if store.kind != "one":
        raise SystemExit(t("not_one"))
    media = Media(store, out_dir)
    pages = []
    errors = []
    for no, g in enumerate(section_pages(store), 1):
        try:
            pg = build_page(store, g, media, no)
        except Exception as e:  # eine defekte Seite darf den Export nicht stoppen
            import traceback
            errors.append("Seite %d: %s\n%s" % (no, e, traceback.format_exc()))
            pg = dict(no=no, id=str(g.guid), title="(Fehler beim Lesen der Seite)", level=1, elements=[],
                      strokes=[], ink_text=[], warnings=[str(e)])
        pages.append(pg)
    orphans, small = media.orphans()
    media.convert_vector()
    nhires = sharpen_printouts(pages, out_dir, log)
    os.makedirs(os.path.join(out_dir, d("pages")), exist_ok=True)
    os.makedirs(os.path.join(out_dir, d("handwriting")), exist_ok=True)
    nstrokes = 0
    for pg in pages:
        base = "%02d_%s" % (pg["no"], safe_name(pg["title"], 50))
        pg["html"] = d("pages") + "/" + base + ".html"
        pg["extent"] = page_extent(pg)
        if pg.get("strokes"):
            pg["ink_svg"] = d("handwriting") + "/" + base + ".svg"
            write_ink_svg(os.path.join(out_dir, pg["ink_svg"]), pg["strokes"], *pg["extent"])
            nstrokes += len(pg["strokes"])
    PAGE_INDEX.clear()
    for pg in pages:
        PAGE_INDEX.setdefault(_tnorm(pg["title"]), pg)
    # HTML
    nimg = sum(1 for m in media.by_hash.values() if m["kind"] == "bild")
    natt = sum(1 for m in media.by_hash.values() if m["kind"] == "anhang")
    stats = t("h_stats", len(pages), nimg, natt, nstrokes)
    write_html(os.path.join(out_dir, "index.html"), section, pages, stats, orphans)
    for k, pg in enumerate(pages):
        write_page_html(os.path.join(out_dir, pg["html"]), section, pg,
                        pages[k - 1] if k else None, pages[k + 1] if k + 1 < len(pages) else None)
    # Leseversion fuer Claude (kompakter Text + Handschrift-Ausschnitte)
    try:
        if claude:
            import claude_view
            claude_view.write_claude(sys.modules[__name__], pages, out_dir, section, log)
        else:
            import shutil
            shutil.rmtree(os.path.join(out_dir, d("claude")), ignore_errors=True)
    except Exception as e:  # darf den Export nie verhindern
        import traceback
        errors.append("Claude-Leseversion: %s\n%s" % (e, traceback.format_exc()))
    # JSON
    def js(o):
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, bytes):
            return o.hex()
        return str(o)
    jpages = []
    for pg in pages:
        pd = {k: v for k, v in pg.items() if k not in ("strokes", "ink_words")}
        pd["stroke_count"] = len(pg.get("strokes") or [])
        jpages.append(pd)
    for old in ("daten.json", "data.json"):
        if os.path.exists(os.path.join(out_dir, old)):
            os.remove(os.path.join(out_dir, old))
    with open(os.path.join(out_dir, d("data")), "w", encoding="utf-8") as fh:
        json.dump(dict(section=section, source=one_path, pages=jpages, orphans=orphans,
                       warnings=store.warnings + errors), fh, ensure_ascii=False, indent=1, default=js)
    dt = time.time() - t0
    summary = dict(out_dir=out_dir, pages=len(pages), images=nimg, attachments=natt, orphans=len(orphans),
                   orphans_small_skipped=small, duplicates=media.dupes, images_without_data=media.missing, strokes=nstrokes, seconds=round(dt, 1),
                   errors=errors, warnings=store.warnings)
    with open(os.path.join(out_dir, "export_log.txt"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(summary, ensure_ascii=False, indent=1))
    log(("Fertig in %.1f s: %s" if lang() == "de" else "Done in %.1f s: %s") % (dt, stats))
    log(("Duplikate entfernt: %d · weitere Dateien (nicht auf Seiten): %d · ignorierte Kleinst-Dateien (<5 KB): %d"
         if lang() == "de" else "Duplicates removed: %d · other files (not on pages): %d · tiny files skipped (<5 KB): %d")
        % (media.dupes, len(orphans), small))
    if media.missing:
        log(("Hinweis: %d Bild(er) ohne Bilddaten in der .one-Datei (nur Platzhalter/OCR-Text vorhanden)" if lang() == "de"
             else "Note: %d image(s) without image data in the .one file (placeholder/OCR text only)") % media.missing)
    if errors:
        log(("WARNUNG: %d Seite(n) mit Fehlern, siehe export_log.txt" if lang() == "de"
             else "WARNING: %d page(s) with errors, see export_log.txt") % len(errors))
    log("Export: " + out_dir)
    return summary


def run_gui(preset=None):
    import gui
    gui.run_gui(export, safe_name, preset)


def main():
    if "--version" in sys.argv:
        # fuer automatische Tests: prueft, dass alle Module im Paket enthalten sind
        import claude_view, gui, i18n, osutil  # noqa: F401
        print("OneNote-Export", VERSION)
        return
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args or "--gui" in sys.argv:
        try:
            run_gui(os.path.abspath(args[0]) if args else None)
        except ImportError:
            print("Benutzung: python onenote_export.py Datei.one [Zielordner]")
        return
    res = export(args[0], args[1] if len(args) > 1 else None, claude="--no-claude" not in sys.argv)
    if "--open" in sys.argv:
        try:
            from osutil import open_path
            open_path(os.path.join(res["out_dir"], "index.html"))
        except Exception:
            pass


if __name__ == "__main__":
    main()
