#!/usr/bin/env python3
"""Static site generator for the hobbies family knowledge-base hub.

Stdlib-only. Renders an EXPLICIT ALLOWLIST of safe content files into a
navigable static site under ``public/``.

PRIVACY POLICY (enforced, see issue #3):
  * ``sports/soccer/soccer.md`` and anything with account credentials is
    NEVER rendered.
  * The full names of minors are NEVER published. Swimmer logs
    (``sports/swimming/swimmers/*.md`` -- filenames are children's names)
    and volleyball rosters (``*team_members.xlsx``) are NOT rendered.
    Only non-identifying aggregates are emitted (e.g. "N swimmers").
  * When in doubt, content is OMITTED. Nothing outside the allowlist below
    is ever copied or rendered.

Run:  python3 scripts/build_pages.py
Output: ./public/
"""
from __future__ import annotations

import html
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public"

# ---------------------------------------------------------------------------
# EXPLICIT ALLOWLIST -- only these files are ever read or copied.
# ---------------------------------------------------------------------------

GARDENING_GUIDES = [
    ("Mango", "gardening/fruit_mango.md", "Picking mangoes by ripeness and variety."),
    ("Watermelon", "gardening/fruit_watermelon.md", "Reading the yellow patch and stem."),
    ("Dosakai", "gardening/veg_dosakai.md", "Yellow-skin cucumber; checking for bitterness."),
    ("Drumstick", "gardening/veg_drumstick.md", "Growing and harvesting moringa pods."),
]

GOLDEN_RULES = "sdev/50_golden_rules.md"

# Volleyball branding -- images only (no rosters, no minors).
VOLLEYBALL_LOGOS = [
    ("sports/volleyball/mission_impassibles/logo/shield_logo.png", "Shield emblem"),
    ("sports/volleyball/mission_impassibles/logo/spike_logo.png", "Spike mark"),
    ("sports/volleyball/mission_impassibles/logo/honey_badger_logo.png", "Honey badger mascot"),
    ("sports/volleyball/mission_impassibles/logo/vertical_logo.png", "Vertical lockup"),
]
VOLLEYBALL_SHIRT = "sports/volleyball/mission_impassibles/logo_on_shirt.jpg"
VOLLEYBALL_CONCEPTS = "sports/volleyball/mission_impassibles/_ss/logo/concepts.md"

SPORTS_INDEX = "sports/sports.md"

# Reference library -- safe public PDFs only (NO soccer/soccer.md, NO rosters,
# NO swimmer assessment forms naming a child).
REFERENCE_PDFS = [
    ("Carnatic Music Theory", "arts-music/theory/carnatic_music_theory1.pdf",
     "Carnatic music theory reference.", "Arts & Music"),
    ("Music Theory for Beginners", "arts-music/theory/beginners.pdf",
     "Introductory music theory.", "Arts & Music"),
    ("FIFA Laws of the Game", "sports/soccer/literature/03. Laws of the Game author FIFA.pdf",
     "Official FIFA Laws of the Game.", "Soccer"),
    ("FIFA Youth Football", "sports/soccer/literature/18. Youth Football author FIFA.pdf",
     "FIFA youth football guidance.", "Soccer"),
    ("Specialized Stumpjumper Manual", "sports/cycling/specialized/2016_stumpjumper_0000051143_R3.pdf",
     "2016 Stumpjumper owner's manual.", "Cycling"),
    ("Texas Medicaid Resources (Autism)", "autism/Medicaid Resources -  English.pdf",
     "Texas Medicaid resources for autism support (English).", "Autism Resources"),
    ("12 Lessons from Japan", "sdev/12_lessons_from_japan.pdf",
     "Life-lessons reading.", "Self Development"),
    ("Good Reminders", "sdev/good_reminders.pdf",
     "Daily good reminders.", "Self Development"),
    ("How to Speak", "sdev/how_to_speak.pdf",
     "Notes on speaking well.", "Self Development"),
    ("Growth Signs", "sdev/growth_signs.pdf",
     "Signs of personal growth.", "Self Development"),
]

# Swimming: aggregate-only. We deliberately do NOT name swimmers. We count the
# per-swimmer log files to report a non-identifying aggregate.
SWIMMER_LOG_DIR = "sports/swimming/swimmers"
SWIMMING_PUBLIC_GUIDES = [
    ("Freestyle", "sports/swimming/freestyle.md"),
    ("Healthy Practices", "sports/swimming/healthy_practices.md"),
    ("Training", "sports/swimming/training.md"),
]

CAVEAT = (
    "Provenance: rendered verbatim from this repo's source files by "
    "<code>scripts/build_pages.py</code>. Nothing is fabricated. "
    "Personal data about minors is intentionally omitted (see privacy policy)."
)

# ---------------------------------------------------------------------------
# Minimal, dependency-free Markdown -> HTML.
# ---------------------------------------------------------------------------

def _inline(text: str) -> str:
    text = html.escape(text)
    # links: bare urls
    text = re.sub(r"(https?://[^\s<>]+)", r'<a href="\1">\1</a>', text)
    # bold
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # inline code
    text = re.sub(r"`(.+?)`", r"<code>\1</code>", text)
    return text


def md_to_html(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    list_stack: list[int] = []  # indent widths

    def close_lists(to_depth: int = 0) -> None:
        while len(list_stack) > to_depth:
            out.append("</ul>")
            list_stack.pop()

    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()
        if not line.strip():
            close_lists()
            i += 1
            continue

        # tables
        if "|" in line and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]*$", lines[i + 1]):
            close_lists()
            header = [c.strip() for c in line.strip().strip("|").split("|")]
            out.append("<table><thead><tr>")
            out.extend(f"<th>{_inline(c)}</th>" for c in header)
            out.append("</tr></thead><tbody>")
            i += 2
            while i < len(lines) and "|" in lines[i]:
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
                i += 1
            out.append("</tbody></table>")
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            close_lists()
            lvl = len(m.group(1))
            out.append(f"<h{lvl}>{_inline(m.group(2))}</h{lvl}>")
            i += 1
            continue

        m = re.match(r"^(\s*)[-*]\s+(.*)$", raw)
        if m:
            indent = len(m.group(1).replace("\t", "    "))
            depth = indent // 4 + 1
            while len(list_stack) < depth:
                out.append("<ul>")
                list_stack.append(indent)
            while len(list_stack) > depth:
                out.append("</ul>")
                list_stack.pop()
            out.append(f"<li>{_inline(m.group(2))}</li>")
            i += 1
            continue

        # numbered list -> ordered, rendered as simple paragraphs-in-list
        m = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m:
            close_lists()
            # gather consecutive numbered items
            items = []
            while i < len(lines):
                mm = re.match(r"^\s*\d+\.\s+(.*)$", lines[i].rstrip())
                if not mm:
                    break
                items.append(mm.group(1))
                i += 1
            out.append("<ol>")
            out.extend(f"<li>{_inline(it)}</li>" for it in items)
            out.append("</ol>")
            continue

        close_lists()
        out.append(f"<p>{_inline(line)}</p>")
        i += 1

    close_lists()
    return "\n".join(out)


# ---------------------------------------------------------------------------
# HTML page scaffolding.
# ---------------------------------------------------------------------------

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--ink:#222;--muted:#666;--accent:#1b3a5b;--line:#e3e3df}
*{box-sizing:border-box}
body{margin:0;font:16px/1.6 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{background:var(--accent);color:#fff;padding:1.2rem 1.5rem}
header a{color:#fff;text-decoration:none}
header h1{margin:0;font-size:1.3rem}
nav{background:#11263c;padding:.5rem 1.5rem}
nav a{color:#cfe0f0;margin-right:1rem;text-decoration:none;font-size:.92rem}
nav a:hover{color:#fff}
main{max-width:960px;margin:0 auto;padding:1.5rem}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:1rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1rem;text-decoration:none;color:var(--ink);display:block;transition:.15s}
.card:hover{box-shadow:0 4px 14px rgba(0,0,0,.08);transform:translateY(-2px)}
.card h3{margin:.1rem 0 .4rem}
.card p{margin:0;color:var(--muted);font-size:.9rem}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:1rem}
.gallery figure{margin:0;background:#fff;border:1px solid var(--line);border-radius:10px;padding:.8rem;text-align:center}
.gallery img{max-width:100%;height:160px;object-fit:contain}
.gallery figcaption{margin-top:.5rem;color:var(--muted);font-size:.9rem}
.content{background:#fff;border:1px solid var(--line);border-radius:10px;padding:1.2rem 1.6rem}
.content table{border-collapse:collapse;width:100%;margin:1rem 0}
.content th,.content td{border:1px solid var(--line);padding:.4rem .6rem;text-align:left}
.content th{background:#f0f3f6}
.golden ol{columns:2;column-gap:2.5rem}
.golden li{break-inside:avoid;margin:.2rem 0}
.caveat{margin-top:1.5rem;padding:.8rem 1rem;background:#fff8e6;border:1px solid #f0e0a8;border-radius:8px;color:#705a00;font-size:.85rem}
footer{max-width:960px;margin:2rem auto;padding:1rem 1.5rem;color:var(--muted);font-size:.82rem;border-top:1px solid var(--line)}
.ref-group{margin-bottom:1.5rem}
.ref-group h3{border-bottom:2px solid var(--line);padding-bottom:.3rem}
a.btn{display:inline-block;margin-top:.4rem;color:var(--accent);font-weight:600;text-decoration:none}
@media print{header,nav,footer{display:none}.golden ol{columns:2}}
"""

NAV = [
    ("Home", "index.html"),
    ("Gardening", "gardening.html"),
    ("50 Golden Rules", "golden_rules.html"),
    ("Volleyball Branding", "volleyball.html"),
    ("Family Sports", "sports.html"),
    ("Reference Library", "reference.html"),
]


def page(title: str, body: str, depth_prefix: str = "") -> str:
    nav = "".join(f'<a href="{depth_prefix}{href}">{html.escape(t)}</a>' for t, href in NAV)
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} - Family Hobbies Hub</title>
<style>{CSS}</style>
</head><body>
<header><h1><a href="{depth_prefix}index.html">Family Hobbies & Knowledge Hub</a></h1></header>
<nav>{nav}</nav>
<main>
{body}
<div class="caveat">{CAVEAT}</div>
</main>
<footer>Generated by <code>scripts/build_pages.py</code> (stdlib only). Personal data about minors omitted by policy. Source: vamseeachanta/hobbies.</footer>
</body></html>"""


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def copy_asset(rel: str, dest_rel: str) -> str:
    src = ROOT / rel
    dst = OUT / dest_rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dest_rel


# ---------------------------------------------------------------------------
# Page builders
# ---------------------------------------------------------------------------

def build_index() -> None:
    cards = [
        ("Gardening Guides", "gardening.html", "Picking guides for mango, watermelon, dosakai, drumstick."),
        ("50 Golden Rules", "golden_rules.html", "A printable page of life principles."),
        ("Volleyball Branding", "volleyball.html", "Mission Impassibles logo gallery & shirt mockup."),
        ("Family Sports", "sports.html", "Swimming, tennis, soccer, cycling activity index."),
        ("Reference Library", "reference.html", "Carnatic theory, FIFA Laws, bike manual, autism resources."),
    ]
    body = ["<h2>Welcome</h2>",
            "<p>A small family knowledge base: gardening know-how, sports activities, team branding, and a reference shelf of PDFs.</p>",
            '<div class="cards">']
    for t, href, desc in cards:
        body.append(f'<a class="card" href="{href}"><h3>{html.escape(t)}</h3><p>{html.escape(desc)}</p></a>')
    body.append("</div>")
    (OUT / "index.html").write_text(page("Home", "\n".join(body)), encoding="utf-8")


def build_gardening() -> None:
    body = ["<h2>Gardening Picking Guides</h2>", '<div class="cards">']
    for name, _, desc in GARDENING_GUIDES:
        slug = name.lower()
        body.append(f'<a class="card" href="gardening_{slug}.html"><h3>{html.escape(name)}</h3><p>{html.escape(desc)}</p></a>')
    body.append("</div>")
    (OUT / "gardening.html").write_text(page("Gardening", "\n".join(body)), encoding="utf-8")

    for name, rel, _ in GARDENING_GUIDES:
        slug = name.lower()
        content = md_to_html(read(rel))
        inner = f'<h2>{html.escape(name)}</h2><div class="content">{content}</div><p><a href="gardening.html">&larr; All gardening guides</a></p>'
        (OUT / f"gardening_{slug}.html").write_text(page(f"{name} - Gardening", inner), encoding="utf-8")


def build_golden_rules() -> None:
    content = md_to_html(read(GOLDEN_RULES))
    inner = f'<h2>50 Golden Rules</h2><div class="content golden">{content}</div>'
    (OUT / "golden_rules.html").write_text(page("50 Golden Rules", inner), encoding="utf-8")


def build_volleyball() -> None:
    body = ["<h2>Mission Impassibles - Volleyball Branding</h2>",
            "<p>Logo iterations and the team shirt mockup for the family volleyball team.</p>",
            "<h3>Logo Gallery</h3>", '<div class="gallery">']
    for rel, caption in VOLLEYBALL_LOGOS:
        dest = copy_asset(rel, "assets/volleyball/" + Path(rel).name)
        body.append(f'<figure><img src="{dest}" alt="{html.escape(caption)}"><figcaption>{html.escape(caption)}</figcaption></figure>')
    body.append("</div>")

    shirt_dest = copy_asset(VOLLEYBALL_SHIRT, "assets/volleyball/" + Path(VOLLEYBALL_SHIRT).name)
    body.append("<h3>Shirt Mockup</h3>")
    body.append(f'<div class="gallery"><figure><img src="{shirt_dest}" alt="Logo on shirt"><figcaption>Logo on team shirt</figcaption></figure></div>')

    body.append("<h3>Design Concepts</h3>")
    body.append(f'<div class="content">{md_to_html(read(VOLLEYBALL_CONCEPTS))}</div>')
    (OUT / "volleyball.html").write_text(page("Volleyball Branding", "\n".join(body)), encoding="utf-8")


def build_sports() -> None:
    # Count anonymized swimmer logs (no names, just a count).
    swim_dir = ROOT / SWIMMER_LOG_DIR
    swimmer_count = len([p for p in swim_dir.glob("*.md")]) if swim_dir.exists() else 0

    body = ["<h2>Family Sports Activity Index</h2>",
            "<p>Categories of family sporting activity. Individual children's logs and rosters are intentionally not published.</p>",
            '<div class="cards">']
    cats = [
        ("Swimming", f"{swimmer_count} swimmers tracked (logs kept private). See public stroke & training guides below."),
        ("Tennis", "Adaptive group lessons (Aceing Autism, Houston)."),
        ("Soccer", "Recreational league play. (League registration details kept private.)"),
        ("Cycling", "Family mountain biking (Specialized Stumpjumper)."),
        ("Volleyball", "Mission Impassibles team - see the branding gallery."),
    ]
    for name, desc in cats:
        body.append(f'<div class="card"><h3>{html.escape(name)}</h3><p>{html.escape(desc)}</p></div>')
    body.append("</div>")

    body.append("<h3>Activity Notes</h3>")
    body.append(f'<div class="content">{md_to_html(read(SPORTS_INDEX))}</div>')

    body.append("<h3>Swimming Guides (general, no personal data)</h3>")
    body.append('<div class="cards">')
    for name, rel in SWIMMING_PUBLIC_GUIDES:
        if (ROOT / rel).exists():
            slug = "swim_" + name.lower().replace(" ", "_")
            body.append(f'<a class="card" href="{slug}.html"><h3>{html.escape(name)}</h3><p>Swimming guide.</p></a>')
            inner = f'<h2>{html.escape(name)}</h2><div class="content">{md_to_html(read(rel))}</div><p><a href="sports.html">&larr; Family sports</a></p>'
            (OUT / f"{slug}.html").write_text(page(f"{name} - Swimming", inner), encoding="utf-8")
    body.append("</div>")

    (OUT / "sports.html").write_text(page("Family Sports", "\n".join(body)), encoding="utf-8")


def build_reference() -> None:
    groups: dict[str, list] = {}
    for title, rel, desc, group in REFERENCE_PDFS:
        if not (ROOT / rel).exists():
            continue
        dest = copy_asset(rel, "assets/pdf/" + Path(rel).name)
        groups.setdefault(group, []).append((title, dest, desc))

    body = ["<h2>Reference Library</h2>",
            "<p>Categorized PDF references. Click to open each document.</p>"]
    for group in sorted(groups):
        body.append(f'<div class="ref-group"><h3>{html.escape(group)}</h3><div class="cards">')
        for title, dest, desc in groups[group]:
            body.append(
                f'<div class="card"><h3>{html.escape(title)}</h3>'
                f'<p>{html.escape(desc)}</p>'
                f'<a class="btn" href="{dest}">Open PDF &rarr;</a></div>'
            )
        body.append("</div></div>")
    (OUT / "reference.html").write_text(page("Reference Library", "\n".join(body)), encoding="utf-8")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    build_index()
    build_gardening()
    build_golden_rules()
    build_volleyball()
    build_sports()
    build_reference()
    # nojekyll so GitHub Pages serves _ss/assets dirs untouched
    (OUT / ".nojekyll").write_text("", encoding="utf-8")
    pages = sorted(p.name for p in OUT.glob("*.html"))
    print(f"Built {len(pages)} HTML pages into {OUT}")
    for p in pages:
        print("  -", p)


if __name__ == "__main__":
    main()
