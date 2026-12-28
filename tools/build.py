#!/usr/bin/env python3
"""Generates the static site: home, blog index, post pages, redirects, sitemap, 404.

Run from the repo root:  python3 tools/build.py
Source data for posts lives in tools/posts.json (exported from the old WordPress site).
"""
import json, html, math, os, re, struct
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from articles import ARTICLES, COVER, RELATED

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://latenightbirds.com"
EMAIL = "mail@latenightbirds.com"
SOCIAL = [
    ("LinkedIn", "https://linkedin.com/in/shamims"),
    ("Facebook", "https://facebook.com/NasirUShamim"),
    ("X", "https://x.com/nusagain"),
]

AUTHOR = {
    "name": "Nasir Uddin Shamim",
    "role": "Head of Ideas, LateNightBirds LLC",
    "photo": "/assets/author/nasir-uddin-shamim.jpg",
    "bio": "Nasir Uddin Shamim is Head of Ideas at LateNightBirds LLC. He is based in Dhaka, Bangladesh, and works in SEO and digital marketing. In 2018 he founded NShamimPRO, an online training platform for blogging and SEO.",
}
YEAR = datetime.now().year
FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
         '<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&'
         'family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;0,8..60,700;1,8..60,400;1,8..60,600&display=swap" rel="stylesheet">')


def nodash(s):
    """Remove em/en dashes from copy."""
    s = re.sub(r"(\d)\s?[–—]\s?(\d)", r"\1-\2", s)
    s = re.sub(r"\s[–—]\s", ", ", s)
    s = re.sub(r"[–—]", "-", s)
    return s


# ---------- posts ----------
def img_size(path):
    try:
        from PIL import Image
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def clean_post(raw):
    h = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    h = re.sub(r"<hr[^>]*/?>", "", h)
    h = re.sub(r'\s(class|decoding|loading)="[^"]*"', "", h)
    h = h.replace("&nbsp;", " ")
    h = re.sub(r"<(/?)h3", r"<\1h2", h)

    def fig(m):
        block = m.group(0)
        src = re.search(r'src="([^"]+)"', block)
        if not src:
            return re.sub(r"</?figure[^>]*>", "", block)
        base = os.path.basename(re.sub(r"^https://web\.archive\.org/web/\d+im_/", "", src.group(1))) if src else ""
        f = ROOT / "blog" / "img" / base
        if not f.exists():
            return ""
        alt = re.search(r'alt="([^"]*)"', block)
        wh = img_size(f)
        dims = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
        return f'<figure><img src="/blog/img/{base}" alt="{alt.group(1) if alt else ""}"{dims} loading="lazy"></figure>'

    h = re.sub(r"<figure.*?</figure>", fig, h, flags=re.S)
    h = re.sub(r"<table", '<div class="tablewrap"><table', h)
    h = h.replace("</table>", "</table></div>")
    h = re.sub(r'\sstyle="[^"]*"', "", h)
    return nodash(h)


def load_posts():
    data = json.load(open(ROOT / "tools" / "posts.json"))
    posts = []
    for p in data:
        title = nodash(html.unescape(p["title"]["rendered"]))
        body = clean_post(p["content"]["rendered"])
        text = html.unescape(re.sub(r"<[^>]+>", " ", body))
        text = re.sub(r"\s+", " ", text).strip()
        first = re.search(r"<p>(.*?)</p>", body, flags=re.S)
        lead = html.unescape(re.sub(r"<[^>]+>", "", first.group(1))) if first else text
        excerpt = lead if len(lead) > 90 else text[:200]
        if len(excerpt) > 175:
            excerpt = excerpt[:172].rsplit(" ", 1)[0].rstrip(",;:") + "..."
        feat = os.path.basename(p["_embedded"]["feat"][0]) if p["_embedded"]["feat"] else ""
        dt = datetime.fromisoformat(p["date"])
        posts.append(dict(
            slug=p["slug"], title=title, body=body, excerpt=excerpt, img=feat,
            date=dt, pretty=dt.strftime("%B %-d, %Y"), iso=dt.date().isoformat(),
            mins=max(1, math.ceil(len(text.split()) / 230)),
        ))
    for a in ARTICLES:
        dt = datetime.fromisoformat(a["date"])
        body = nodash(a["body"].strip())
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", body))).strip()
        posts.append(dict(
            slug=a["slug"], title=nodash(a["title"]), body=body, excerpt=nodash(a["excerpt"]),
            img=f"cover-{a['slug']}.svg", date=dt, pretty=dt.strftime("%B %-d, %Y"), iso=dt.date().isoformat(),
            mins=max(1, math.ceil(len(text.split()) / 230)),
            takeaways=[nodash(t) for t in a["takeaways"]],
            flow=[nodash(t) for t in a.get("flow", [])],
            faqs=[(nodash(q), nodash(v)) for q, v in a["faqs"]],
        ))
    posts.sort(key=lambda x: x["date"], reverse=True)
    return posts


# ---------- search snippets ----------
# Descriptions for posts whose opening lines make a poor search snippet.
META_DESC = {
    "i-dont-feel-like-writing-blogging-the-fixes": "Lost the drive to write or blog? Here are the common reasons it happens and practical fixes to get you publishing again.",
    "is-ai-killing-seo-internet-marketing": "Is AI killing SEO and internet marketing? A plain look at what is changing, what is not, and what it means for people who work in the field.",
    "ways-to-search-on-google-that-always-gives-you-better-result-10-tricks": "Ten simple Google search tricks that help you find better results faster.",
    "why-consistency-matters-in-blogging-9-reasons": "Nine reasons consistency matters in blogging, and why publishing on a regular schedule helps your blog grow.",
    "how-to-automate-seo-with-claude": "Automate SEO work with Claude: what data to gather, 13 copy-ready prompts and a checklist you can run every month.",
}


def page_title(title, brand="LateNightBirds"):
    """Add the brand only when the result still fits in a search result."""
    full = f"{title} | {brand}"
    return full if len(full) <= 65 else title


def meta_desc(slug, text, limit=160):
    """Whole sentences up to the limit, or a clean cut at a word."""
    if slug in META_DESC:
        return META_DESC[slug]
    if len(text) <= limit:
        return text
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text):
        if len(out) + len(s) + 1 > limit:
            break
        out = f"{out} {s}".strip()
    if len(out) >= 70:
        return out
    return text[: limit - 3].rsplit(" ", 1)[0].rstrip(",;:.") + "..."


def llms_txt(posts):
    """Plain-text map of the site for AI assistants (llmstxt.org)."""
    lines = ["# LateNightBirds", "",
             "> LateNightBirds LLC is an AI marketing and automation agency.", "",
             "## Main pages", "",
             f"- [Home]({SITE}/): services and contact",
             f"- [About]({SITE}/about/): the company and its Head of Ideas, {AUTHOR['name']}",
             f"- [Blog]({SITE}/blog/): articles on SEO, AI search, content and marketing automation",
             f"- [Fliplo]({SITE}/fliplo/): a simple frame-by-frame animation app for iPhone and iPad", "",
             "## Articles", ""]
    lines += [f"- [{p['title']}]({SITE}/blog/{p['slug']}/): {meta_desc(p['slug'], p['excerpt'])}" for p in posts]
    lines += ["", "## Fliplo guides", ""]
    lines += [f"- [{g['title']}]({SITE}/fliplo/guides/{g['slug']}/): {g['desc']}" for g in GUIDES]
    return "\n".join(lines) + "\n"


# ---------- shared chrome ----------
def head(title, desc, path, og_type="website", extra=""):
    t = html.escape(title)
    d = html.escape(desc)
    url = SITE + path
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t}</title>
<meta name="description" content="{d}">
<link rel="canonical" href="{url}">
<meta property="og:site_name" content="LateNightBirds">
<meta property="og:title" content="{t}">
<meta property="og:description" content="{d}">
<meta property="og:type" content="{og_type}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/assets/og.png">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#fffefd">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
{FONTS}
<link rel="stylesheet" href="/styles.css">
<script>try{{var t=localStorage.getItem('theme');if(t)document.documentElement.dataset.theme=t;else if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark'}}catch(e){{}}</script>
{extra}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
'''


def header(active):
    def a(href, label, key):
        cls = ' class="active"' if active == key else ""
        return f'<a href="{href}"{cls}>{label}</a>'
    return f'''<header class="header" id="hdr"><div class="header-in">
  <a class="brand" href="/" aria-label="LateNightBirds home"><img src="/assets/logo-mark.svg" alt="" width="34" height="34"><span>Late<b>Night</b>Birds<sup>®</sup></span></a>
  <button class="menu" id="menuBtn" aria-label="Menu" aria-expanded="false"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
  <nav class="nav" id="nav" aria-label="Primary">
    {a("/", "Home", "home")}
    {a("/#services", "Services", "services")}
    {a("/#process", "Process", "process")}
    {a("/#results", "Results", "results")}
    {a("/about/", "About", "about")}
    {a("/blog/", "Blog", "blog")}
    <button class="toggle" id="themeToggle" aria-label="Toggle dark mode"><span></span></button>
    <a class="btn btn-solid btn-sm" href="/#contact">Book a Call <i>→</i></a>
  </nav>
</div></header>
'''


def social_links():
    return "".join(f'<a href="{url}" rel="me noopener" target="_blank">{name}</a>' for name, url in SOCIAL)


def footer():
    return f'''<footer class="footer" id="contact">
  <div class="cta-band">
    <p class="eyebrow">Have an idea?</p>
    <h2>Let's build something <em>together.</em></h2>
    <a class="btn btn-solid big" href="mailto:{EMAIL}?subject=Free%20Growth%20Audit">Book a Free Growth Audit <i>→</i></a>
  </div>
  <div class="foot">
    <div>
      <a class="brand" href="/"><img src="/assets/logo-mark.svg" alt="" width="34" height="34"><span>Late<b>Night</b>Birds<sup>®</sup></span></a>
      <p>An AI marketing and automation agency. We build growth systems that keep working after the office lights go off.</p>
    </div>
    <div><h4>Explore</h4><a href="/#services">Services</a><a href="/#process">Process</a><a href="/#results">Results</a><a href="/about/">About us</a><a href="/blog/">Blog</a></div>
    <div><h4>Contact</h4><a href="mailto:{EMAIL}">{EMAIL}</a>{social_links()}<a href="/#top">Back to top ↑</a></div>
  </div>
  <div class="legal"><span>© {YEAR} LateNightBirds LLC. All rights reserved.</span><span>Made with <span class="heart">♥</span> after dark</span></div>
</footer>
<script src="/script.js"></script>
</body>
</html>
'''


def card(p, tag="h3"):
    return (f'<a class="post-card" href="/blog/{p["slug"]}/"><img src="/blog/img/{p["img"]}" alt="" loading="lazy" width="720" height="480">'
            f'<div><{tag}>{html.escape(p["title"])}</{tag}><p class="pmeta">{p["pretty"]} · {p["mins"]} min read</p></div></a>')


# ---------- pages ----------
BANNER = '''<svg viewBox="0 0 800 260" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
  <defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="var(--sky-top)"/><stop offset="1" stop-color="var(--sky-bot)"/></linearGradient></defs>
  <rect width="800" height="260" fill="url(#sky)"/>
  <g class="stars" fill="var(--star)">
    <circle cx="60" cy="40" r="1.6"/><circle cx="140" cy="90" r="1.2"/><circle cx="230" cy="30" r="1.8"/><circle cx="330" cy="70" r="1.2"/>
    <circle cx="430" cy="25" r="1.6"/><circle cx="520" cy="95" r="1.2"/><circle cx="610" cy="40" r="1.8"/><circle cx="700" cy="85" r="1.4"/>
    <circle cx="760" cy="30" r="1.2"/><circle cx="90" cy="150" r="1"/><circle cx="380" cy="140" r="1"/><circle cx="560" cy="150" r="1"/>
  </g>
  <circle cx="640" cy="78" r="30" fill="var(--moon)"/><circle cx="652" cy="70" r="27" fill="var(--sky-top)" opacity=".92"/>
  <g fill="none" stroke="var(--star)" stroke-width="2.2" stroke-linecap="round">
    <path class="bird b1" d="M300 110q10-12 20 0q10-12 20 0"/><path class="bird b2" d="M370 80q7-9 14 0q7-9 14 0"/><path class="bird b3" d="M250 60q6-8 12 0q6-8 12 0"/>
  </g>
  <g fill="var(--city)">
    <rect x="0" y="190" width="70" height="70"/><rect x="70" y="170" width="50" height="90"/><rect x="120" y="200" width="80" height="60"/>
    <rect x="200" y="160" width="46" height="100"/><rect x="246" y="195" width="90" height="65"/><rect x="336" y="175" width="54" height="85"/>
    <rect x="390" y="205" width="100" height="55"/><rect x="490" y="165" width="48" height="95"/><rect x="538" y="195" width="90" height="65"/>
    <rect x="628" y="178" width="60" height="82"/><rect x="688" y="200" width="112" height="60"/>
  </g>
  <g fill="var(--window)">
    <rect x="80" y="185" width="6" height="8"/><rect x="96" y="205" width="6" height="8"/><rect x="210" y="175" width="6" height="8"/>
    <rect x="224" y="195" width="6" height="8"/><rect x="346" y="190" width="6" height="8"/><rect x="500" y="180" width="6" height="8"/>
    <rect x="514" y="200" width="6" height="8"/><rect x="640" y="192" width="6" height="8"/>
  </g>
</svg>'''


def home(posts):
    desc = ("LateNightBirds LLC is an AI marketing and automation agency. AI-focused SEO, content, link acquisition "
            "and workflow automation built to attract, convert and scale.")
    org = {"@context": "https://schema.org", "@type": "Organization", "name": "LateNightBirds LLC", "url": SITE,
           "logo": SITE + "/assets/logo-mark.svg", "email": EMAIL,
           "description": "AI marketing and automation agency"}
    extra = f'<script type="application/ld+json">{json.dumps(org)}</script>'
    out = head("LateNightBirds | AI Marketing & Automation Agency", desc, "/", extra=extra)
    out += header("home")
    out += f'''<main id="main"><div class="page" id="top"><div class="frame">
<section class="hero">
  <div class="banner" role="img" aria-label="Night sky with a crescent moon, stars and birds in flight over a quiet city">{BANNER}</div>
  <div class="hero-row">
    <div class="avatar"><img src="/assets/logo-mark.svg" alt="LateNightBirds logo" width="92" height="92"></div>
    <div class="cta-row">
      <a class="btn btn-solid" href="mailto:{EMAIL}?subject=Free%20Growth%20Audit">Book a Free Growth Audit <i>→</i></a>
      <a class="btn btn-ghost" href="#services">See Services <i>→</i></a>
    </div>
  </div>
  <div class="intro">
    <h1>AI marketing &amp; automation that <em>works the night shift.</em></h1>
    <p class="meta"><span class="dot"></span> AI Marketing &amp; Automation Agency · LateNightBirds LLC</p>
    <p class="lede">We build search, content and automation systems that attract, convert and scale, so your growth keeps compounding long after the office lights go off. No vanity metrics. No guesswork. Just revenue.</p>
  </div>
  <ul class="stats" aria-label="Agency highlights">
    <li><b data-count="20" data-suffix="+">20+</b><span>Years combined experience</span></li>
    <li><b data-count="350" data-suffix="+">350+</b><span>Happy clients</span></li>
    <li><b data-count="98" data-suffix="%">98%</b><span>Client satisfaction</span></li>
  </ul>
</section>

<section class="block reveal">
  <h2 class="eyebrow">Sound familiar?</h2>
  <p class="statement">Lots of businesses are <em>“doing marketing”</em> without growing. Content that doesn't convert. Ads that burn cash. Rankings below competitors who aren't even better.</p>
  <p class="sub">We replace the noise with clarity: AI-assisted systems engineered to attract, convert and scale.</p>
</section>

<section class="block reveal" id="services">
  <h2 class="eyebrow">What we do</h2>
  <div class="cards">
    <article class="card"><span class="num">01</span><h3>AI-Focused SEO</h3><p>Get found by customers already searching for what you offer. We build search visibility that compounds over time, from ecommerce to SaaS, instead of rankings that disappear.</p></article>
    <article class="card"><span class="num">02</span><h3>Content &amp; Ethical Link Acquisition</h3><p>Turn attention into authority. Content that educates, persuades and sells in the background, backed by links earned the right way.</p></article>
    <article class="card"><span class="num">03</span><h3>Marketing Automation</h3><p>AI workflows for lead capture, nurturing, reporting and follow-up. The repetitive work runs on its own so your team can focus on closing.</p></article>
    <article class="card"><span class="num">04</span><h3>Web Launch &amp; Growth</h3><p>Be present where your audience already lives. Strategy, design, content and implementation, launched properly and built to convert.</p></article>
  </div>
</section>

<section class="block reveal" id="process">
  <h2 class="eyebrow">How the night shift works</h2>
  <p class="sub left">Predictable growth comes from a repeatable system, not a lucky campaign.</p>
  <ol class="steps">
    <li><b>Audit</b><span>We map where your next customer comes from (search, social or content) and where budget leaks.</span></li>
    <li><b>Strategize</b><span>Data and buyer behavior shape a plan tailored to your business model. We don't chase trends.</span></li>
    <li><b>Automate</b><span>AI handles research, production and routine operations. Strategists guide judgment and quality.</span></li>
    <li><b>Compound</b><span>We measure, refine and scale what works, month after month.</span></li>
  </ol>
  <div class="grid-wrap" aria-hidden="true">
    <div class="grid-label">A day at LateNightBirds: automation runs while you sleep <span>(illustrative)</span></div>
    <div class="hours" id="hours"></div>
    <div class="legend"><span><i class="l1"></i>Your team</span><span><i class="l2"></i>Automation running</span></div>
  </div>
</section>

<section class="block reveal" id="results">
  <h2 class="eyebrow">Why LateNightBirds</h2>
  <div class="why">
    <div><h3>Proven strategies</h3><p>Know where your next customer is coming from each month, whether that is search, social or content.</p></div>
    <div><h3>Expertise &amp; promise</h3><p>Led by strategists who focus on data, behavior and long-term results.</p></div>
    <div><h3>Customized solutions</h3><p>We engineer predictable growth through SEO, content, social and automation built for your model.</p></div>
  </div>
</section>

<section class="block reveal">
  <h2 class="eyebrow">Trusted by brands that refuse to stay average</h2>
  <div class="quotes">
    <blockquote><p>“LateNightBirds transformed our digital marketing approach, helping us achieve results we never imagined possible. Highly recommended!”</p></blockquote>
    <blockquote><p>“A skilled team with real insight.”</p><cite>Michael Hover</cite></blockquote>
    <blockquote><p>“They refined our strategy effectively and efficiently.”</p><cite>Ella Ford</cite></blockquote>
  </div>
</section>

<section class="block reveal">
  <div class="section-head"><h2 class="eyebrow">From the blog</h2><a class="link-arrow" href="/blog/">All articles →</a></div>
  <div class="posts">{"".join(card(p) for p in posts[:3])}</div>
</section>
</div></div></main>
'''
    out += footer()
    return out


def blog_index(posts):
    out = head("Blog | LateNightBirds", "Practical writing on SEO, blogging, search and AI-era marketing from the LateNightBirds team.", "/blog/")
    out += header("blog")
    rows = ""
    for p in posts:
        rows += (f'<a class="row" href="/blog/{p["slug"]}/"><div><h2>{html.escape(p["title"])}</h2>'
                 f'<p>{html.escape(p["excerpt"])}</p><p class="pmeta">{p["pretty"]} · {p["mins"]} min read</p></div>'
                 f'<img src="/blog/img/{p["img"]}" alt="" width="720" height="480" loading="lazy"></a>')
    out += f'''<main id="main">
<div class="blog-head"><p class="eyebrow">The LateNightBirds Blog</p><h1>Ideas for growth that works while you sleep.</h1><p>Practical writing on SEO, search, blogging and marketing in the age of AI.</p></div>
<div class="list">{rows}</div>
</main>
'''
    return out + footer()


def flow_figure(p):
    """Writes a small process graphic for an article and returns its <figure> markup.

    Colors are fixed (no CSS variables) because the SVG is loaded through <img>,
    where page styles do not apply. The indigo tiles read well in both themes.
    """
    import textwrap
    steps = p.get("flow") or []
    if not steps:
        return ""
    n = len(steps)
    w, box, gap = 720, 150, 20
    total = n * box + (n - 1) * gap
    x0 = (w - total) // 2
    parts = []
    for i, label in enumerate(steps):
        x = x0 + i * (box + gap)
        parts.append(f'<rect x="{x}" y="50" width="{box}" height="110" rx="16" fill="#1f2345"/>')
        parts.append(f'<circle cx="{x + 26}" cy="78" r="15" fill="#e8a33d"/>')
        parts.append(f'<text x="{x + 26}" y="83" text-anchor="middle" font-family="Arial, Helvetica, sans-serif" font-size="14" font-weight="700" fill="#1f2345">{i + 1}</text>')
        lines = textwrap.wrap(label, width=15)[:2]
        for k, line in enumerate(lines):
            ty = 120 + k * 20
            parts.append(f'<text x="{x + 14}" y="{ty}" font-family="Arial, Helvetica, sans-serif" font-size="15" font-weight="600" fill="#fffefd">{html.escape(line)}</text>')
        if i < n - 1:
            ax = x + box + 3
            parts.append(f'<path d="M{ax} 105 h{gap - 6}" stroke="#e8a33d" stroke-width="3" stroke-linecap="round"/>')
            parts.append(f'<path d="M{ax + gap - 10} 99 l8 6 -8 6" fill="none" stroke="#e8a33d" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>')
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} 200" role="img" '
           f'aria-label="{html.escape(p["title"])}: {html.escape(" then ".join(steps))}">'
           + "".join(parts) + "</svg>")
    name = f'flow-{p["slug"]}.svg'
    (ROOT / "blog" / "img" / name).write_text(svg, encoding="utf-8")
    return f'<figure class="flow"><img src="/blog/img/{name}" alt="Process overview: {html.escape(" then ".join(steps))}" width="720" height="200" loading="lazy"></figure>'


def takeaways_html(p):
    items = p.get("takeaways")
    if not items:
        return ""
    lis = "".join(f"<li>{html.escape(t)}</li>" for t in items)
    return f'<aside class="takeaways" aria-label="Key takeaways"><p class="tk-label">Key takeaways</p><ul>{lis}</ul></aside>'


def author_box():
    return (f'<aside class="author-box" aria-label="About the author"><img src="{AUTHOR["photo"]}" alt="{AUTHOR["name"]}" width="96" height="96">'
            f'<div><p class="tk-label">Written by</p><p class="ab-name">{AUTHOR["name"]}</p><p class="ab-role">{AUTHOR["role"]}</p><p>{AUTHOR["bio"]}</p>'
            f'<p><a href="/#contact">Contact the team</a></p></div></aside>')


def related_html(p, by_slug):
    slugs = RELATED.get(p["slug"], [])
    items = [by_slug[s] for s in slugs if s in by_slug]
    if not items:
        return ""
    lis = "".join(f'<li><a href="/blog/{x["slug"]}/">{html.escape(x["title"])}</a></li>' for x in items)
    return f'<section class="related"><h2>Related reading</h2><ul>{lis}</ul></section>'


def faq_html(faqs):
    if not faqs:
        return ""
    items = "".join(f'<div class="qa"><h3>{html.escape(q)}</h3><p>{html.escape(v)}</p></div>' for q, v in faqs)
    return f'<section class="faq"><h2>Frequently asked questions</h2>{items}</section>'


BY_SLUG = {}


def post_page(p, posts):
    url = f"/blog/{p['slug']}/"
    ld = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": p["title"], "datePublished": p["iso"],
          "image": f"{SITE}/blog/img/{p['img']}", "author": {"@type": "Person", "name": AUTHOR["name"]},
          "publisher": {"@type": "Organization", "name": "LateNightBirds LLC", "logo": {"@type": "ImageObject", "url": SITE + "/assets/logo-mark.svg"}},
          "mainEntityOfPage": SITE + url}
    faqs = p.get("faqs", [])
    if faqs:
        fq = {"@context": "https://schema.org", "@type": "FAQPage",
              "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": v}} for q, v in faqs]}
    extra = (f'<meta property="article:published_time" content="{p["iso"]}">'
             f'<script type="application/ld+json">{json.dumps(ld)}</script>'
             + (f'<script type="application/ld+json">{json.dumps(fq)}</script>' if faqs else ""))
    out = head(page_title(p["title"]), meta_desc(p["slug"], p["excerpt"]), url, og_type="article", extra=extra)
    out += header("blog")
    others = [x for x in posts if x["slug"] != p["slug"]][:3]
    out += f'''<main id="main"><article class="article">
<p class="crumbs"><a href="/blog/">← All articles</a></p>
<h1>{html.escape(p["title"])}</h1>
<div class="byline"><img src="{AUTHOR['photo']}" alt="{AUTHOR['name']}" width="44" height="44"><div><b>{AUTHOR['name']}</b><span>{p["pretty"]} · {p["mins"]} min read</span></div></div>
<figure class="hero-img"><img src="/blog/img/{p["img"]}" alt="" width="720" height="480"></figure>
{takeaways_html(p)}{flow_figure(p)}<div class="prose">{p["body"]}</div>
{faq_html(faqs)}
{author_box()}
{related_html(p, BY_SLUG)}
</article>
<div class="after"><div class="cta-card"><div><h3>Want this kind of thinking applied to your growth?</h3><p>Book a free growth audit with the LateNightBirds team.</p></div><a class="btn btn-solid" href="mailto:{EMAIL}?subject=Free%20Growth%20Audit">Book a Free Growth Audit <i>→</i></a></div></div>
<section class="more"><div class="section-head"><h2 class="eyebrow">More to read</h2><a class="link-arrow" href="/blog/">All articles →</a></div><div class="posts">{"".join(card(x) for x in others)}</div></section>
</main>
'''
    return out + footer()


def not_found():
    out = head("Page not found | LateNightBirds", "That page could not be found.", "/404")
    out += header("")
    out += '<main id="main"><div class="blog-head" style="text-align:center;padding:120px 24px"><p class="eyebrow">Error 404</p><h1>This page flew the coop.</h1><p>The page you are looking for does not exist or has moved.</p><p style="margin-top:28px"><a class="btn btn-solid" href="/">Back to home <i>→</i></a> <a class="btn btn-ghost" href="/blog/">Read the blog</a></p></div></main>'
    return out + footer()


def write(rel, content):
    f = ROOT / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")


def about_page():
    desc = ("About LateNightBirds LLC, an AI marketing and automation agency, and its Head of Ideas, Nasir Uddin Shamim.")
    out = head("About us | LateNightBirds", desc, "/about/")
    out += header("about")
    steps = [("Audit", "We map where your next customer comes from and where budget leaks."),
             ("Strategize", "Data and buyer behavior shape a plan built for your business model."),
             ("Automate", "AI handles research, production and routine work. Strategists keep judgment and quality high."),
             ("Compound", "We measure, refine and scale what works, month after month.")]
    step_html = "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in steps)
    social = "".join(f'<a class="btn btn-ghost btn-sm" href="{url}" rel="me noopener" target="_blank">{name}</a>' for name, url in SOCIAL)
    out += f"""<main id="main">
<div class="blog-head">
  <p class="eyebrow">About LateNightBirds</p>
  <h1>Growth that keeps working <em>after the office lights go off.</em></h1>
  <p>We are an AI marketing and automation agency. We build search, content and automation systems that attract customers, convert them and scale with your business.</p>
</div>

<section class="list block">
  <h2 class="eyebrow">Who we are</h2>
  <p class="statement">LateNightBirds LLC helps businesses grow with systems instead of guesswork.</p>
  <p class="sub">Most marketing fails for predictable reasons: content that does not convert, ads that burn cash, and rankings that disappear. We replace that noise with clear, measurable work.</p>
</section>

<section class="list block">
  <h2 class="eyebrow">What we do</h2>
  <div class="cards">
    <article class="card"><span class="num">01</span><h3>AI-Focused SEO</h3><p>Visibility in search results and in AI answers, built on clear, trustworthy content.</p></article>
    <article class="card"><span class="num">02</span><h3>Content &amp; Ethical Link Acquisition</h3><p>Content that educates and sells, backed by links earned the right way.</p></article>
    <article class="card"><span class="num">03</span><h3>Marketing Automation</h3><p>AI workflows for lead follow-up, nurturing, reporting and reviews.</p></article>
    <article class="card"><span class="num">04</span><h3>Web Launch &amp; Growth</h3><p>Strategy, design, content and implementation, launched properly and built to convert.</p></article>
  </div>
</section>

<section class="list block">
  <h2 class="eyebrow">How we work</h2>
  <ol class="steps">{step_html}</ol>
</section>

<section class="list block">
  <h2 class="eyebrow">By the numbers</h2>
  <ul class="stats" aria-label="Agency highlights">
    <li><b>20+</b><span>Years of combined experience</span></li>
    <li><b>350+</b><span>Happy clients</span></li>
    <li><b>98%</b><span>Client satisfaction</span></li>
  </ul>
</section>

<section class="list block">
  <h2 class="eyebrow">Leadership</h2>
  <div class="author-box">
    <img src="{AUTHOR['photo']}" alt="{AUTHOR['name']}" width="96" height="96">
    <div>
      <p class="tk-label">Head of Ideas</p>
      <p class="ab-name">{AUTHOR['name']}</p>
      <p class="ab-role">{AUTHOR['role']}</p>
      <p>{AUTHOR['bio']}</p>
      <p>{social}</p>
    </div>
  </div>
</section>

<section class="list block">
  <h2 class="eyebrow">Our values</h2>
  <div class="why">
    <div><h3>Data first</h3><p>Decisions follow evidence from your own numbers, not trends.</p></div>
    <div><h3>Honest results</h3><p>We say what is working, what is not, and what we are not sure about.</p></div>
    <div><h3>Built to last</h3><p>We avoid shortcuts that create penalties and future rework.</p></div>
  </div>
</section>
</main>
"""
    return out + footer()



# ---------- Fliplo app pages (linked from the iOS app and its App Store listing) ----------
FLIPLO_STORE = "https://apps.apple.com/app/id6770587441"


def legal_page(title, desc, path, eyebrow, heading, updated, body):
    out = head(f"{title} | LateNightBirds", desc, path)
    out += header("")
    out += f"""<main id="main">
<article class="article">
  <p class="eyebrow">{eyebrow}</p>
  <h1>{heading}</h1>
  <p class="sub">{updated}</p>
  <div class="prose">
{body}
  </div>
</article>
</main>
"""
    return out + footer()


def fliplo_privacy_page():
    body = f"""<p><strong>Short version:</strong> Fliplo does not collect, store or sell your personal data. Your projects stay on your device. We have no servers that receive your drawings.</p>

<h2>Who we are</h2>
<p>Fliplo: Frame-by-Frame Animate ("Fliplo", "the app") is published by LateNightBirds LLC ("we", "us"). Questions about this policy: <a href="mailto:{EMAIL}?subject=Fliplo%20privacy">{EMAIL}</a>.</p>

<h2>Data we do not collect</h2>
<ul>
<li>No accounts or sign-in.</li>
<li>No name, email address or other contact details.</li>
<li>No uploads of your drawings or projects to any server we run.</li>
<li>No location tracking.</li>
<li>No advertising and no ad networks.</li>
<li>No third-party analytics or tracking SDKs.</li>
</ul>

<h2>Data stored on your device</h2>
<p>Your projects, frames, layers, audio and settings are stored only on your device, using Apple's on-device database. They leave your device only when you export or share a file yourself. Deleting the app deletes this data.</p>

<h2>Photos</h2>
<p>When you import a picture, Fliplo uses Apple's photo picker, so the app only receives the image you choose and cannot see the rest of your library. When you tap "Save to Photos", iOS asks for permission to add the exported file to your library. Fliplo does not read your existing photos.</p>

<h2>Microphone</h2>
<p>If you record an audio track for a project (a Pro feature), iOS asks for microphone access. Recordings are stored on your device as part of that project and are never transmitted by us.</p>

<h2>In-app purchase</h2>
<p>Fliplo Pro is a one-time purchase processed by Apple. We never see your payment details. The app asks Apple's StoreKit on your device whether Pro is unlocked. See <a href="https://www.apple.com/legal/privacy/" rel="noopener" target="_blank">Apple's privacy policy</a> for how Apple handles purchase data.</p>

<h2>Analytics and crash reports</h2>
<p>Fliplo contains no analytics or crash-reporting SDK. If you have chosen to share analytics with app developers in your iPhone or iPad settings, Apple may give us anonymised usage statistics and crash reports through App Store Connect. This is controlled by you and governed by Apple's privacy policy.</p>

<h2>Children</h2>
<p>Fliplo is suitable for all ages. Because it collects no personal data, it collects none from children.</p>

<h2>Your rights</h2>
<p>We hold no personal data about you, so there is nothing for us to provide, correct or delete. You can delete everything Fliplo stores at any time by deleting the app.</p>

<h2>Changes to this policy</h2>
<p>If we change this policy, we will update the date at the top of this page.</p>

<h2>Contact</h2>
<p>LateNightBirds LLC<br><a href="mailto:{EMAIL}?subject=Fliplo%20privacy">{EMAIL}</a></p>"""
    return legal_page(
        "Fliplo Privacy Policy",
        "Privacy policy for Fliplo: Frame-by-Frame Animate. Fliplo collects no personal data; your projects stay on your device.",
        "/fliplo-privacy/", "Fliplo", "Privacy Policy",
        "Last updated: 31 October 2026", body)


def fliplo_support_page():
    body = f"""<p>Fliplo is a frame-by-frame animation app for iPhone and iPad. If something isn't working, or you have an idea, email us at <a href="mailto:{EMAIL}?subject=Fliplo%20support">{EMAIL}</a>. Please include your device model, iOS version and the Fliplo version (Settings, at the bottom of the screen). We usually reply within two working days.</p>

<p><a class="btn btn-solid" href="mailto:{EMAIL}?subject=Fliplo%20support">Email Fliplo support <i>→</i></a> <a class="btn btn-ghost" href="{FLIPLO_STORE}" rel="noopener" target="_blank">View on the App Store</a></p>

<h2>Common questions</h2>

<h3>How do I restore Fliplo Pro on a new device?</h3>
<p>Sign in with the same Apple ID you bought Pro with, then open Fliplo, go to Settings and tap <strong>Restore Purchase</strong>. Pro is a one-time purchase and Family Sharing is supported.</p>

<h3>What does the free version include?</h3>
<p>Up to 48 frames and 3 layers per frame, every drawing tool, onion skin, and GIF and PNG export. Free GIFs carry a small "Made with Fliplo" watermark. Fliplo Pro removes the limits and the watermark and adds MP4 export, audio, the speed graph, frame filters and crossfade inbetweens.</p>

<h3>Where do my exports go?</h3>
<p>After an export finishes, tap <strong>Share</strong> to send it to another app or <strong>Save to Photos</strong> to keep it in your library.</p>

<h3>Are my projects backed up?</h3>
<p>Projects are saved on your device automatically. They are included in your device's iCloud or computer backup, but Fliplo does not sync projects between devices yet.</p>

<h3>Fliplo said my projects couldn't be opened</h3>
<p>If Fliplo can't open its project library, it keeps a copy of your projects on your device instead of deleting them and starts with an empty library. Email us and we'll help you recover them. Please don't delete the app, as that removes the copy.</p>

<h3>How do I get a refund?</h3>
<p>Purchases are handled by Apple. You can request a refund at <a href="https://reportaproblem.apple.com" rel="noopener" target="_blank">reportaproblem.apple.com</a>.</p>

<h2>Privacy</h2>
<p>Fliplo collects no personal data. Read the full <a href="/fliplo-privacy/">Fliplo privacy policy</a>.</p>"""
    return legal_page(
        "Fliplo Support",
        "Get help with Fliplo: Frame-by-Frame Animate. Contact support, restore Fliplo Pro and find answers to common questions.",
        "/fliplo-support/", "Fliplo", "Support",
        "Help with Fliplo: Frame-by-Frame Animate for iPhone and iPad.", body)


# ---------- Fliplo landing page and guides ----------
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fliplo_guides import GUIDES  # noqa: E402

FLIPLO_META = '<meta name="apple-itunes-app" content="app-id=6770587441">'
FLIPLO_SHOTS = [("draw", "Drawing a frame with onion skin"), ("tools", "Drawing tools and layers"),
                ("timeline", "Timeline with frames"), ("export", "Export a GIF or MP4"), ("home", "Your projects")]


def store_btn(label="Download on the App Store"):
    return f'<a class="btn btn-solid big" href="{FLIPLO_STORE}" rel="noopener" target="_blank">{label} <i>→</i></a>'


def fliplo_landing_page():
    faqs = [
        ("Is Fliplo free?", "Yes. You can draw up to 48 frames and 3 layers per frame and export GIFs and PNGs for free. Free GIFs carry a small Made with Fliplo mark."),
        ("What does Fliplo Pro cost?", "Pro is a single one-time purchase, with no subscription. It unlocks unlimited frames and layers, removes the watermark, and adds MP4 export, audio, the speed graph, frame filters and crossfade inbetweens."),
        ("Does it work with Apple Pencil?", "Yes. Fliplo runs on iPhone and iPad and uses pressure-sensitive Apple Pencil strokes. You can also draw with your finger."),
        ("Is it suitable for kids?", "Yes. Fliplo is rated 4+, has large tap targets, a friendly Oops undo button, no ads, no accounts and collects no personal data."),
        ("Where are my drawings stored?", "On your device only. They leave it when you export or share a file yourself."),
    ]
    ld = {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Fliplo: Frame-by-Frame Animate",
          "operatingSystem": "iOS, iPadOS", "applicationCategory": "DesignApplication",
          "description": "A simple frame-by-frame animation app for iPhone and iPad with onion skin, layers and GIF and MP4 export.",
          "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}, "url": SITE + "/fliplo/",
          "publisher": {"@type": "Organization", "name": "LateNightBirds LLC"}}
    fq = {"@context": "https://schema.org", "@type": "FAQPage",
          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]}
    extra = FLIPLO_META + f'<script type="application/ld+json">{json.dumps(ld)}</script><script type="application/ld+json">{json.dumps(fq)}</script>'
    out = head("Fliplo: Frame-by-Frame Animation App for iPhone and iPad | LateNightBirds",
               "Draw frame by frame with onion skin and layers, then export a GIF or MP4. Free to start, Pro is one purchase with no subscription.",
               "/fliplo/", extra=extra)
    out += header("")
    feats = [
        ("Draw by hand", "Pencil, brush, marker, eraser, fill, lasso, mirror and ruler, with Apple Pencil pressure."),
        ("Onion skin", "See up to 5 frames before and after the one you are drawing, in colours you choose."),
        ("Layers", "Multiple layers per frame with opacity, lock and 10 blend modes."),
        ("Timeline", "Add, duplicate and reorder frames. Hold a frame longer to control timing."),
        ("Share anywhere", "Export a looping GIF, an MP4 video with audio (Pro) or a PNG of the current frame."),
        ("Made for everyone", "Large tap targets, a one tap Oops undo and a help guide for every tool."),
    ]
    shots = "".join(f'<img src="/assets/fliplo/{n}.jpg" alt="{html.escape(a)}" width="210" height="454" loading="lazy">' for n, a in FLIPLO_SHOTS)
    guides = "".join(f'<a href="/fliplo/guides/{g["slug"]}/"><b>{html.escape(g["title"])}</b><span>{html.escape(g["teaser"])}</span></a>' for g in GUIDES)
    faq_html_ = "".join(f"<details><summary>{html.escape(q)}</summary><p>{html.escape(a)}</p></details>" for q, a in faqs)
    out += f"""<main id="main">
<section class="fl-hero">
  <div>
    <img class="fl-icon" src="/assets/fliplo/icon.png" alt="Fliplo app icon" width="72" height="72">
    <h1>Draw it. Flip it. Share it.</h1>
    <p class="lead">Fliplo is a simple frame-by-frame animation app for iPhone and iPad. Draw every frame, see the ones around it with onion skin, then export a GIF or MP4.</p>
    <div class="fl-cta">{store_btn()}<a class="btn btn-ghost" href="/fliplo-support/">Support</a></div>
    <p class="fl-note">Free to start. Fliplo Pro is one purchase, no subscription. iPhone and iPad, iOS 17 or later.</p>
  </div>
  <div class="fl-phone"><img src="/assets/fliplo/draw.jpg" alt="Fliplo drawing screen with onion skin" width="540" height="1168"></div>
</section>
<section class="fl-section"><h2>See it in action</h2><div class="fl-shots">{shots}</div></section>
<section class="fl-section"><h2>Everything you need to animate</h2><div class="fl-grid">{"".join(f'<div class="fl-card"><h3>{t}</h3><p>{d}</p></div>' for t, d in feats)}</div></section>
<section class="fl-section"><h2>Free and Pro</h2><div class="fl-price">
  <div class="fl-card"><h3>Free</h3><ul><li>48 frames and 3 layers per frame</li><li>Every drawing tool and onion skin</li><li>GIF and PNG export</li><li>Small Made with Fliplo mark on GIFs</li></ul></div>
  <div class="fl-card"><h3>Fliplo Pro, one purchase</h3><ul><li>Unlimited frames and layers</li><li>No watermark</li><li>MP4 export and audio</li><li>Speed graph, frame filters, crossfade inbetweens</li></ul></div>
</div></section>
<section class="fl-section"><h2>Learn to animate</h2><div class="fl-guides">{guides}</div></section>
<section class="fl-section fl-faq"><h2>Questions</h2>{faq_html_}</section>
<section class="fl-end"><h2>Make your first animation today</h2><p class="fl-note" style="margin-bottom:18px">Fliplo collects no personal data. Your drawings stay on your device.</p>{store_btn("Get Fliplo free")}<p class="fl-note" style="margin-top:18px"><a href="/fliplo-privacy/">Privacy</a> · <a href="/fliplo-support/">Support</a></p></section>
</main>
"""
    return out + footer()


def fliplo_guide_page(g):
    path = f"/fliplo/guides/{g['slug']}/"
    ld = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"], "description": g["desc"],
          "author": {"@type": "Person", "name": AUTHOR["name"]},
          "publisher": {"@type": "Organization", "name": "LateNightBirds LLC"}, "mainEntityOfPage": SITE + path}
    fq = {"@context": "https://schema.org", "@type": "FAQPage",
          "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in g["faqs"]]}
    extra = FLIPLO_META + f'<script type="application/ld+json">{json.dumps(ld)}</script><script type="application/ld+json">{json.dumps(fq)}</script>'
    out = head(f'{g["title"]} | Fliplo', g["desc"], path, og_type="article", extra=extra)
    out += header("")
    faqs = "".join(f"<h3>{html.escape(q)}</h3><p>{html.escape(a)}</p>" for q, a in g["faqs"])
    others = "".join(f'<li><a href="/fliplo/guides/{x["slug"]}/">{html.escape(x["title"])}</a></li>' for x in GUIDES if x["slug"] != g["slug"])
    out += f"""<main id="main">
<article class="article">
  <p class="crumbs"><a href="/fliplo/">← Fliplo</a></p>
  <h1>{html.escape(g["title"])}</h1>
  <div class="prose">{g["body"]}
<h2>Questions</h2>
{faqs}
<h2>More guides</h2>
<ul>{others}</ul>
<p>{store_btn("Get Fliplo free")}</p>
  </div>
</article>
</main>
"""
    return out + footer()


def main():
    posts = load_posts()
    BY_SLUG.update({x["slug"]: x for x in posts})
    write("index.html", home(posts))
    write("blog/index.html", blog_index(posts))
    for p in posts:
        write(f"blog/{p['slug']}/index.html", post_page(p, posts))
    write("404.html", not_found())
    write("about/index.html", about_page())
    write("fliplo-privacy/index.html", fliplo_privacy_page())
    write("fliplo-support/index.html", fliplo_support_page())
    write("fliplo/index.html", fliplo_landing_page())
    for g in GUIDES:
        write(f"fliplo/guides/{g['slug']}/index.html", fliplo_guide_page(g))
    # keep old WordPress URLs alive
    redirects = [f"/{p['slug']}/ /blog/{p['slug']}/ 301" for p in posts]
    redirects += ["/services/ /#services 301", "/contact/ /#contact 301", "/home/ / 301"]
    write("_redirects", "\n".join(redirects) + "\n")
    urls = ["/", "/about/", "/blog/", "/fliplo/", "/fliplo-privacy/", "/fliplo-support/"] + [f"/fliplo/guides/{g['slug']}/" for g in GUIDES] + [f"/blog/{p['slug']}/" for p in posts]
    sm = ['<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f"<url><loc>{SITE}{u}</loc></url>" for u in urls] + ["</urlset>"]
    write("sitemap.xml", "\n".join(sm) + "\n")
    write("llms.txt", llms_txt(posts))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    bad = [f for f in list(ROOT.glob("*.html")) + list(ROOT.glob("blog/**/*.html")) + list(ROOT.glob("fliplo/**/*.html")) if re.search("[–—]", f.read_text())]
    print(f"built {len(posts)} posts; files containing long dashes: {[str(b) for b in bad]}")


if __name__ == "__main__":
    main()
