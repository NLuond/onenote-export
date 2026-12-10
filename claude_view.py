"""
claude_view.py - Leseversion fuer Claude (token-sparsam).

Erzeugt im Export-Ordner:
  for_claude/00_UEBERSICHT.md    Seitenliste + kurze Leseanleitung (en: 00_OVERVIEW.md)
  for_claude/Sxx_<Titel>.md      kompakter Text je Seite (Formeln als LaTeX, Tabellen, OCR der Ausdrucke)
  for_claude/alle_seiten.md      alle Seiten in einer Datei (en: all_pages.md)
  for_claude/handschrift/        Handschrift als zugeschnittene Bilder (en: handwriting/)
Sprache von Texten und Ordnernamen = Sprache des Nutzers (i18n.py).

Idee: Text als Text (billig), Handschrift nur als kleine Bild-Ausschnitte statt ganzer Seiten.
"""
import os
import re

from i18n import t, d
import subprocess
import tempfile
from urllib.parse import quote

HI = 1270.0        # HIMETRIC pro OneNote-Einheit (1/2 Zoll)
PX = 75.0          # Pixel pro Einheit in den Ausschnitten (= 150 dpi, gut lesbar)
MAX_SIDE = 1568    # laengste Kante eines Ausschnitts (Standard-Bildgrenze von Claude)
MERGE = 1.5        # Striche naeher als ~19 mm gehoeren zur selben Notiz
PAD = 0.35         # Rand um jeden Ausschnitt
MAX_H = 14.0       # hoehere Gruppen werden in Baender geteilt (~18 cm)

# ------------------------------------------------------------------ Gruppen bilden


def _boxes(strokes):
    out = []
    for pts, st, sid in ((s[0], s[1], s[2] if len(s) > 2 else None) for s in strokes):
        if not pts:
            out.append(None)
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        r = max(st["w"], st["h"]) / 2.0
        out.append(((min(xs) - r) / HI, (min(ys) - r) / HI, (max(xs) + r) / HI, (max(ys) + r) / HI))
    return out


def _hit(a, b, m):
    return a[0] - m <= b[2] and b[0] - m <= a[2] and a[1] - m <= b[3] and b[1] - m <= a[3]


def cluster_strokes(strokes):
    """Liefert Liste von Gruppen: dict(idx=[...], box=(x0,y0,x1,y1))."""
    boxes = _boxes(strokes)
    idx = [i for i, b in enumerate(boxes) if b]
    parent = {i: i for i in idx}

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    G = 2.0
    grid = {}
    for i in idx:
        b = boxes[i]
        cx0, cy0 = int((b[0] - MERGE) // G), int((b[1] - MERGE) // G)
        cx1, cy1 = int((b[2] + MERGE) // G), int((b[3] + MERGE) // G)
        for cx in range(cx0, cx1 + 1):
            for cy in range(cy0, cy1 + 1):
                cell = grid.setdefault((cx, cy), [])
                for j in cell:
                    if _hit(b, boxes[j], MERGE):
                        a, c = find(i), find(j)
                        if a != c:
                            parent[a] = c
                cell.append(i)
    groups = {}
    for i in idx:
        groups.setdefault(find(i), []).append(i)
    cl = []
    for members in groups.values():
        bs = [boxes[i] for i in members]
        cl.append(dict(idx=members, box=(min(b[0] for b in bs), min(b[1] for b in bs),
                                         max(b[2] for b in bs), max(b[3] for b in bs))))
    # Gruppen, deren Rahmen sich beruehren, zusammenfassen
    changed = True
    while changed:
        changed = False
        out = []
        for c in sorted(cl, key=lambda c: c["box"][1]):
            for o in out:
                if _hit(c["box"], o["box"], MERGE / 2):
                    o["idx"] += c["idx"]
                    b, d = o["box"], c["box"]
                    o["box"] = (min(b[0], d[0]), min(b[1], d[1]), max(b[2], d[2]), max(b[3], d[3]))
                    changed = True
                    break
            else:
                out.append(c)
        cl = out
    # zu hohe Gruppen in Baender teilen (bevorzugt an Luecken)
    res = []
    for c in cl:
        if c["box"][3] - c["box"][1] <= MAX_H:
            res.append(c)
            continue
        members = sorted(c["idx"], key=lambda i: boxes[i][1])
        band, top, bottom = [], None, None
        for i in members:
            b = boxes[i]
            if band and ((b[1] > bottom + 0.1 and bottom - top >= MAX_H * 0.4) or b[1] - top > MAX_H):
                res.append(_mk(band, boxes))
                band, top, bottom = [], None, None
            band.append(i)
            top = b[1] if top is None else top
            bottom = b[3] if bottom is None else max(bottom, b[3])
        if band:
            res.append(_mk(band, boxes))
    res.sort(key=lambda c: (round(c["box"][1], 1), c["box"][0]))
    return res


def _mk(members, boxes):
    bs = [boxes[i] for i in members]
    return dict(idx=members, box=(min(b[0] for b in bs), min(b[1] for b in bs),
                                  max(b[2] for b in bs), max(b[3] for b in bs)))

# ------------------------------------------------------------------ Ausschnitte rendern (GDI+)


RENDER_CS = r'''
using System; using System.IO; using System.Drawing; using System.Drawing.Drawing2D;
using System.Drawing.Imaging; using System.Collections.Generic; using System.Globalization;
public static class InkCrop {
  public static int Run(string jobFile) {
    var cache = new Dictionary<string, Image>();
    var ci = CultureInfo.InvariantCulture;
    Bitmap bmp = null; Graphics g = null; string outp = null; int n = 0;
    foreach (var line in File.ReadLines(jobFile)) {
      var p = line.Split('\t');
      try {
        if (p[0] == "CROP") {
          outp = p[1]; bmp = new Bitmap(int.Parse(p[2]), int.Parse(p[3]));
          g = Graphics.FromImage(bmp); g.Clear(Color.White);
          g.SmoothingMode = SmoothingMode.AntiAlias; g.InterpolationMode = InterpolationMode.HighQualityBicubic;
          g.PixelOffsetMode = PixelOffsetMode.HighQuality;
        } else if (p[0] == "IMG") {
          Image im;
          if (!cache.TryGetValue(p[1], out im)) { try { im = Image.FromFile(p[1]); } catch { im = null; } cache[p[1]] = im; }
          if (im != null) g.DrawImage(im, new RectangleF(float.Parse(p[2], ci), float.Parse(p[3], ci), float.Parse(p[4], ci), float.Parse(p[5], ci)));
        } else if (p[0] == "S") {
          var col = Color.FromArgb(int.Parse(p[4]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
          float w = float.Parse(p[5], ci); bool hl = p[6] == "1";
          int m = (p.Length - 7) / 2;
          var pts = new PointF[m];
          for (int i = 0; i < m; i++) pts[i] = new PointF(float.Parse(p[7 + 2 * i], ci), float.Parse(p[8 + 2 * i], ci));
          if (m == 1) { using (var br = new SolidBrush(col)) g.FillEllipse(br, pts[0].X - w / 2, pts[0].Y - w / 2, w, w); }
          else using (var pen = new Pen(col, w)) {
            pen.StartCap = hl ? LineCap.Square : LineCap.Round; pen.EndCap = pen.StartCap; pen.LineJoin = LineJoin.Round;
            g.DrawLines(pen, pts);
          }
        } else if (p[0] == "END") {
          g.Dispose(); bmp.Save(outp, ImageFormat.Png); bmp.Dispose(); g = null; bmp = null; n++;
        }
      } catch (Exception) { }
    }
    foreach (var im in cache.Values) if (im != null) im.Dispose();
    return n;
  }
}
'''

RENDER_PS = r'''
param([string]$Jobs, [string]$Cs)
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition ([System.IO.File]::ReadAllText($Cs))
$n = [InkCrop]::Run($Jobs)
"DONE $n"
[Console]::Out.Flush()
[System.Diagnostics.Process]::GetCurrentProcess().Kill()
'''


def _hex2rgb(c):
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def build_crop_jobs(pg, clusters, out_dir, rel_dir):
    """Schreibt die Zeichenbefehle fuer alle Ausschnitte einer Seite; liefert Liste von Ausschnitt-Infos."""
    strokes = pg["strokes"]
    bgs = [e for e in pg["elements"] if e.get("kind") == "image" and e.get("media") and e["media"].get("is_image")
           and e.get("w") and e.get("h")]
    infos, lines = [], []
    for k, c in enumerate(clusters, 1):
        x0, y0, x1, y1 = c["box"]
        x0, y0 = max(0.0, x0 - PAD), max(0.0, y0 - PAD)
        x1, y1 = x1 + PAD, y1 + PAD
        s = PX
        if max(x1 - x0, y1 - y0) * s > MAX_SIDE:
            s = MAX_SIDE / max(x1 - x0, y1 - y0)
        W, H = max(8, int((x1 - x0) * s)), max(8, int((y1 - y0) * s))
        name = "S%02d_H%02d.png" % (pg["no"], k)
        lines.append("CROP\t%s\t%d\t%d" % (os.path.join(out_dir, d("claude"), d("handwriting"), name), W, H))
        best, best_ov = None, 0.0
        for e in bgs:
            ex0, ey0, ex1, ey1 = e["x"], e["y"], e["x"] + e["w"], e["y"] + e["h"]
            ov = max(0.0, min(x1, ex1) - max(x0, ex0)) * max(0.0, min(y1, ey1) - max(y0, ey0))
            if ov > 0:
                lines.append("IMG\t%s\t%.1f\t%.1f\t%.1f\t%.1f" % (
                    os.path.normpath(os.path.join(out_dir, e["media"]["path"])),
                    (ex0 - x0) * s, (ey0 - y0) * s, e["w"] * s, e["h"] * s))
                cy0, cy1 = c["box"][1], c["box"][3]
                own = max(0.0, min(cy1, ey1) - max(cy0, ey0)) * max(0.0, min(c["box"][2], ex1) - max(c["box"][0], ex0))
                if own > best_ov:
                    best, best_ov = e, own
        order = sorted(c["idx"], key=lambda i: 0 if strokes[i][1]["hl"] else 1)
        only_hl = all(strokes[i][1]["hl"] for i in c["idx"])
        for i in order:
            pts, st = strokes[i][0], strokes[i][1]
            r, g_, b = _hex2rgb(st["color"])
            a = 110 if st["hl"] else int(255 * min(1.0, st.get("alpha", 1.0)))
            w = (max(st["w"], st["h"]) if st["hl"] else (st["w"] + st["h"]) / 2) / HI * s
            w = max(1.0, w)
            coords, lx, ly = [], None, None
            for j, (px, py) in enumerate(pts):
                X, Y = (px / HI - x0) * s, (py / HI - y0) * s
                if lx is None or j == len(pts) - 1 or (X - lx) ** 2 + (Y - ly) ** 2 >= 0.5:
                    coords.append("%.1f\t%.1f" % (X, Y))
                    lx, ly = X, Y
            lines.append("S\t%d\t%d\t%d\t%d\t%.1f\t%d\t%s" % (r, g_, b, a, w, 1 if st["hl"] else 0, "\t".join(coords)))
        lines.append("END")
        ids = set(strokes[i][2] for i in c["idx"] if len(strokes[i]) > 2 and strokes[i][2] is not None)
        words = [w for w, wid in pg.get("ink_words") or [] if wid & ids]
        infos.append(dict(name=name, path=rel_dir + name, y=c["box"][1], x=c["box"][0], box=c["box"],
                          n=len(c["idx"]), only_hl=only_hl, on=best, words=words, size=(W, H)))
    return infos, lines


def render_crops_pillow(job_lines_per_page, Image, ImageDraw):
    """Gleiche Zeichenbefehle wie GDI+, aber mit Pillow (Windows, macOS, Linux)."""
    SS = 2   # doppelt so gross zeichnen und verkleinern = weiche Kanten
    cache = {}

    def bg(path, w, h):
        key = (path, w, h)
        if key not in cache:
            if len(cache) > 6:
                cache.clear()
            try:
                with Image.open(path) as im:
                    cache[key] = im.convert("RGB").resize((max(1, w), max(1, h)), Image.LANCZOS)
            except Exception:
                cache[key] = None
        return cache[key]

    ok = True
    for lines in job_lines_per_page:
        base = hl = pen = drw = hdrw = None
        outp = None
        for line in lines:
            p = line.split("\t")
            try:
                if p[0] == "CROP":
                    outp, W, H = p[1], int(p[2]), int(p[3])
                    base = Image.new("RGB", (W * SS, H * SS), "white")
                    hl = Image.new("RGBA", base.size, (0, 0, 0, 0))
                    pen = Image.new("RGBA", base.size, (0, 0, 0, 0))
                    drw, hdrw = ImageDraw.Draw(pen), ImageDraw.Draw(hl)
                elif p[0] == "IMG":
                    x, y, w, h = (float(v) * SS for v in p[2:6])
                    im = bg(p[1], int(round(w)), int(round(h)))
                    if im is not None:
                        base.paste(im, (int(round(x)), int(round(y))))
                elif p[0] == "S":
                    r, g, b, a = (int(v) for v in p[1:5])
                    w = max(1, int(round(float(p[5]) * SS)))
                    is_hl = p[6] == "1"
                    pts = [(float(p[i]) * SS, float(p[i + 1]) * SS) for i in range(7, len(p) - 1, 2)]
                    d = hdrw if is_hl else drw
                    col = (r, g, b, 255) if is_hl else (r, g, b, a)
                    if len(pts) > 1:
                        d.line(pts, fill=col, width=w, joint="curve")
                    if not is_hl:   # runde Enden
                        rr = w / 2.0
                        for (px, py) in (pts[0], pts[-1]):
                            d.ellipse((px - rr, py - rr, px + rr, py + rr), fill=col)
                elif p[0] == "END":
                    alpha = hl.getchannel("A").point(lambda v: v * 110 // 255)
                    hl.putalpha(alpha)
                    # Reihenfolge wie in OneNote: Ausdruck, darueber Textmarker, darueber Stift
                    out = Image.alpha_composite(Image.alpha_composite(base.convert("RGBA"), hl), pen).convert("RGB")
                    out = out.resize((out.width // SS, out.height // SS), Image.LANCZOS)
                    out.save(outp, "PNG", compress_level=6)
            except Exception:
                ok = False
    return ok


def render_crops(job_lines_per_page, log):
    if not job_lines_per_page:
        return False
    try:
        from PIL import Image, ImageDraw    # in den Installern enthalten
        return render_crops_pillow(job_lines_per_page, Image, ImageDraw)
    except ImportError:
        pass
    if os.name != "nt":
        return False
    tmp = tempfile.mkdtemp(prefix="onenote_ink_")
    cs = os.path.join(tmp, "inkcrop.cs")
    ps = os.path.join(tmp, "inkcrop.ps1")
    with open(cs, "w", encoding="utf-8") as fh:
        fh.write(RENDER_CS)
    with open(ps, "w", encoding="utf-8-sig") as fh:
        fh.write(RENDER_PS)
    # auf bis zu 4 Prozesse verteilen (nach Umfang)
    nproc = max(1, min(4, len(job_lines_per_page)))
    buckets = [[] for _ in range(nproc)]
    sizes = [0] * nproc
    for lines in sorted(job_lines_per_page, key=len, reverse=True):
        k = sizes.index(min(sizes))
        buckets[k].extend(lines)
        sizes[k] += len(lines)
    procs = []
    for k, b in enumerate(buckets):
        if not b:
            continue
        jf = os.path.join(tmp, "jobs%d.txt" % k)
        with open(jf, "w", encoding="utf-8") as fh:
            fh.write("\n".join(b) + "\n")
        procs.append(subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                       "-File", ps, "-Jobs", jf, "-Cs", cs],
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)))
    ok = True
    for pr in procs:
        try:
            pr.communicate(timeout=180)
        except Exception:
            pr.kill()
            ok = False
    import shutil
    shutil.rmtree(tmp, ignore_errors=True)
    return ok

# ------------------------------------------------------------------ kompakter Text


def U(path):
    return quote(path, safe="/.-_~#")


def esc(s):
    return re.sub(r"([\\`*_\[\]<>|$])", r"\\\1", s)


def tidy(t):
    t = re.sub(r"[ \t]+\n", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t)


class Writer:
    def __init__(self, E, pages, link_map):
        self.E, self.pages, self.link_map = E, pages, link_map

    def url(self, u):
        pl = self.E.page_link(u, "html")
        if pl and pl in self.link_map:
            return U(self.link_map[pl])
        return u.replace(")", "%29").replace(" ", "%20")

    def segs(self, segs):
        out = []
        for s in segs:
            if s["t"] == "br":
                out.append("\n")
            elif s["t"] == "math":
                if s["latex"]:
                    out.append("$" + s["latex"] + "$")
            else:
                t = esc(s["text"])
                st = s.get("style", {})
                core = t.strip()
                if core:
                    lead, trail = t[:len(t) - len(t.lstrip())], t[len(t.rstrip()):]
                    if st.get("Bold"):
                        core = "**" + core + "**"
                    if st.get("Strikethrough"):
                        core = "~~" + core + "~~"
                    if st.get("Superscript"):
                        core = "^" + core
                    if st.get("Subscript"):
                        core = "_" + core
                    if s.get("url"):
                        core = "[" + core + "](" + self.url(s["url"]) + ")"
                    t = lead + core + trail
                out.append(t)
        return "".join(out).replace("****", "")

    def blocks(self, blocks, depth=0):
        L = []
        for b in blocks:
            ind = "  " * b.get("level", 0)
            k = b["kind"]
            if k == "para":
                tx = self.segs(b["segs"]).strip()
                if not tx:
                    continue
                sid = (b.get("style_id") or "").lower()
                if b.get("list"):
                    L.append(ind + ("1. " if b["list"]["numbered"] else "- ") + tx.replace("\n", "\n" + ind + "  "))
                elif re.fullmatch(r"h[1-6]", sid):
                    L.append("#" * min(6, int(sid[1]) + 2) + " " + tx)
                else:
                    L.append(ind + tx)
            elif k == "table":
                rows = [r for r in b["rows"] if any(self.cell(c) for c in r)]
                if not rows:
                    continue
                ncol = max(len(r) for r in rows)
                # leere Spalten weglassen (Layout-Tabellen)
                keep = [j for j in range(ncol) if any(j < len(r) and self.cell(r[j]) for r in rows)]
                L.append("")
                for i, r in enumerate(rows):
                    L.append("| " + " | ".join(self.cell(r[j]) if j < len(r) else "" for j in keep) + " |")
                    if i == 0:
                        L.append("|" + "---|" * len(keep))
                L.append("")
            elif k == "image":
                L.append(ind + self.image(b))
            elif k == "file":
                L.append(ind + ("[%s: %s → ../%s]" % (t("c_attach"), b["name"], U(b["media"]["path"])) if b.get("media")
                                else t("c_attach_missing") % b["name"]))
        return "\n".join(L)

    def cell(self, c):
        tx = self.blocks(c["blocks"]).strip()
        return " <br> ".join(x.strip() for x in tx.split("\n") if x.strip()).replace("|", "\\|")

    def image(self, b):
        m = b.get("media") or {}
        name = b.get("filename") or ""
        if b.get("pdf"):
            label = t("c_printout") % (os.path.basename(b["pdf"]["path"]), b.get("printpage") or "?")
        else:
            label = t("c_image") + ((" " + name) if name and not name.startswith(("Unbenannt", "Untitled")) else "")
        if m.get("missing") or not m.get("path"):
            s = t("c_missing") % label
        else:
            s = "[%s → ../%s]" % (label, U(m["path"]))
        if b.get("alt"):
            s += " Alt: " + b["alt"].replace("\n", " ")
        if b.get("video"):
            s += " Video: " + b["video"]
        if b.get("ocr"):
            ocr = " / ".join(x.strip() for x in b["ocr"].splitlines() if x.strip())
            s += "\n" + t("c_ocr") + esc(ocr)
        return s

    def ink(self, info):
        where = ""
        e = info["on"]
        if e is not None:
            rel = (info["y"] - e["y"]) / (e["h"] or 1)
            pos = t("c_top") if rel < 0.33 else (t("c_mid") if rel < 0.66 else t("c_bottom"))
            what = (t("c_printout") % (os.path.basename(e["pdf"]["path"]), e.get("printpage") or "?")) if e.get("pdf") \
                else t("c_image")
            where = t("c_on") % (what, pos)
        kind = t("c_hl") if info["only_hl"] else t("c_ink")
        s = "✍ %s %s → %s%s · %d %s" % (kind, info["name"][4:7], U(info["path"]), where, info["n"], t("c_strokes"))
        if info["words"] and not info["only_hl"]:
            s += "\n  " + t("c_rec") + esc(" ".join(info["words"]))
        return s

    # ---------------- Hoehen schaetzen (1 Einheit = 1/2 Zoll = 36 pt), um Handschrift richtig einzuordnen

    @staticmethod
    def _fs(b):
        for s in b.get("segs", []):
            fs = s.get("style", {}).get("FontSize")
            if isinstance(fs, int) and fs:
                return fs / 2.0
        return 11.0

    def est_h(self, b, wu):
        k = b["kind"]
        if k == "para":
            fs = self._fs(b)
            lh = fs * 1.2 / 36.0
            cw = fs * 0.5 / 36.0
            cpl = max(8, int(max(1.0, wu - 0.33 * b.get("level", 0)) / cw))
            parts, cur, tall = [], "", False
            for s in b["segs"]:
                if s["t"] == "br":
                    parts.append(cur)
                    cur = ""
                else:
                    cur += s.get("text", "")
                    if s["t"] == "math" and ("\\frac" in s.get("latex", "") or "\\int" in s.get("latex", "")):
                        tall = True
            parts.append(cur)
            lines = sum(max(1, -(-len(p) // cpl)) for p in parts)
            return lines * lh * (1.6 if tall else 1.0) + (b.get("sb") or 0) + (b.get("sa") or 0)
        if k == "image":
            return b.get("h") or 1.0
        if k == "table":
            return sum(self.row_h(r, b.get("colw") or [], wu) for r in b["rows"])
        return 0.4

    def row_h(self, row, colw, wu):
        hmax = 0.0
        for j, c in enumerate(row):
            cw = colw[j] if j < len(colw) and colw[j] else wu / max(1, len(row))
            hmax = max(hmax, sum(self.est_h(bb, cw) for bb in c["blocks"]))
        return hmax + 0.08

    def units(self, el):
        """Zerlegt einen Textblock in Einheiten (Absatz / Tabellenzeile) mit geschaetzter y-Position."""
        y = el.get("y") or 0.0
        wu = el.get("w") or 16.0
        out = []

        def walk(blocks, wu):
            nonlocal y
            for b in blocks:
                if b["kind"] == "table":
                    ncol = max((len(r) for r in b["rows"]), default=0)
                    if ncol == 1:            # einspaltige Layout-Tabelle wie normalen Text behandeln
                        cw = (b.get("colw") or [wu])[0] or wu
                        for r in b["rows"]:
                            walk(r[0]["blocks"], cw)
                            y += 0.08
                        continue
                    for i, r in enumerate(b["rows"]):
                        out.append(("row", y, b, i))
                        y += self.row_h(r, b.get("colw") or [], wu)
                else:
                    out.append(("blk", y, b))
                    y += self.est_h(b, wu)
        walk(el["blocks"], wu)
        # mit der von OneNote gespeicherten Hoehe kalibrieren, wenn sie plausibel ist
        y0, est, mh = el.get("y") or 0.0, y - (el.get("y") or 0.0), el.get("maxh")
        if mh and est > 1 and 0.7 < mh / est < 1.6:
            f = mh / est
            out = [(u[0], y0 + (u[1] - y0) * f) + tuple(u[2:]) for u in out]
            y = y0 + est * f
        return out, y

    def table_rows(self, tbl, idxs):
        rows = tbl["rows"]
        ncol = max(len(r) for r in rows)
        keep = [j for j in range(ncol) if any(j < len(r) and self.cell(r[j]) for r in rows)]
        if not keep:
            return ""
        L = []
        for i in idxs:
            r = rows[i]
            cells = [self.cell(r[j]) if j < len(r) else "" for j in keep]
            if not any(cells):
                continue
            L.append("| " + " | ".join(cells) + " |")
            if len(L) == 1:
                L.append("|" + "---|" * len(keep))
        return "\n".join(L)

    def ink_lines(self, infos):
        L, hl = [], []
        for i in infos + [None]:
            if i is not None and i["only_hl"]:
                hl.append(i)
                continue
            if hl:
                L.append(t("c_hls") + ", ".join("%s → %s" % (x["name"][4:7], U(x["path"])) for x in hl))
                hl = []
            if i is not None:
                L.append(self.ink(i))
        return L

    def page(self, pg, inks):
        E = self.E
        L = ["# S%02d · %s" % (pg["no"], pg["title"] or t("h_notitle"))]
        meta = [t("c_level") % pg["level"]]
        if pg.get("title_date"):
            meta.append(pg["title_date"])
        elif pg.get("created"):
            meta.append(t("h_created") + " " + E.fmt_dt(pg["created"]))
        if pg.get("modified"):
            meta.append(t("h_modified") + " " + E.fmt_dt(pg["modified"]))
        if inks:
            meta.append(t("c_crops") % len(inks))
        L.append(" · ".join(meta))
        L.append("")
        els = [e for e in E.reading_order(pg["elements"]) if not e.get("title")]
        units = {}
        for e in els:
            if e["kind"] == "outline":
                units[id(e)] = self.units(e)
        # jede Handschrift einem Ort zuordnen: auf Bild -> nach dem Bild; neben Text -> nach dem passenden Absatz
        after_el, after_unit, before_all = {}, {}, []
        for info in sorted(inks, key=lambda i: (i["y"], i["x"])):
            iy, ix = info["y"], info["x"]
            if info["on"] is not None and any(info["on"] is e for e in els):
                after_el.setdefault(id(info["on"]), []).append(info)
                continue
            best, bd = None, None
            for e in els:
                if e["kind"] != "outline":
                    continue
                us, yend = units[id(e)]
                if not (e["y"] - 0.5 <= iy <= yend + 0.5):
                    continue
                x0, x1 = e["x"], e["x"] + (e.get("w") or 16.0)
                d = 0.0 if x0 - 1 <= ix <= x1 + 1 else min(abs(ix - x0), abs(ix - x1))
                if bd is None or d < bd:
                    best, bd = e, d
            if best is not None and bd < 8:
                us = units[id(best)][0]
                k = -1
                for n, u in enumerate(us):
                    if u[1] <= iy:
                        k = n
                after_unit.setdefault((id(best), k), []).append(info)
                continue
            prev = None
            for e in els:
                if (e.get("y") or 0) <= iy:
                    prev = e
            if prev is None:
                before_all.append(info)
            else:
                after_el.setdefault(id(prev), []).append(info)
        L.extend(self.ink_lines(before_all))
        for e in els:
            if e["kind"] == "outline":
                us = units[id(e)][0]
                if (id(e), -1) in after_unit:
                    L.extend(self.ink_lines(after_unit[(id(e), -1)]))
                n = 0
                while n < len(us):
                    u = us[n]
                    if u[0] == "blk":
                        tx = self.blocks([u[2]]).strip()
                        if tx:
                            L.append(tx)
                        last = n
                        n += 1
                    else:
                        tbl, idxs = u[2], []
                        while n < len(us) and us[n][0] == "row" and us[n][2] is tbl:
                            idxs.append(us[n][3])
                            n += 1
                            if (id(e), n - 1) in after_unit:
                                break
                        tx = self.table_rows(tbl, idxs)
                        if tx:
                            L.append("")
                            L.append(tx)
                            L.append("")
                        last = n - 1
                    if (id(e), last) in after_unit:
                        L.extend(self.ink_lines(after_unit[(id(e), last)]))
            elif e["kind"] == "image":
                L.append(self.image(e))
            elif e["kind"] == "file":
                L.append(self.blocks([dict(e, level=0)]))
            if id(e) in after_el:
                L.extend(self.ink_lines(after_el[id(e)]))
            L.append("")
        return tidy("\n".join(L)).strip() + "\n"


GUIDE = """Leseversion für Claude (token-sparsam). So lesen:
1. Diese Übersicht, dann nur die benötigten Seiten-Dateien.
2. Formeln stehen als LaTeX ($...$) im Text.
3. Ausdrucke: der Text daneben ist OneNotes OCR (Formeln oft fehlerhaft). Bei Bedarf das Bild öffnen (→ ../bilder/…).
4. Handschrift (✍): nur als Bild-Ausschnitt zuverlässig lesbar (→ handschrift/…png; zeigt den Ausdruck darunter mit).
   Die OneNote-Erkennung ist nur ein Hinweis. Markierungen = Textmarker auf dem Ausdruck.
"""


def write_claude(E, pages, out_dir, section, log):
    base = os.path.join(out_dir, d("claude"))
    hdir = os.path.join(base, d("handwriting"))
    if os.path.isdir(base):
        import shutil
        shutil.rmtree(base, ignore_errors=True)
    os.makedirs(hdir, exist_ok=True)
    link_map = {}
    for pg in pages:
        pg["claude_md"] = "S%02d_%s.md" % (pg["no"], E.safe_name(pg["title"], 50))
        link_map[pg.get("html")] = pg["claude_md"]
    inks_per_page, jobs = {}, []
    for pg in pages:
        if not pg.get("strokes"):
            continue
        cl = cluster_strokes(pg["strokes"])
        infos, lines = build_crop_jobs(pg, cl, out_dir, d("handwriting") + "/")
        inks_per_page[pg["no"]] = infos
        jobs.append(lines)
    ok = render_crops(jobs, log)
    ncrops = 0
    for no, infos in inks_per_page.items():
        keep = [i for i in infos if os.path.exists(os.path.join(hdir, i["name"]))]
        ncrops += len(keep)
        inks_per_page[no] = keep
    w = Writer(E, pages, link_map)
    allp = [t("c_all") % section]
    rows = []
    for pg in pages:
        inks = inks_per_page.get(pg["no"], [])
        txt = w.page(pg, inks)
        with open(os.path.join(base, pg["claude_md"]), "w", encoding="utf-8") as fh:
            fh.write(txt)
        allp.append(txt)
        nimg = sum(1 for _ in E.iter_images(pg["elements"]))
        rows.append("| %d | %s%s | %s | %d | %d |" % (pg["no"], "  " * (pg["level"] - 1),
                                                      esc(pg["title"] or t("h_notitle")), pg["claude_md"], nimg, len(inks)))
    with open(os.path.join(base, d("all")), "w", encoding="utf-8") as fh:
        fh.write("\n---\n\n".join(allp))
    ov = [t("c_overview") % section, "", t("c_guide") % (d("images"), d("handwriting")),
          t("c_table"), "|---|---|---|---|---|"] + rows
    with open(os.path.join(base, d("overview")), "w", encoding="utf-8") as fh:
        fh.write("\n".join(ov) + "\n")
    if ncrops:
        from i18n import lang
        log(("Claude-Leseversion: %d Handschrift-Ausschnitte%s" if lang() == "de" else
             "Claude reading version: %d handwriting crops%s") % (ncrops, "" if ok else " (partial)"))
    return ncrops
