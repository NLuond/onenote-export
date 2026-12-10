"""
Vollstaendigkeitspruefung eines Exports gegen die .one-Datei.

    python tests/verify_export.py Abschnitt.one Abschnitt_export

Prueft:
  * jeder Textabsatz der aktuellen Seiten steht in index.html und (falls vorhanden) in for_claude/
  * alle lokalen Links/Bilder in index.html existieren
  * keine doppelten Bild-/Anhang-Dateien, keine leeren Dateien
Exit-Code 1 bei Problemen.
"""
import glob
import hashlib
import html
import os
import re
import sys
import unicodedata
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from onestore import OneStore, ExtGUID  # noqa: E402
import onenote_export as E  # noqa: E402


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[\\*_~`\[\]|#$^]", "", s)
    s = s.replace("<sup>", "").replace("</sup>", "").replace("<sub>", "").replace("</sub>", "")
    return re.sub(r"\s+", "", s)


def main(one, exp):
    st = OneStore(one)
    raw = open(os.path.join(exp, "index.html"), encoding="utf-8").read()
    page_html = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", raw)
    html_text = norm(html.unescape(re.sub(r"<[^>]+>", "", page_html)))
    md_files = glob.glob(os.path.join(exp, "for_claude", "S*.md"))
    md_raw = "".join(open(f, encoding="utf-8").read() for f in md_files)
    md_text = norm(re.sub(r"\]\([^)]*\)", "]", md_raw)) if md_files else None   # Link-Ziele ignorieren
    problems, n = [], 0
    for no, g in enumerate(E.section_pages(st), 1):
        sp = st.spaces[g]
        seen, stack = set(), [sp.roots.get(1), sp.roots.get(2)]
        while stack:
            oid = stack.pop()
            if oid is None or oid in seen:
                continue
            seen.add(oid)
            o = sp.get(oid)
            if o is None or not o.props:
                continue
            for v in o.props.props.values():
                for x in (v if isinstance(v, list) else [v]):
                    if isinstance(x, ExtGUID):
                        stack.append(x)
        for oid in seen:
            o = sp.get(oid)
            if o is None or o.type != "RichTextOENode":
                continue
            segs, _ = E.paragraph_segments(sp, o)
            # Textstuecke zwischen Formeln/Zeilenumbruechen einzeln pruefen
            chunks, cur = [], ""
            for s in segs:
                if s["t"] == "text":
                    cur += s.get("text", "")
                else:
                    chunks.append(cur)
                    cur = ""
            chunks.append(cur)
            chunks = [norm(c) for c in chunks if norm(c)]
            if not chunks:
                continue
            n += 1
            for c in chunks:
                if c not in html_text:
                    problems.append("S%d HTML fehlt: %r" % (no, c[:60]))
                if md_text is not None and c not in md_text:
                    problems.append("S%d for_claude fehlt: %r" % (no, c[:60]))
    for m in re.finditer(r'(?:src|href)="([^"#][^"]*)"', raw):
        t = html.unescape(m.group(1))
        if not t.startswith(("http", "onenote:", "mailto")) and not os.path.exists(os.path.join(exp, unquote(t))):
            problems.append("toter Link: " + t)
    hashes = {}
    for root, dirs, files in os.walk(exp):
        if "for_claude" in root or root == exp:
            continue
        for f in files:
            p = os.path.join(root, f)
            data = open(p, "rb").read()
            if not data:
                problems.append("leere Datei: " + p)
            if f.lower().endswith((".svg", ".html")):
                continue
            if f.endswith(".png") and os.path.exists(p[:-4] + ".emf"):
                continue
            hashes.setdefault(hashlib.sha256(data).hexdigest(), []).append(os.path.relpath(p, exp))
    for v in hashes.values():
        if len(v) > 1:
            problems.append("Duplikat: " + ", ".join(v))
    print("Absaetze geprueft: %d · Dateien: %d · Probleme: %d" % (n, len(hashes), len(problems)))
    for p in problems[:30]:
        print("  " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
