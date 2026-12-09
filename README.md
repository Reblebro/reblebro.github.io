# Omnivareth | Project Beacon

Canonical public website: https://reblebro.github.io/

The user-site repository owns the root URLs. The old project-site repository (Reblebro/omnivareth) serves the About page and compatibility redirects under /omnivareth/. Never change canonical routes back to the project-site prefix.

## Maintenance
Edit source/content/projects.json and source/content/updates.json for project and journal changes. The original renderer is retained in source/scripts; source/home.html is the homepage template. Run python3 scripts/build.py from this repository to regenerate the root pages and run python3 scripts/validate.py to check canonical links, assets, portfolio coverage and sitemap. Commit source and generated files together. The static assets are stored once in assets/.

The old project-site About page and legacy RSS snapshot should be synchronized whenever those outputs change. Legacy HTML redirects preserve query strings and fragments. GitHub Pages uses HTML redirects, not HTTP 301 responses. The canonical RSS address is https://reblebro.github.io/feed.xml.

The existing Google verification file must not be modified.
