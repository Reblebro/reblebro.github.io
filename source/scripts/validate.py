#!/usr/bin/env python3
"""Check generated or deployed Beacon pages without third-party dependencies."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import unquote, urljoin, urlsplit
from urllib.request import urlopen
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parent.parent
PUBLISH = ROOT / "docs"
SITEMAP_NS = "{http://www.sitemaps.org/schemas/sitemap/0.9}"


def require(condition, error):
    if not condition:
        raise ValueError(error)


def load_json(filename):
    return json.loads((ROOT / "content" / filename).read_text(encoding="utf-8"))


class Page(HTMLParser):
    def __init__(self, body):
        super().__init__()
        self.links = []
        self.assets = []
        self.ids = set()
        self.metadata = {}
        self.canonicals = []
        self.feeds = []
        self.changelog_groups = {}
        self.changelog_entries = {}
        self.current_project = self.current_entry = None
        self.jump_links = []
        self.in_project_nav = False
        self.id_counts = {}
        self.schemas = []
        self.title = ""
        self.in_title = self.in_main = self.in_json = False
        self.main_text = []
        self.main_count = self.heading_count = 0
        self.feed(body.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if identifier := attributes.get("id"):
            self.ids.add(identifier)
            self.id_counts[identifier] = self.id_counts.get(identifier, 0) + 1
        if tag == "nav" and attributes.get("aria-label") == "Jump to a project":
            self.in_project_nav = True
        if tag == "section" and (project := attributes.get("data-changelog-project")):
            require(self.current_project is None and project not in self.changelog_groups, "Nested or duplicate project history")
            self.current_project = project
            self.changelog_groups[project] = []
            require(attributes.get("id") == "project-" + project, "Invalid project history anchor")
        if tag == "article" and "changelog-entry" in attributes.get("class", "").split():
            identifier = attributes.get("id")
            require(self.current_project and not self.current_entry and identifier and identifier not in self.changelog_entries, "Invalid project update")
            self.current_entry = identifier
            self.changelog_groups[self.current_project].append(identifier)
            self.changelog_entries[identifier] = {"kind": attributes.get("data-update-kind"), "dates": [], "links": []}
        if tag == "time" and self.current_entry is not None:
            self.changelog_entries[self.current_entry]["dates"].append(attributes.get("datetime"))
        if tag == "main":
            self.in_main = True
            self.main_count += 1
        if tag == "h1":
            self.heading_count += 1
        if tag == "title":
            self.in_title = True
        if tag == "script" and attributes.get("type") == "application/ld+json":
            self.in_json = True
        if tag == "a" and "href" in attributes:
            href = attributes["href"]
            self.links.append(href)
            if self.in_project_nav:
                self.jump_links.append(href)
            if self.current_entry:
                self.changelog_entries[self.current_entry]["links"].append(href)
        if tag == "img":
            require("alt" in attributes, "Image needs an alt attribute")
            self.assets.append(attributes["src"])
        if tag == "link":
            if attributes.get("rel") == "canonical":
                self.canonicals.append(attributes["href"])
            elif attributes.get("rel") == "alternate" and attributes.get("type") == "application/rss+xml":
                self.feeds.append(attributes["href"])
            elif attributes.get("rel") in {"stylesheet", "icon", "apple-touch-icon"}:
                self.assets.append(attributes["href"])
        if tag == "meta" and (key := attributes.get("name") or attributes.get("property")):
            self.metadata[key.lower()] = attributes.get("content", "")

    def handle_endtag(self, tag):
        if tag == "nav":
            self.in_project_nav = False
        if tag == "article":
            self.current_entry = None
        if tag == "section":
            self.current_project = None
        if tag == "main":
            self.in_main = False
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.in_json = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.in_json:
            self.schemas.append(json.loads(data))
        elif self.in_main and data.strip():
            self.main_text.append(" ".join(data.split()))


def fetch(url):
    with urlopen(url, timeout=15) as response:
        return response.status, response.url, response.headers.get("X-Robots-Tag", ""), response.read()


def blocks_indexing(value):
    return bool(re.search(r"\b(?:noindex|none)\b", value, re.I))


def audit(live=False, *, external=False):
    site = load_json("site.json")
    projects = load_json("projects.json")
    base = site["base_url"].rstrip("/") + "/"
    home_url = site["home_url"]
    require(urlsplit(home_url).scheme == "https" and urlsplit(home_url).netloc == urlsplit(base).netloc and urlsplit(home_url).path == "/", "Invalid hostname homepage")
    require(urlsplit(base).scheme == "https", "Canonical site base must use HTTPS")
    source = "live HTTPS" if live else "generated docs"
    verification = site["google_verification"]
    proof_filename = verification["filename"]
    source_proof = (ROOT / "static" / proof_filename).read_bytes()
    require(sha256(source_proof).hexdigest() == verification["sha256"], "Verification source was modified")

    def local_path(url):
        parsed = urlsplit(url)
        require(url.startswith(base), f"Resource outside the site root: {url}")
        path = PUBLISH / unquote(parsed.path[len(urlsplit(base).path):])
        require(path.resolve().is_relative_to(PUBLISH.resolve()), f"Invalid site path: {url}")
        return path / "index.html" if parsed.path.endswith("/") else path

    def site_resource(url):
        local = local_path(url).read_bytes()
        if not live:
            return local
        status, final, robots_header, contents = fetch(url)
        require(status == 200 and final == url, f"Canonical HTTPS resource redirected or failed: {url}")
        require(not blocks_indexing(robots_header), f"Robots header excludes {url}")
        require(local == contents, f"Live resource differs from committed output: {url}")
        return contents

    sitemap_url = urljoin(base, "sitemap.xml")
    sitemap = ElementTree.fromstring(site_resource(sitemap_url))
    require(sitemap.tag == SITEMAP_NS + "urlset", "Invalid sitemap XML namespace or root")
    urls = [node.text for node in sitemap.findall(SITEMAP_NS + "url/" + SITEMAP_NS + "loc")]
    expected_routes = ["", "technology/", "research/", "development/", "collaboration/", "about/", "contact/", "subscribe/", "sitemap/"]
    project_routes = {f"technology/{project['slug']}/": project for project in projects}
    expected_urls = {urljoin(base, route) for route in [*expected_routes, *project_routes]}
    require(len(urls) == len(expected_urls) and set(urls) == expected_urls, "Sitemap has missing, duplicate or unexpected routes")
    robots_url = urljoin(base, "robots.txt")
    robots_body = site_resource(robots_url).decode()
    require(f"Sitemap: {sitemap_url}" in robots_body.splitlines(), "Project robots file has the wrong sitemap")
    project_robots = RobotFileParser()
    project_robots.parse(robots_body.splitlines())
    proof_url = urljoin(base, proof_filename)
    require(site_resource(proof_url) == source_proof, "Published verification bytes differ from the original")

    host_robots_status = None
    http_redirect = None
    if live:
        host_robots_url = urljoin(base, "/robots.txt")
        try:
            host_robots_status, _, _, host_body = fetch(host_robots_url)
        except HTTPError as error:
            host_robots_status = error.code
            require(error.code == 404, f"Unexpected host robots status: {error.code}")
        else:
            host_rules = RobotFileParser()
            host_rules.parse(host_body.decode().splitlines())
            require(all(host_rules.can_fetch("Googlebot", url) for url in urls), "Host robots excludes a sitemap page")
        _, http_redirect, _, _ = fetch(base.replace("https://", "http://", 1))
        require(http_redirect == base, "HTTP home does not resolve to its HTTPS canonical")

    def audit_page(url):
        html = site_resource(url)
        page = Page(html)
        require(not any(blocks_indexing(page.metadata.get(key, "")) for key in ("robots", "googlebot")), f"Indexing directive on {url}")
        require(project_robots.can_fetch("Googlebot", url), f"Project robots excludes {url}")
        require(page.canonicals == [url] and page.metadata.get("og:url") == url, f"Canonical or social URL mismatch on {url}")
        require(page.main_count == page.heading_count == 1, f"Expected one main landmark and H1 on {url}")
        for key in ("description", "viewport", "og:title", "og:description", "og:image", "twitter:title", "twitter:description"):
            require(page.metadata.get(key), f"Missing {key} on {url}")
        require(page.title.strip() and len(" ".join(page.main_text)) > 100, f"Missing meaningful title or HTML content on {url}")
        page.assets.append(page.metadata["og:image"])
        return url, page

    with ThreadPoolExecutor(max_workers=6) as workers:
        pages = dict(workers.map(audit_page, urls))

    for field, values in [
        ("titles", [page.title for page in pages.values()]),
        ("descriptions", [page.metadata["description"] for page in pages.values()]),
        ("main content", [" ".join(page.main_text) for page in pages.values()]),
    ]:
        normalized = {" ".join(value.split()).casefold() for value in values}
        require(len(normalized) == len(urls), f"Duplicate page {field}")

    home_schema, = pages[base].schemas
    founder = home_schema.get("founder", {})
    require(home_schema.get("@type") == "Organization" and home_schema.get("name") == site["name"]
            and home_schema.get("url") == home_url and home_schema.get("email") == site["email"], "Organization schema mismatch")
    require(founder.get("@type") == "Person" and founder.get("name") == site["founder"]
            and founder.get("alternateName") == site["founder_alias"] and site["github"] in founder.get("sameAs", []), "Founder schema mismatch")
    about_schema, = pages[urljoin(base, "about/")].schemas
    require(about_schema == {"@context": "https://schema.org", **founder}, "About and home founder schema differ")
    for route, project in project_routes.items():
        if software := project.get("software"):
            app, = pages[urljoin(base, route)].schemas
            require(app.get("@type") == "SoftwareApplication" and app.get("name") == project["name"]
                    and app.get("url") == urljoin(base, route) and app.get("operatingSystem") == software["platforms"]
                    and app.get("softwareVersion") == software["version"], f"Software schema mismatch for {route}")

    for route, project in project_routes.items():
        if info := project.get("release_info"):
            page = pages[urljoin(base, route)]
            require(project.get("release") in page.links, f"Missing public release link for {route}")
            text = " ".join(page.main_text)
            require(all(info[key] in text for key in ("packages", "note")), f"Missing public release details for {route}")
            date_value = datetime.fromisoformat(info["date"])
            require(f"{date_value.day} {date_value.strftime('%B %Y')}" in text, f"Missing release date for {route}")

    require(home_url in pages[base].links and "mailto:" + site["email"] in pages[base].links, "Company page must link to homepage and contact")
    require(all(home_url in page.links for page in pages.values()), "Missing hostname homepage navigation")
    if live:
        status, final, robots_header, contents = fetch(home_url)
        hostname = Page(contents)
        require(status == 200 and final == home_url and not blocks_indexing(robots_header), "Hostname homepage unavailable")
        require(hostname.canonicals == [home_url] and base in {urljoin(home_url, href) for href in hostname.links}, "Hostname homepage canonical or company link missing")
    update_page = pages[urljoin(base, "development/")]
    updates = load_json("updates.json")
    update_ids = [item["id"] for item in updates]
    aliases = [alias for item in updates for alias in item.get("aliases", [])]
    identifiers = update_ids + aliases
    require(len(set(identifiers)) == len(identifiers) and all(re.fullmatch(r"[a-z0-9-]+", identifier) for identifier in identifiers), "Invalid or duplicate update anchors")
    require(all(update_page.id_counts.get(identifier) == 1 for identifier in identifiers), "Missing or duplicate public update fragments")
    project_names = {project["slug"]: project["name"] for project in projects}
    project_names["beacon"] = site["name"] + " website"
    ordered = sorted(updates, key=lambda item: (item["date"], item["id"]), reverse=True)
    expected_groups = {}
    for item in ordered:
        require(item["project"] in project_names, "Unknown changelog project")
        require(item["kind"] in {"release", "preview", "source", "site"}, "Unknown changelog entry type")
        expected_groups.setdefault(item["project"], []).append(item["id"])
    require(update_page.changelog_groups == expected_groups, "Project groups must contain only their updates, newest first, with no empty sections")
    require(update_page.jump_links == ["#project-" + slug for slug in update_page.changelog_groups], "Project navigation does not match its visible groups")
    require(set(update_page.changelog_entries) == set(update_ids), "Unexpected changelog posts")
    for item in updates:
        identifier = item["id"]
        entry = update_page.changelog_entries[identifier]
        require(item["title"] in update_page.main_text and item["body"] in update_page.main_text and item["link_text"] in update_page.main_text, f"Missing changelog text: {identifier}")
        require(entry["dates"] == [item["date"]] and entry["kind"] == item["kind"], f"Incorrect date or type: {identifier}")
        require(urlsplit(item["source"]).scheme == "https" and entry["links"] == ["#" + identifier, item["source"]], f"Missing public reference or permalink: {identifier}")
    feed_url = urljoin(base, "feed.xml")
    journal_url = urljoin(base, "development/")
    require([urljoin(journal_url, link) for link in update_page.feeds] == [feed_url], "RSS autodiscovery missing")
    subscription_url = urljoin(base, "subscribe/")
    subscription = pages[subscription_url]
    require(subscription_url in {urljoin(journal_url, link) for link in update_page.links}, "RSS subscription page link missing")
    require(feed_url not in {urljoin(journal_url, link) for link in update_page.links}, "Journal links visitors directly to raw RSS")
    require([urljoin(subscription_url, link) for link in subscription.feeds] == [feed_url], "Subscription RSS autodiscovery missing")
    require({feed_url, journal_url} <= {urljoin(subscription_url, link) for link in subscription.links}, "Subscription page navigation missing")
    require(feed_url in subscription.main_text, "RSS address must be visible for copying")
    feed_bytes = site_resource(feed_url)
    require(b'<?xml-stylesheet type="text/css" href="assets/feed.css"?>' in feed_bytes.split(b"<rss", 1)[0], "RSS stylesheet declaration missing")
    feed_css = site_resource(urljoin(base, "assets/feed.css"))
    require(b"rss channel" in feed_css and b"color-scheme: dark" in feed_css, "RSS presentation stylesheet missing")
    feed = ElementTree.fromstring(feed_bytes)
    require(feed.tag == "rss" and feed.get("version") == "2.0", "Invalid RSS root")
    channel = feed.find("channel")
    require(channel is not None and channel.findtext("link") == journal_url, "RSS channel URL mismatch")
    self_link = channel.find("{http://www.w3.org/2005/Atom}link")
    require(self_link is not None and self_link.get("href") == feed_url and self_link.get("rel") == "self", "RSS self link mismatch")
    items = channel.findall("item")
    require(len(items) == len(ordered), "RSS entry count mismatch")
    for entry, update in zip(items, ordered):
        permalink = journal_url + "#" + update["id"]
        name = project_names[update["project"]]
        require(entry.findtext("title") == f"{name}: {update['title']}" and entry.findtext("description") == update["body"], "RSS content differs from public changelog")
        require(entry.findtext("category") == name, "RSS project category mismatch")
        require(entry.findtext("link") == permalink and entry.findtext("guid") == permalink, "RSS permalink mismatch")
        require(entry.findtext("pubDate") == datetime.fromisoformat(update["date"]).strftime("%a, %d %b %Y 00:00:00 GMT"), "RSS date mismatch")
    directory = pages[urljoin(base, "sitemap/")]
    directory_targets = {urljoin(base + "sitemap/", href) for href in directory.links}
    require(expected_urls - {urljoin(base, "sitemap/")} <= directory_targets, "Website directory omits an indexable page")
    require(urljoin(base, "sitemap/") in {urljoin(base + "technology/", href) for href in pages[urljoin(base, "technology/")].links}, "Website directory is not linked from Technology")

    contact_page = pages[urljoin(base, "contact/")]
    require([link for link in contact_page.links if urlsplit(link).scheme == "mailto"] == ["mailto:" + site["email"]], "Contact page must have exactly one business email link")
    require({"Business email", "Project support", "Official presence"} <= set(contact_page.main_text), "Contact sections missing")
    require({"general", "business", "support", "testing", "security", "media", "bug-reports", "official-presence"} <= contact_page.ids, "Legacy contact anchors missing")
    require("For suspected security vulnerabilities, contact us privately by email rather than posting a public issue. Never include passwords, tokens or personal data." in contact_page.main_text, "Private security reporting guidance missing")
    require({project["source"] + "/issues" for project in projects if project.get("source")} <= set(contact_page.links), "Missing project issue tracker")
    require(all(urljoin(base, route) in {urljoin(base + "contact/", link) for link in contact_page.links} for route in ("development/", "subscribe/")), "Missing public communications links")

    internal_assets = set()
    external_links = set()
    local_link_count = 0
    for url, page in pages.items():
        for href in page.links:
            target = urljoin(url, href)
            parts = urlsplit(target)
            if parts.scheme == "mailto":
                require(parts.path == site["email"], f"Incorrect business email on {url}")
                require(not parts.fragment and not parts.query, "Unexpected mail link parameters")
                continue
            if (parts.scheme, parts.netloc) != (urlsplit(base).scheme, urlsplit(base).netloc):
                require(parts.scheme == "https", f"Unexpected non-HTTPS link on {url}")
                external_links.add(target)
                continue
            destination = parts._replace(fragment="", query="").geturl()
            if destination == feed_url:
                require(not parts.fragment and not parts.query, f"Invalid RSS link: {target}")
                local_link_count += 1
                continue
            if destination == home_url:
                require(not parts.fragment, f"Unexpected homepage fragment: {target}")
                local_link_count += 1
                continue
            require(destination in pages, f"Broken internal link from {url} to {target}")
            require(not parts.fragment or unquote(parts.fragment) in pages[destination].ids, f"Broken fragment from {url} to {target}")
            local_link_count += 1
        for asset in page.assets:
            absolute = urljoin(url, asset)
            require(absolute.startswith(base), f"Unexpected external asset: {absolute}")
            internal_assets.add(absolute)

    with ThreadPoolExecutor(max_workers=6) as workers:
        list(workers.map(site_resource, sorted(internal_assets)))

    external_results = []
    if external:
        with ThreadPoolExecutor(max_workers=6) as workers:
            responses = workers.map(fetch, sorted(external_links))
            for url, (status, final, _, _) in zip(sorted(external_links), responses):
                require(status == 200 and final.startswith("https://"), f"External link failed: {url}")
                external_results.append({"url": url, "status": status, "final": final})
    return {
        "source": source, "checked_at": datetime.now(timezone.utc).isoformat(),
        "verification_url": proof_url, "verification_sha256": verification["sha256"],
        "sitemap_url": sitemap_url, "project_robots": robots_url, "host_robots_status": host_robots_status,
        "http_home_final": http_redirect, "internal_link_occurrences": local_link_count,
        "local_assets": sorted(internal_assets), "external_links": external_results,
        "pages": [{"url": url, "title": page.title, "description": page.metadata["description"],
                   "canonical": page.canonicals[0], "main_text_words": len(" ".join(page.main_text).split()),
                   "structured_data": [item["@type"] for item in page.schemas]} for url, page in pages.items()],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="check the current live HTTPS site against generated output")
    parser.add_argument("--external", action="store_true", help="also fetch all external links")
    parser.add_argument("--json", type=Path, help="write an audit record")
    args = parser.parse_args()
    try:
        result = audit(args.live, external=args.external)
    except (OSError, ValueError, KeyError, ElementTree.ParseError) as error:
        parser.exit(1, f"Validation failed. {error}\n")
    if args.json:
        args.json.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Validated {len(result['pages'])} pages and ownership verification in {result['source']}.")
