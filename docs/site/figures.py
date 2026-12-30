"""Puts the figures into the start page: python3 docs/site/figures.py prints docs/site/index.html with an <svg> for each line <!-- figure NAME -->.

An SVG in an <img> cannot load the font of the page, so the figures stand in the page itself. assets/NAME.svg and assets/NAME-phone.svg stay
the only source. Ids and classes get the name of the figure in front, so two figures, or a figure and the page, never share a rule."""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def figure(name, phone):
    """One figure with its own ids and classes, in the font of the page, without its empty side margins."""
    me, cut = name + ("-phone" if phone else ""), 10 if phone else 22
    svg = re.sub(r"<!--.*?-->\n?", "", (ROOT / f"assets/{me}.svg").read_text())
    head, css, body = re.fullmatch(r"(.*?)<style>(.*?)</style>(.*)", svg, re.S).groups()
    css = re.sub(r"\.mono\{[^}]*\}", "", css) if "mono" not in body else css
    css = re.sub(r"\.(?=[a-z])", f".{me}-", css)
    css = re.sub(r"(?<![\w-])text\{", f":where(#{me}) text{{", css)
    css = re.sub(r"font-family:[^;}]+", "font-family:inherit", css, count=1)
    head = re.sub(r'viewBox="0 0 (\d+) (\d+)" width="\d+"', lambda m: f'id="{me}" class="fig {"phone" if phone else "wide"}" viewBox="{cut} 0 {int(m[1]) - 2 * cut} {m[2]}" width="{int(m[1]) - 2 * cut}"', head)
    head = head.replace('"title desc"', f'"{me}-title {me}-desc"').replace('id="title"', f'id="{me}-title"').replace('id="desc"', f'id="{me}-desc"')
    body = re.sub(r'class="([^"]+)"', lambda m: 'class="' + " ".join(f"{me}-{c}" for c in m[1].split()) + '"', body)
    out = f"{head}<style>{css}</style>{body}".strip()
    ET.fromstring(out)      # it is still a whole picture
    return out


def page():
    text = (ROOT / "docs/site/index.html").read_text()
    out = re.sub(r"<!-- figure ([\w-]+) -->", lambda m: figure(m[1], False) + "\n" + figure(m[1], True), text)
    ids = re.findall(r'\sid="([^"]+)"', out)
    double = {i for i in ids if ids.count(i) > 1}
    if double or re.search(r'<img[^>]+\.svg"|<source[^>]+\.svg"', out):
        sys.exit(f"docs/site/index.html: ids that stand twice {sorted(double)}, or a figure in an <img>: write <!-- figure NAME -->")
    return out


if __name__ == "__main__":
    print(page(), end="")
