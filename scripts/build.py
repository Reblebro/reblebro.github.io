#!/usr/bin/env python3
"""Build canonical root pages using the original reviewed Beacon renderer."""
from pathlib import Path
from html import escape
from tempfile import TemporaryDirectory
from shutil import copytree, copy2
from subprocess import run
import json
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://reblebro.github.io/"
SOURCE = ROOT / "source"
PROJECTS = json.loads((SOURCE / "content/projects.json").read_text(encoding="utf-8"))
ROUTES = ["technology/", *["technology/" + p["slug"] + "/" for p in PROJECTS], "research/", "development/", "collaboration/", "contact/", "subscribe/", "sitemap/"]

def transform(s):
    s = s.replace("/omnivareth/about/#founder", "/omnivareth/#founder").replace("/omnivareth/about/", "/omnivareth/#founder")
    s = re.sub(r"/omnivareth/(?=(?:technology|research|development|collaboration|contact|subscribe|sitemap|assets)/|(?:feed\.xml|sitemap\.xml|robots\.txt)(?![\w.]))", "/", s)
    return s.replace('https://github.com/Reblebro/omnivareth">Website source', 'https://github.com/Reblebro/reblebro.github.io">Website source').replace("About &amp; contact", "About us").replace("About &amp; Contact | Omnivareth", "About Omnivareth | Omnivareth")

def write(path, body):
    file = ROOT / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(body, encoding="utf-8")

def alias(target):
    destination = HOST + target
    fallback = "#" + target.split("#", 1)[1] if "#" in target else ""
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,follow">
<title>Page moved | Omnivareth</title>
<link rel="canonical" href="{HOST+target.split("#")[0]}">
<meta http-equiv="refresh" content="0; url={destination}">
<script>location.replace({json.dumps(destination)}.split("#")[0]+location.search+(location.hash||{json.dumps(fallback)}));</script>
</head>
<body><main><h1>Page moved</h1><p><a href="{destination}">Continue to the new address</a>.</p></main></body>
</html>
'''

with TemporaryDirectory(prefix="beacon-") as tmp:
    stage = Path(tmp)
    copytree(SOURCE / "content", stage / "content")
    copytree(SOURCE / "scripts", stage / "scripts")
    copytree(ROOT / "assets", stage / "static/assets")
    proof = json.loads((SOURCE / "content/site.json").read_text(encoding="utf-8"))["google_verification"]["filename"]
    copy2(ROOT / proof, stage / "static" / proof)
    run([sys.executable, str(stage / "scripts/build.py")], check=True)
    docs = stage / "docs"
    def read(path):
        return (docs / path).read_text(encoding="utf-8")
    home = (SOURCE / "home.html").read_text(encoding="utf-8")
    rows = re.findall(r"<li>.*?</li>", re.search(r'<ul class="portfolio">.*?</ul>', read("technology/index.html"), re.S).group(), re.S)
    public = [next(row for row in rows if 'technology/' + p["slug"] + '/' in row) for p in PROJECTS if p.get("source")]
    portfolio = '<ul class="portfolio">' + "\n".join(public) + '</ul>'
    home = re.sub(r'<ul class="portfolio">.*?</ul>', lambda _: portfolio, home, count=1, flags=re.S)
    release = json.loads((ROOT / "downloads/allworks/latest.json").read_text(encoding="utf-8"))
    assert home.count("<!-- ALLWORKS_EGG -->") == 1
    installed = release.get("installed_name", release["name"])
    legacy = f"; installs as {installed}" if installed != release["name"] else ""
    build = escape(str(release["build"]), quote=True)
    download_version = release["version"].replace(".", "")
    name = escape(f'{release["name"]}-v{download_version}', quote=True)
    version = escape(release["version"])
    ipa = (f'<a href="/downloads/allworks/latest.ipa?build={build}" download="{name}.ipa">'
           f'<span>iPhone · IPA</span><small>Requires signing{escape(legacy)}</small></a>')
    apk = (f'<a href="/downloads/allworks/latest.apk?build={build}" download="{name}.apk">'
           '<span>Android · APK</span><small>Install or update</small></a>' if release.get("android") else "")
    browser = ('<a class="allworks-web" href="https://emberreach-frostline.robedlute64.chatgpt.site" '
               'target="_blank" rel="noopener noreferrer nofollow"><span>Play in browser</span><small>Private preview</small></a>')
    egg = ('<details class="allworks-downloads"><summary id="allworks-egg" class="allworks-egg" '
           'aria-label="Ask John how to play OmniWorks" title="Play OmniWorks">'
           '<span class="allworks-portrait"><img src="/assets/john-portrait.webp" width="34" height="34" '
           'loading="lazy" decoding="async" alt=""></span></summary>'
           f'<div class="allworks-bubble" role="group" aria-label="OmniWorks play options">'
           f'<div class="allworks-bubble-head"><div><strong>OmniWorks {version}</strong><p>Pick a platform.</p></div>{browser}</div>'
           f'<div class="allworks-platforms">{ipa}{apk}</div></div></details>')
    home = home.replace("<!-- ALLWORKS_EGG -->", egg)
    home = home.replace("</head>", '<link rel="stylesheet" href="/assets/omni-downloads.css?v=browser-1"></head>', 1)
    write("index.html", transform(home))
    founder = re.search(r'<section id="founder">.*?</section>', read("about/index.html"), re.S).group()
    about = re.sub(r"<section><h2>Richard LaVelle</h2>.*?</section>", lambda _: founder, read("index.html"), count=1, flags=re.S)
    write("omnivareth/index.html", transform(about))
    for route in ROUTES:
        write(route + "index.html", transform(read(route + "index.html")))
    write("404.html", transform(read("404.html")))
    write("feed.xml", transform(read("feed.xml")))
    write("about/index.html", alias("omnivareth/#founder"))
    urls = [HOST, HOST + "omnivareth/", *[HOST + route for route in ROUTES]]
    write("sitemap.xml", "<?xml version='1.0' encoding='utf-8'?>\n<urlset xmlns=\"http://www.sitemaps.org/schemas/sitemap/0.9\">\n" + "\n".join(f"  <url>\n    <loc>{url}</loc>\n  </url>" for url in urls) + "\n</urlset>")
    write("robots.txt", "User-agent: *\nDisallow:\n\nSitemap: " + HOST + "sitemap.xml\n")
    (ROOT / ".nojekyll").touch()
run([sys.executable, str(ROOT / "scripts/validate.py")], check=True)
