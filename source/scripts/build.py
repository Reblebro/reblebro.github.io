#!/usr/bin/env python3
"""Render the public Omnivareth site using only the Python standard library."""
from datetime import date
from html import escape
from pathlib import Path
from shutil import copytree
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
import json
from validate import audit


ROOT = Path(__file__).resolve().parent.parent
PUBLISH = ROOT / "docs"


def read_data(name):
    return json.loads((ROOT / "content" / f"{name}.json").read_text(encoding="utf-8"))


site = read_data("site")
projects = read_data("projects")
updates = read_data("updates")
base = site["base_url"].rstrip("/") + "/"
prefix = urlsplit(base).path
home_url = site["home_url"]
email = escape(site["email"])
founder_intro = f"Founded by {site['founder']}, Omnivareth develops independent software and researches autonomous intelligence."
development_notice = (
    '<p class="development-notice"><strong>Early development.</strong> '
    'Our software is in very early development. Some features may be incomplete or may behave unexpectedly.</p>'
)
nav_pages = [
    ("/", "Home"), ("technology/", "Technology"), ("research/", "Research"),
    ("development/", "Development"), ("collaboration/", "Collaboration"),
    ("", "About & contact"),
]
pages = []
founder_schema = {
    "@type": "Person", "@id": base + "about/#founder",
    "name": site["founder"], "alternateName": site["founder_alias"],
    "jobTitle": "Founder & CEO", "url": base + "about/",
    "sameAs": [site["github"]],
    "worksFor": {"@id": base + "#organization"},
}
organization_schema = {
    "@type": "Organization", "@id": base + "#organization",
    "name": site["name"], "url": home_url,
    "description": founder_intro, "email": site["email"],
    "logo": base + "assets/icon.png",
    "slogan": site["tagline"], "founder": founder_schema,
}


def path(route=""):
    return escape(home_url if route == "/" else prefix + route, quote=True)


def button(label, href, cls="button"):
    return f'<a class="{cls}" href="{escape(href)}">{escape(label)} <span aria-hidden="true">↗</span></a>'


def navigation(active):
    links = []
    for route, label in nav_pages:
        current = ' aria-current="page"' if route == active else ""
        links.append(f'<a href="{path(route)}"{current}>{escape(label)}</a>')
    return "\n".join(links)


def masthead(label, title, lead, *, tagline=None):
    statement = f'\n    <p class="page-tagline">{escape(tagline)}</p>' if tagline else ""
    return f"""<header class="page-intro">
    <p class="eyebrow">{escape(label)}</p>
    <h1>{escape(title)}</h1>{statement}
    <p class="lede">{escape(lead)}</p>
  </header>"""


def render(route, title, description, content, *, active=None, indexed=True, schema=None):
    brand = escape(site["name"])
    title = escape(title)
    description = escape(description)
    canonical = escape(base + route)
    social_image = escape(base + "assets/share.png")
    structured = ""
    if schema:
        properties = {"@context": "https://schema.org", **schema}
        structured = '<script type="application/ld+json">' + json.dumps(properties).replace("<", "\\u003c") + "</script>"
    metadata = (
        f'<link rel="canonical" href="{canonical}">' if indexed
        else '<meta name="robots" content="noindex">'
    )
    feed_link = f'<link rel="alternate" type="application/rss+xml" title="Omnivareth development updates" href="{path("feed.xml")}">' if route in {"development/", "subscribe/"} else ""
    current = route if active is None else active
    html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b0a11">
  <title>{title}</title>
  <meta name="description" content="{description}">
  {metadata}
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="{brand}">
  <meta property="og:title" content="{title}">
  <meta property="og:description" content="{description}">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="{social_image}">
  <meta property="og:image:type" content="image/png">
  <meta property="og:image:width" content="512">
  <meta property="og:image:height" content="512">
  <meta property="og:image:alt" content="Omnivareth mark">
  <meta name="twitter:card" content="summary">
  <meta name="twitter:title" content="{title}">
  <meta name="twitter:description" content="{description}">
  <meta name="twitter:image" content="{social_image}">
  <meta name="twitter:image:alt" content="Omnivareth mark">
  <link rel="icon" type="image/png" sizes="32x32" href="{path("assets/favicon.png")}">
  <link rel="apple-touch-icon" href="{path("assets/icon.png")}">
  <link rel="stylesheet" href="{path("assets/site.css")}">
  {structured}{feed_link}
</head>
<body>
  <a class="skip" href="#content">Skip to content</a>
  <header class="site-header">
    <div class="shell header-inner">
      <a class="wordmark" href="{path("/")}"><img src="{path("assets/favicon.png")}" width="30" height="30" alt="">Omnivareth</a>
      <nav aria-label="Main navigation">{navigation(current)}</nav>
    </div>
  </header>
  <main id="content" tabindex="-1" class="shell">
    {content}
  </main>
  <footer class="site-footer">
    <div class="shell footer-inner">
      <div><a class="footer-name" href="{path("/")}">{brand}</a><p>{escape(site["principle"])}</p></div>
      <div class="footer-links">
        <a href="{escape(site['repository'])}">Website source</a>
        <a href="{path("contact/")}">Contact</a>
      </div>
    </div>
  </footer>
</body>
</html>
"""
    target = PUBLISH / route / "index.html" if not route.endswith(".html") else PUBLISH / route
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(line.rstrip() for line in html.split("\n")), encoding="utf-8")
    if indexed:
        pages.append(base + route)


def project_list(items):
    rows = []
    for project in items:
        slug = project["slug"]
        rows.append(f"""<li>
      <a class="project-row" href="{path("technology/" + slug + "/")}">
        <span class="project-heading">
          <span class="project-name">{escape(project['name'])}</span>
          <span class="project-field">{escape(project['field'])}</span>
        </span>
        <span class="project-summary">{escape(project['summary'])}</span>
        <span class="project-status">{escape(project['status'])}<span class="row-arrow" aria-hidden="true">↗</span></span>
      </a>
    </li>""")
    return '<ul class="portfolio">' + "\n".join(rows) + "</ul>"


copytree(ROOT / "static", PUBLISH, dirs_exist_ok=True)
(PUBLISH / ".nojekyll").touch()
render("", "About & Contact | Omnivareth", "Meet Omnivareth, its founder Richard LaVelle, and our approach to independent engineering. Contact us about software, research and collaboration.", f"""
  {masthead("Organization", "About Omnivareth", site["description"])}
  <div class="essays">
    <section><h2>Our purpose</h2><p>{escape(founder_intro)} Our long-term ambition is to build technology we can understand, maintain and adapt.</p><a class="text-link" href="{path("technology/")}">Explore our technology <span aria-hidden="true">↗</span></a></section>
    <section><h2>{escape(site["founder"])}</h2><p class="status-label">Founder &amp; CEO</p><p>{escape(site["founder"])} uses the online alias {escape(site["founder_alias"])}. Learn more about the organization and its engineering direction.</p><a class="text-link" href="{path("about/")}">Founder and company <span aria-hidden="true">↗</span></a></section>
    <section><h2>Get in touch</h2><p>Contact us about technical collaboration, public projects or reproducible engineering findings.</p><p><a class="contact-address" href="mailto:{email}">{email}</a></p><a class="text-link" href="{path("contact/")}">Contact and support <span aria-hidden="true">↗</span></a></section>
    <section><h2>{escape(site["principle"])}</h2><p>We welcome focused collaboration and share findings where the work benefits both sides.</p><a class="text-link" href="{path("collaboration/")}">Collaborate with Omnivareth <span aria-hidden="true">↗</span></a></section>
  </div>
  <div class="actions">{button("Return to homepage", home_url, "button primary")}</div>
""", schema=organization_schema)

render("technology/", "Software & Technology Projects | Omnivareth", "Explore Omnivareth's public software portfolio: !Scale, Aether, Voramnia, Parallax, Nexio, Moros and Veykreth, plus public autonomous intelligence research.", f"""
  {masthead("Portfolio", "Technology", "Seven public software repositories and one public research overview. Each entry identifies what you can access today.")}
  {development_notice}
  {project_list(projects)}
  <p><a class="text-link" href="{path("sitemap/")}">Browse the complete website directory <span aria-hidden="true">↗</span></a></p>
""")

for project in projects:
    name = project["name"]
    route = "technology/" + project["slug"] + "/"
    actions = []
    if source := project.get("source"):
        actions.append(button(f"{name} repository" if project["status"] == "Public placeholder" else f"{name} source", source))
    if release := project.get("release"):
        actions.append(button(f"{name} downloads and release notes", release, "button primary"))
    links = '<div class="actions">' + "".join(actions) + "</div>" if actions else ""
    release_info = ""
    if info := project.get("release_info"):
        published = date.fromisoformat(info["date"])
        display = f"{published.day} {published.strftime('%B %Y')}"
        release_info = f"""
    <section class="release-info" aria-label="Public release details">
      <h3>Public release {escape(project["software"]["version"])}</h3>
      <p>Published <time datetime="{published.isoformat()}">{display}</time> on GitHub.</p>
      <p>{escape(info["packages"])}</p>
      <p>{escape(info["note"])}</p>
    </section>"""
    app_schema = None
    if software := project.get("software"):
        app_schema = {
            "@type": "SoftwareApplication", "@id": base + route + "#software",
            "name": name, "url": base + route, "description": project["summary"],
            "applicationCategory": software["category"], "operatingSystem": software["platforms"],
            "softwareVersion": software["version"], "publisher": {"@id": base + "#organization"},
            "sameAs": [project["source"]],
        }
    intro = project.get("page_intro", project["summary"])
    sections = ""
    if blocks := project.get("page_sections"):
        sections = '\n  <div class="essays">\n' + "\n".join(
            f'    <section><h2>{escape(block["title"])}</h2><p>{escape(block["text"])}</p></section>'
            for block in blocks
        ) + "\n  </div>"
    notice = development_notice
    if page_notice := project.get("page_notice"):
        notice = f'<p class="development-notice"><strong>{escape(page_notice)}</strong></p>'
    render(route, f"{name} | {project.get('search_title', project['field'])} | Omnivareth",
           intro, f"""
  <a class="back-link" href="{path("technology/")}"><span aria-hidden="true">←</span> All technology projects</a>
  {masthead(project.get("page_eyebrow", project["field"]), name, intro, tagline=project.get("page_tagline"))}{sections}
  <section class="prose">
    <h2>Development status</h2>
    <p class="status-label">{escape(project["status"])}</p>
    <p>{escape(project["detail"])}</p>{release_info}
    {notice}
    {links}
  </section>
""", active="technology/", schema=app_schema)

render("research/", "Research | Omnivareth", "Research directions at Omnivareth include autonomous development, knowledge architectures, distributed intelligence and technological independence.", f"""
  {masthead("Research", "Research directions", "We investigate how independent software systems can retain knowledge, coordinate work and produce engineering results people can verify.")}
  <div class="essays">
    <section><h2>Autonomous development</h2><p>Explore how systems can turn requirements into software changes and verify their results. We study the points where human judgment and review matter most.</p></section>
    <section><h2>Reusable knowledge architectures</h2><p>Investigate how to preserve engineering decisions, evidence and constraints in forms that can inform future work.</p></section>
    <section><h2>Distributed intelligence</h2><p>Study how specialized systems can divide work, share relevant context and reconcile results across boundaries.</p></section>
    <section><h2>Technological independence</h2><p>Investigate which dependencies constrain control over a software stack and how portable components, documented formats and reproducible builds can increase that control.</p></section>
  </div>
""")

ordered_updates = sorted(updates, key=lambda item: (item["date"], item["id"]), reverse=True)
project_names = {project["slug"]: project["name"] for project in projects}
project_names["beacon"] = site["name"] + " website"
kind_labels = {"release": "Release", "preview": "Preview", "source": "Source milestone", "site": "Site launch"}
updates_by_project = {}
for update in ordered_updates:
    updates_by_project.setdefault(update["project"], []).append(update)


def project_order(slug):
    # Downloads up front, then source milestones, then archived website news.
    entries = updates_by_project[slug]
    rank = 2 if slug == "beacon" else 0 if any(row["kind"] in {"release", "preview"} for row in entries) else 1
    return rank, -date.fromisoformat(entries[0]["date"]).toordinal(), project_names[slug].casefold()


def render_update(update):
    identifier = escape(update["id"])
    title = escape(update["title"])
    day = date.fromisoformat(update["date"])
    date_text = f"{day.day} {day.strftime('%b %Y')}"
    aliases = "".join(f'<span class="changelog-alias" id="{escape(alias)}"></span>' for alias in update.get("aliases", []))
    return f"""<article class="changelog-entry" id="{identifier}" data-update-kind="{escape(update['kind'])}">
          {aliases}<p class="changelog-meta"><a href="#{identifier}" aria-label="Permalink to {title}"><time datetime="{day}">{date_text}</time></a><span>{kind_labels[update['kind']]}</span></p>
          <h3>{title}</h3>
          <p class="changelog-summary">{escape(update['body'])}</p>
          <a class="text-link changelog-action" href="{escape(update['source'])}">{escape(update['link_text'])} <span aria-hidden="true">↗</span></a>
        </article>"""


changelog_sections = []
project_jump_links = []
for slug in sorted(updates_by_project, key=project_order):
    project = escape(project_names[slug])
    section_id = "project-" + escape(slug)
    project_jump_links.append(f'<a href="#{section_id}">{project}</a>')
    rows = "\n        ".join(render_update(update) for update in updates_by_project[slug])
    changelog_sections.append(f"""<section class="changelog-group" id="{section_id}" data-changelog-project="{escape(slug)}" aria-labelledby="{section_id}-heading">
      <h2 id="{section_id}-heading">{project}</h2>
      <div>{rows}</div>
    </section>""")

render("development/", "Development | Omnivareth", "See public software releases, previews, and milestones by Omnivareth project.", f"""
  {masthead("Project changelog", "Development", "Public releases, previews, and project milestones.")}
  <div class="changelog">
    <nav class="changelog-nav" aria-label="Jump to a project">
      {''.join(project_jump_links)}
    </nav>
    {''.join(changelog_sections)}
    <p class="changelog-links"><a href="{path("technology/")}">All projects</a><a href="{path("subscribe/")}">Subscribe via RSS</a></p>
  </div>
""")

render("collaboration/", "Collaboration | Omnivareth", "Collaborate with Omnivareth on compatibility testing, reproducible defect reports, software engineering and technical improvements.", f"""
  {masthead("Collaboration", "Independence without isolation.", "We welcome focused technical collaborations where both teams can learn from or use the result.")}
  <div class="essays">
    <section><h2>Compatibility testing</h2><p>Test a build against agreed platforms and workflows. Share the conditions, observed behavior and results so both teams can act on them.</p></section>
    <section><h2>Reproducible defect reports</h2><p>Describe the smallest reproduction we can find, including versions, inputs and steps. Add relevant diagnostics when they help explain the failure.</p></section>
    <section><h2>Software engineering</h2><p>Contribute focused fixes, tests and technical improvements through a review process that works for both teams.</p></section>
    <section><h2>Project First Contact</h2><p>First Contact is Omnivareth’s outreach initiative for exploring technical collaboration.</p><a class="text-link" href="{path("contact/")}">Contact Omnivareth <span aria-hidden="true">↗</span></a></section>
  </div>
""")

about_description = f"Learn about Omnivareth and its founder and CEO, {site['founder']}, known online as {site['founder_alias']}."
render("about/", f"About Omnivareth | {site['founder']}, Founder & CEO", about_description, f"""
  {masthead("Organization", "About Omnivareth", site["description"])}
  <div class="essays">
    <section id="founder"><h2>{escape(site['founder'])}</h2><p class="status-label">Founder &amp; CEO</p><p>{escape(site['founder'])}, who uses the online alias {escape(site['founder_alias'])}, founded Omnivareth to explore what independent engineering can make possible across software, operating systems and intelligence.</p><a class="text-link" href="{escape(site['github'])}">Founder’s public GitHub profile <span aria-hidden="true">↗</span></a></section>
    <section><h2>{escape(site['tagline'])}</h2><p>Our long-term ambition is to build technology we can understand, maintain and adapt, from individual applications to the systems they depend on.</p></section>
    <section><h2>{escape(site['principle'])}</h2><p>We pursue control over our own engineering decisions while sharing findings and collaborating where the work benefits both sides.</p></section>
  </div>
""", schema=founder_schema)

issue_links = "".join(
    f'<li><a class="text-link" href="{escape(project["source"] + "/issues")}">{escape(project["name"])} issues <span aria-hidden="true">↗</span></a></li>'
    for project in projects if project.get("source")
)
render("contact/", "Contact | Omnivareth", "Official Omnivareth contact information, business inquiries, software support, bug reports, beta testing, security and media inquiries.", f"""
  {masthead("Communications", "Get in touch", "Contact Omnivareth about our software, business opportunities, research, testing or security.")}
  <div class="contact-list communications">
    <section id="business"><h2>Business email</h2><div class="contact-detail"><a class="contact-address" href="mailto:{email}">{email}</a><p><span id="general">General inquiries</span>, business partnerships, <span id="support">technical support</span>, <span id="testing">beta testing</span> and <span id="media">media inquiries</span>.</p><p id="security">For suspected security vulnerabilities, contact us privately by email rather than posting a public issue. Never include passwords, tokens or personal data.</p></div></section>
    <section id="bug-reports"><h2>Project support</h2><div class="contact-detail"><p>Report bugs or request features through the relevant public issue tracker. Include the product version, platform and reproduction steps. Remove private information before posting.</p><ul class="issue-links">{issue_links}</ul><p>For other projects or private reports, use the business email above.</p></div></section>
    <section id="official-presence"><h2>Official presence</h2><div class="contact-detail"><p><a class="text-link" href="https://www.facebook.com/people/Omnivareth/61597618614261/">Omnivareth on Facebook <span aria-hidden="true">↗</span></a></p><p><a class="text-link" href="{escape(site['github'])}">Founder’s public GitHub profile <span aria-hidden="true">↗</span></a></p><p><a class="text-link" href="{escape(site['repository'])}">Project Beacon repository <span aria-hidden="true">↗</span></a></p><p><a class="text-link" href="{path("development/")}">Development journal <span aria-hidden="true">↗</span></a> · <a class="text-link" href="{path("subscribe/")}">Subscribe via RSS <span aria-hidden="true">↗</span></a></p></div></section>
  </div>
""")

render("subscribe/", "Subscribe | Omnivareth", "Follow Omnivareth’s public engineering updates with a free RSS subscription. No account with Omnivareth is required.", f"""
  {masthead("Development", "Follow our progress", "Follow our public engineering milestones and software updates in your preferred RSS reader.")}
  <section class="prose">
    <h2>RSS subscription address</h2>
    <p>RSS (Really Simple Syndication) lets a feed reader check for new development updates automatically. It is free to follow and requires no Omnivareth account.</p>
    <p><a class="contact-address" href="{path("feed.xml")}">{escape(base + "feed.xml")}</a></p>
    <p>Copy this address into your RSS reader to subscribe. Opening the address directly displays the machine-readable feed, which may look like plain text in your browser.</p>
    <div class="actions">{button("Read development updates", prefix + "development/", "button primary")}</div>
  </section>
""", active="development/")

def directory_list(items):
    return "<ul>" + "".join(
        f'<li><a href="{path(route)}">{escape(label)}</a></li>'
        for route, label in items
    ) + "</ul>"


render("sitemap/", "Website Directory | Omnivareth", "Browse every public Omnivareth page, including the technology portfolio, public software and research projects, engineering updates and collaboration information.", f"""
  {masthead("Site map", "Website directory", "Explore Omnivareth’s public pages and find the technology, research and collaboration information you need.")}
  <div class="essays">
    <section><h2>Explore Omnivareth</h2>{directory_list(nav_pages + [("about/", "Founder and company"), ("contact/", "Contact details"), ("subscribe/", "RSS subscriptions")])}</section>
    <section><h2>Technology projects</h2>{directory_list([("technology/" + p["slug"] + "/", p["name"] + " — " + p.get("search_title", p["field"])) for p in projects])}</section>
  </div>
""")

render("404.html", "Page not found | Omnivareth", "Find your way back to Omnivareth’s public site.",
       masthead("Page not found", "That address has no page.", "Return to the Omnivareth homepage or browse the technology portfolio.") +
       '<div class="actions">' + button("Omnivareth home", home_url, "button primary") +
       button("Explore technology", prefix + "technology/") + "</div>",
       active=None, indexed=False)

sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
for url in pages:
    ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = url
ET.indent(sitemap)
ET.ElementTree(sitemap).write(PUBLISH / "sitemap.xml", encoding="utf-8", xml_declaration=True)
(PUBLISH / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}sitemap.xml\n", encoding="utf-8")
# Generate a deterministic RSS feed from the same reviewed public journal.
feed_lines = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<?xml-stylesheet type="text/css" href="assets/feed.css"?>',
    '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">',
    '  <channel>',
    '    <title>Omnivareth development updates</title>',
    f'    <link>{escape(base + "development/")}</link>',
    '    <description>Public releases, previews, and project milestones from Omnivareth.</description>',
    '    <language>en</language>',
    f'    <atom:link href="{escape(base + "feed.xml")}" rel="self" type="application/rss+xml"/>',
]
for update in ordered_updates:
    permalink = escape(base + "development/#" + update["id"])
    project = escape(project_names[update["project"]])
    # Changelog dates have day precision; RSS represents that day at midnight UTC.
    published = date.fromisoformat(update["date"]).strftime("%a, %d %b %Y 00:00:00 GMT")
    feed_lines.extend([
        '    <item>',
        f'      <title>{project}: {escape(update["title"])}</title>',
        f'      <category>{project}</category>',
        f'      <link>{permalink}</link>',
        f'      <guid isPermaLink="true">{permalink}</guid>',
        f'      <description>{escape(update["body"])}</description>',
        f'      <pubDate>{published}</pubDate>',
        '    </item>',
    ])
feed_lines.extend(['  </channel>', '</rss>'])
(PUBLISH / "feed.xml").write_text("\n".join(feed_lines) + "\n", encoding="utf-8")

audit()
print(f"Rendered and validated {len(pages)} indexable pages for {base}")
