# Omnivareth | Project Beacon

Canonical public website: https://reblebro.github.io/

The user-site repository owns the root URLs. The old project-site repository (Reblebro/omnivareth) serves the About page and compatibility redirects under /omnivareth/. Never change canonical routes back to the project-site prefix.

## Maintenance
Edit source/content/projects.json and source/content/updates.json for project and journal changes. The original renderer is retained in source/scripts; source/home.html is the homepage template. Run python3 scripts/build.py from this repository to regenerate the root pages and run python3 scripts/validate.py to check canonical links, assets, portfolio coverage and sitemap. Commit source and generated files together. The static assets are stored once in assets/.

The old project-site About page and legacy RSS snapshot should be synchronized whenever those outputs change. Legacy HTML redirects preserve query strings and fragments. GitHub Pages uses HTML redirects, not HTTP 301 responses. The canonical RSS address is https://reblebro.github.io/feed.xml.

The existing Google verification file must not be modified.

### Development changelog

Only add public releases, opt-in previews, or source milestones a visitor can try or read now. Give each entry a project slug, kind, date, stable ID, short user-facing summary, and one public link; releases and previews should link to the exact tag. Use `beacon` only for visitor-facing website changes. Omit internal test runs, unapproved builds, routine maintenance, and projects without a milestone. The page and RSS feed share this list; when consolidating old posts, keep their fragments in `aliases`.


### Allworks Easter egg

The small John portrait on the homepage links to `downloads/allworks/latest.ipa`, the latest iPhone preview intentionally approved for public download. This is an unsigned file, not an iOS installer or updater. The source and unpromoted builds remain in the private Emberreach repository.

For a new public preview, verify the unsigned IPA, replace `latest.ipa` and update its version, build and SHA-256 in `latest.json`. Run `python3 scripts/build.py` and commit the regenerated homepage with the new artifact. The link stays fixed, and its download name and accessible label follow the manifest.
