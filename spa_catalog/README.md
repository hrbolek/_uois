# SPA catalog

The catalog serves the landing page and registered applications. It does not
authenticate users or provide GraphQL; in the Entra Compose stack requests
arrive through `uois_bridge` and applications use `/api/gql`.

## Add an application

1. Add an HTML entry point and a Markdown description to [htmls](./htmls/).
   The HTML can load a published JavaScript bundle and CSS from a CDN. Pin
   external dependencies to a version when reproducible deployments matter.
2. Add an entry to [config.json](./config.json). The key is the URL prefix;
   choose a unique name that does not collide with `/index`, `/generic`,
   `/api`, authentication or other existing routes. For example:

   ```json
   "myapp": {
     "file": "myapp.html",
     "title": "My application",
     "authors": "Author",
     "markdownfile": "myapp.md"
   }
   ```

3. Configure the application to use the same-origin GraphQL URL `/api/gql`.
   Authentication is handled outside the catalog.
4. Rebuild and start the catalog from the repository root:

   ```bash
   docker compose -f docker-compose.entra.yml build spa_catalog
   docker compose -f docker-compose.entra.yml up -d spa_catalog
   ```

   The same commands work with `docker-compose.entra.hardening.yml`; the
   catalog is not published in either variant and is reached through the
   bridge.

5. Through the configured entry point, check the card at `/index`, the
   application at `/myapp/`, any client-side route after refresh, its browser
   console and network requests, and an authenticated GraphQL query.

The routes are registered when the catalog starts. When supplying different
files through `SPA_CATALOG_CONFIG` or `SPA_CATALOG_HTML_DIR`, restart the
service after changing the configuration. Paths in the configuration are
relative to the HTML directory.

## Current limitations

Each configured application serves its `file` for all paths under its URL
prefix; it does not serve arbitrary local JavaScript, CSS, or other assets
from that prefix. Existing single-HTML applications and CDN-backed entry
points use this contract. The `/generic/` route is a separate special case
that serves local files from `htmls/dyn` and falls back to its `index.html`.
General support for self-contained, multi-file SPA builds is not implemented.

The existing `generic_` and `exams` entries refer to missing files and need
their intended applications or descriptions restored before they can work.
CDN-backed applications also require the browser to reach their external
dependencies. The catalog does not build JavaScript applications.
