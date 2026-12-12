#!/usr/bin/env python3
"""Validate canonical URLs, internal links, RSS and project coverage."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree as ET
from hashlib import sha256
from datetime import date
import json
import re
import plistlib
import struct
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://reblebro.github.io/"
projects = json.loads((ROOT / "source/content/projects.json").read_text(encoding="utf-8"))
site = json.loads((ROOT / "source/content/site.json").read_text(encoding="utf-8"))
updates = json.loads((ROOT / "source/content/updates.json").read_text(encoding="utf-8"))
routes = ["", "omnivareth/", "technology/", *["technology/" + p["slug"] + "/" for p in projects], "research/", "development/", "collaboration/", "contact/", "subscribe/", "sitemap/"]
def require(ok, message):
    if not ok:
        raise ValueError(message)
class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.canonical = []
        self.links = []
        self.ids = set()
        self.headings = 0
        self.main = 0
        self.feed(text)
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and a.get("rel") == "canonical":
            self.canonical.append(a.get("href"))
        if tag == "h1":
            self.headings += 1
        if tag == "main":
            self.main += 1
        if a.get("id"):
            self.ids.add(a["id"])
        for name in ("href", "src"):
            if name in a:
                self.links.append(a[name])
pages = {}
for route in routes:
    url = HOST + route
    body = (ROOT / route / "index.html").read_text(encoding="utf-8")
    page = Page(body)
    require(page.canonical == [url] and page.headings == page.main == 1, "Invalid canonical or page structure: " + url)
    require(not re.search(r"/omnivareth/(?:technology|research|development|collaboration|contact|subscribe|sitemap|assets)/", body), "Legacy URL: " + url)
    pages[url] = page
for url, page in pages.items():
    for link in page.links:
        target = urlsplit(urljoin(url, link))
        if target.netloc != urlsplit(HOST).netloc or target.scheme != "https":
            continue
        route = target.path.lstrip("/")
        path = ROOT / route
        if target.path.endswith("/"):
            path = path / "index.html"
        require(path.is_file(), "Missing internal resource: " + url + " -> " + link)
        key = HOST + route
        if key in pages and target.fragment:
            require(target.fragment in pages[key].ids, "Missing fragment: " + link)
ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
urls = [n.text for n in ET.parse(ROOT / "sitemap.xml").getroot().findall(ns+"url/"+ns+"loc")]
require(len(urls) == len(set(urls)) and set(urls) == set(pages), "Sitemap mismatch")
home = pages[HOST]
directory = pages[HOST+"technology/"]
for p in projects:
    route = HOST + "technology/" + p["slug"] + "/"
    require(route in [urljoin(HOST, x) for x in directory.links], "Missing directory project " + p["name"])
    if p.get("source"):
        require(route in [urljoin(HOST, x) for x in home.links], "Missing homepage project " + p["name"])
feed = ET.parse(ROOT / "feed.xml").getroot().find("channel")
require(feed.findtext("link") == HOST+"development/", "RSS channel URL mismatch")
items = feed.findall("item")
ordered = sorted(updates, key=lambda item: (item["date"], item["id"]), reverse=True)
names = {p["slug"]: p["name"] for p in projects} | {"beacon": site["name"] + " website"}
journal = pages[HOST + "development/"]
require({a for a in journal.ids if a.startswith("project-") and not a.endswith("-heading")} == {"project-" + u["project"] for u in updates}, "Development project groups differ from public updates")
require(all(alias in journal.ids for u in updates for alias in u.get("aliases", [])), "Missing historical development anchors")
require(len(items) == len(ordered), "RSS entry count mismatch")
for item, update in zip(items, ordered):
    expected = HOST + "development/#" + update["id"]
    name = names[update["project"]]
    require(item.findtext("link") == expected and item.findtext("guid") == expected and update["id"] in journal.ids, "RSS permalink mismatch: " + expected)
    require(item.findtext("category") == name and item.findtext("title") == f"{name}: {update['title']}" and item.findtext("description") == update["body"], "RSS content mismatch: " + expected)
    require(item.findtext("pubDate") == date.fromisoformat(update["date"]).strftime("%a, %d %b %Y 00:00:00 GMT"), "RSS date mismatch: " + expected)
proof = site["google_verification"]
require(sha256((ROOT / proof["filename"]).read_bytes()).hexdigest() == proof["sha256"], "Google ownership proof changed")
# A bad build or mismatched manifest must not be promoted behind the portrait.
egg_root = ROOT / "downloads/allworks"
release = json.loads((egg_root / "latest.json").read_text(encoding="utf-8"))
require(re.fullmatch(r"\d+(?:\.\d+){1,2}", release["version"]), "Allworks version is invalid")
require(re.fullmatch(r"[1-9]\d*", release["build"]), "Allworks build is invalid")
require(release["status"] == "unsigned", "Allworks artifact metadata must say unsigned")
require(sha256((egg_root / "latest.ipa").read_bytes()).hexdigest() == release["sha256"], "Allworks download checksum mismatch")
with ZipFile(egg_root / "latest.ipa") as ipa:
    prefix = "Payload/Emberreach.app/"
    names = ipa.namelist()
    require(ipa.testzip() is None and len(names) == len(set(names)), "Invalid Allworks IPA ZIP")
    require(all(name == "Payload/" or name.startswith(prefix) and ".." not in name.split("/")
                and not any(c in name for c in ("embedded.mobileprovision", "_CodeSignature/", "PlugIns/"))
                for name in names), "Unexpected contents in unsigned Allworks IPA")
    info = plistlib.loads(ipa.read(prefix + "Info.plist"))
    require(info["CFBundleIdentifier"] == "com.omnivareth.emberreach" and info["DTPlatformName"] == "iphoneos",
            "Allworks IPA is not the Emberreach iPhone app")
    require(release.get("installed_name", release["name"]) == info.get("CFBundleDisplayName", info["CFBundleName"]),
            "OmniWorks display name does not match the archived build")
    require(info["CFBundleVersion"] == release["build"] and info["CFBundleShortVersionString"] == release["version"],
            "Allworks portrait version does not match the download")
    magic, arch, _, kind = struct.unpack("<IIII", ipa.read(prefix + "Emberreach")[:16])
    require((magic, arch, kind) == (0xFEEDFACF, 0x0100000C, 2), "Allworks IPA is not a device arm64 binary")
home_body = (ROOT / "index.html").read_text(encoding="utf-8")
require(home_body.count('id="allworks-egg"') == 1 and home_body.index('id="allworks-egg"') > home_body.index("<footer"),
        "Put one Allworks portrait in the home footer")
download_version = release["version"].replace(".", "")
require(f'download="{release["name"]}-v{download_version}.ipa"' in home_body,
        "Allworks download filename must match the manifest")
if "android" in release:
    android = release["android"]
    require(str(android["build"]) == release["build"], "Android and iOS builds are out of sync")
    require(re.fullmatch(r"[0-9a-f]{64}", android["signer_sha256"]), "Missing Android signing fingerprint")
    require(sha256((egg_root / "latest.apk").read_bytes()).hexdigest() == android["sha256"], "Android checksum mismatch")
    with ZipFile(egg_root / "latest.apk") as apk:
        require(apk.testzip() is None and apk.read("classes.dex").startswith(b"dex\n"), "Invalid OmniWorks APK")
        require(json.loads(apk.read("assets/game/release.json")) == {"version": release["version"], "build": int(release["build"])},
            "Android game build does not match website metadata")
    require(f'download="{release["name"]}-v{download_version}.apk"' in home_body, "APK filename must match the manifest")
require('<details class="allworks-downloads">' in home_body and 'class="allworks-bubble"' in home_body,
        "John opens a download chooser, not a direct download")
bubble = re.search(r'<details class="allworks-downloads">(.+?)</details>', home_body, re.S)
require(bubble and re.search(r'<a class="allworks-web" href="https://emberreach-frostline\.robedlute64\.chatgpt\.site" '
                            r'target="_blank" rel="noopener noreferrer nofollow"><span>Play in browser</span>'
                            r'<small>Private preview</small></a>', bubble.group(1)),
        "Browser play must stay in the same chooser and identify its private preview")
print(f"Validated {len(pages)} canonical pages, {len(projects)} projects and {len(items)} RSS entries.")
