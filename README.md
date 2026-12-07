# ReadME

## What is going on

This is a project for students. Students are cooperating on this project under supervision of teacher.
It is also a model of an information systems which could be used for some administrative task in university life.

## Used technologies

- Python (see https://www.python.org/)
    - SQLAlchemy for modelling the database entitied (async queries) (see https://www.sqlalchemy.org/)
    - FastAPI for API definition and run (see https://fastapi.tiangolo.com/)
    - Uvicorn as executor of FastAPI (see https://www.uvicorn.org/)
    - Strawberry for GraphQL endpoint (federated GraphQL) (see https://strawberry.rocks/)
    - Apollo federation for GraphQL federation queries (see https://www.apollographql.com/docs/federation/)

- Javascript (see https://developer.mozilla.org/en-US/docs/Web/JavaScript)
    - ReactJS as a library for building bricks of user interface (see https://react.dev/)
    - fetch for fetching the data from endpoints

- Docker (see https://www.docker.com/)
    - containerization of applications
    - inner connection of containers
    - deployment of service stacks (see https://docs.docker.com/compose/)

- Postgres (see https://www.postgresql.org/)
    - and its compatible replacements (Yugabyte - https://www.yugabyte.com/, Cockroach - https://www.cockroachlabs.com/)
    - can be also used, with small refactoring (thanks to SQLalchemy), different SQL engine such MSSQL, MariaDB, etc.

## Architecture

The following diagram describes [docker-compose.entra.yml](./docker-compose.entra.yml).
Other Compose files use different services and may still run a published
legacy frontend image with its integrated OAuth server.

```mermaid
flowchart TD
    Browser["Browser"]
    Fake["entra<br/>fake Easy Entra ID"]
    Bridge["uois_bridge<br/>Identity bridge"]
    Catalog["spa_catalog"]
    Apollo["apollo"]
    UG["gql_ug"]
    Office["gql_office"]
    Granting["gql_granting"]
    Projects["gql_projects"]
    DB[("postgres_gql")]

    Browser -->|"HTTP :33001"| Fake
    Fake -->|"Authenticated request<br/>x-ms-client-principal"| Bridge
    Bridge -->|"Catalog and SPA paths"| Catalog
    Bridge -->|"POST /api/gql<br/>internal JWT cookie"| Apollo
    Apollo --> UG
    Apollo --> Office
    Apollo --> Granting
    Apollo --> Projects
    Office -.->|"GQLUG_ENDPOINT_URL"| UG
    Granting -.->|"GQLUG_ENDPOINT_URL"| UG
    Projects -.->|"GQLUG_ENDPOINT_URL"| UG
    UG -.->|"/oauth/publickey and /oauth/userinfo"| Bridge
    UG --> DB
    Office --> DB
    Granting --> DB
    Projects --> DB
```

The browser receives SPA files through the same chain in reverse. The SPA
then sends GraphQL requests to `/api/gql`. The catalog image includes
[`spa_catalog/config.json`](./spa_catalog/config.json) and
[`spa_catalog/htmls`](./spa_catalog/htmls/); rebuild it after changing those
files. The catalog has no database or identity provider of its own.

The Compose file also defines `postgres_credentials`, `pgadmin`, and `valkey`;
they are omitted from the request-flow diagram.

### Two Entra variants

The fake Entra stack exists in two variants that publish the same ports and
can therefore replace each other (and `docker-compose.hk2026.yml`) without
changing client configuration:

| File | Networks | Published ports |
| --- | --- | --- |
| [`docker-compose.entra.yml`](./docker-compose.entra.yml) | default project network only | 33001–33006, 5432, 5433, 31122, 31123 |
| [`docker-compose.entra.hardening.yml`](./docker-compose.entra.hardening.yml) | one internal network per service pair | 33001 (entra), 33002 (apollo) |

The plain variant mirrors `docker-compose.hk2026.yml`: every service shares the
default network and all ports are published, so the two stacks are
interchangeable. Use it for development and debugging.

The hardening variant gives each communicating pair its own `internal: true`
network, so a container can only resolve the services it actually talks to.
Only the two browser entry points are published; databases, pgAdmin, Valkey
and the subgraphs stay inside the Compose network. Use it when you want to
demonstrate or test least-privilege networking.

```bash
docker compose -f docker-compose.entra.yml up -d
docker compose -f docker-compose.entra.hardening.yml up -d
```

Docker bridge networks are bidirectional, so a pair that must talk to each
other can also initiate a connection in the opposite direction. The hardening
variant therefore reduces reachability, not direction. It also removes the
`5432`, `5433`, `31122` and `31123` host ports; connect to the databases from
inside the network (for example through `pgadmin`, which is reachable only
from the Compose network as well) or temporarily publish them.

### Semester stack with preconfigured pgAdmin

[`docker-compose.ZS202627.yml`](./docker-compose.ZS202627.yml) is the stack for
the 2026/27 winter semester. It uses the `0.12.0` images produced by the bulk
build, keeps the same port layout as the other variants, and adds a pgAdmin
that already knows both databases.

```bash
docker compose -f docker-compose.ZS202627.yml up -d
```

Open <http://localhost:31122> and sign in as `anoyne@anywhere.com` / `example`.
`Servers → UOIS` already contains `postgres_gql` and `postgres_credentials`;
expanding either one connects without asking for a password.

Two files make that work:

| File | Purpose |
| --- | --- |
| [`pgadmin/servers.json`](./pgadmin/servers.json) | server definitions, loaded on every start because `PGADMIN_REPLACE_SERVERS_ON_STARTUP=True` |
| [`pgadmin/pgpass`](./pgadmin/pgpass) | `host:port:database:user:password` lines, referenced by `passfile` in each server's `ConnectionParameters` |

Both files must be UTF-8 **without a BOM**; pgAdmin rejects a BOM with
`Unexpected UTF-8 BOM`. The `pgadmin` service overrides the image entrypoint to
copy `pgpass` into the user's storage directory with mode `600` on every start,
because the upstream entrypoint only does that during the first initialisation
of the volume and a Windows bind mount would otherwise leave it at `777`,
which libpq refuses to read.

## Security

In the fake Entra setup, the browser selects a fake user at `/login` and
receives an opaque session cookie. The fake proxy checks the session and
replaces client-supplied `x-ms-client-principal*` headers with the selected
identity before forwarding the request. Unauthenticated browser requests are
redirected to login; unauthenticated non-GET/HEAD requests receive HTTP 401.

For `POST /api/gql`, the bridge maps the principal to a local user and creates
an internal RS256 JWT. It sends that token to Apollo in the `authorization`
cookie and exposes `/oauth/publickey` and `/oauth/userinfo` for the existing
subgraph authentication contract. The configured user map contains one
explicit mapping; unmapped identities receive a deterministic UUID, which
does not guarantee a matching database user. `/logout` redirects to the fake
provider's `/fake-logout`.

The catalog does not authenticate requests. The bridge trusts the identity
headers supplied by the proxy and must not be exposed to untrusted clients;
the Compose file publishes neither the bridge nor the catalog directly.
However, Apollo, the subgraphs, and database-related ports are published and
can be reached without going through fake Entra. The setup uses HTTP and demo
credentials and is for development only, not production.

## Roles

```gql
query uni{
  me {
    id
    email
  }
  groupPage(where: {name: {_ilike: "Uni%"}}) {
    __typename
    id
    name
    ...RBAC
  }
  roleTypePage(where: {name: {_ilike: "%admi%"}}) {
    id
    name
  }
}

fragment RBAC on BaseGQLModel {
  rbacobjectId
  rbacobject {
    currentUserRoles {
      startdate
      enddate
      valid
      roletype {
        id
        name
      }
    }
  }
}


mutation roleInsert{
  roleInsert(role: {
    userId: "51d101a0-81f1-44ca-8366-6cf51432e8d6",
    groupId: "d75d64a4-bf5f-43c5-9c14-8fda7aff6c09",
    roletypeId: "994ce107-685d-481d-b9a7-f0151cc4d5b3",
    startdate: "2026-01-01T01:01:01"
  }) {
    __typename

  }
}
```

## Frontend applications

As there is strong API (GQL based), frontend can decoupled into simple SPA (Single page application see https://developer.mozilla.org/en-US/docs/Glossary/SPA) htmls.
The catalog uses [`spa_catalog/htmls`](./spa_catalog/htmls/) and
[`spa_catalog/config.json`](./spa_catalog/config.json) to serve applications
and generate the landing page. See the [catalog guide](./spa_catalog/README.md)
for adding applications. In the fake Entra setup, access is guarded by the
proxy in front of the catalog; the catalog itself performs no authentication.

The standalone [SPA catalog](./spa_catalog/) serves the same configuration and
HTML files without an identity provider or database. In
[docker-compose.entra.yml](./docker-compose.entra.yml), fake Entra is the
browser entry point on port 33001; the internal bridge handles `/api/gql` and
forwards catalog requests to the catalog service. The bridge's `LOGOUT_URL`
points to the fake provider's logout endpoint. Neither the bridge nor the
catalog is published directly. Other Compose files use published legacy
frontend images.

Build the two local services with:

```bash
docker compose -f docker-compose.entra.yml build uois_bridge spa_catalog
```

The complete stack still uses demo data and may reinitialize databases;
review its settings before starting it.

It is expected that frontend applications are developed with ReactJS library (see https://react.dev/).
To share forged application segments - components there should be catalog of components (see https://storybook.js.org/).
If the application is a bit more complex there are accomodated conceps of central storage (see https://react-redux.js.org/) working with state functions and immutable state (see https://immerjs.github.io/immer/ and https://redux-toolkit.js.org/).

### Special applications

The deployment structure allows to accomodate applications from foreign sources.
Currently there are two of them.
- GraphiQL, which allows to send queries in raw mode (see https://www.gatsbyjs.com/docs/how-to/querying-data/running-queries-with-graphiql/)
- Voyager, which displays the ERD (Entity relation diagram) for GraphQL endpoint (see https://graphql-kit.com/graphql-voyager/)

## Backend containers

As has been introduced earlier, there are several containerized applications which are GraphQL federation members.
Each of them should provide set of entities and sometimes extend external entities behaviour.
To provide entities itself, there is somep point at which the row in database table is retrieved and server.
To fulfill this, row must be identified. For such identification uuid is used - primary key is uuid (see https://en.wikipedia.org/wiki/Universally_unique_identifier).
Such approach allows to generate primary keys in distributed way which helps in several ways (even in testing phase).
For reading from database the SQLAlchemy library is used. Also to improve concurency, there are asynchronous dataloaders (see https://github.com/syrusakbary/aiodataloader).
Batching can reduce N+1 queries (see https://planetscale.com/blog/what-is-n-1-query-problem-and-how-to-solve-it).
It also allows to use Redis (see https://redis.io/) to improve data throughtput.

To decide which entities and its attributes are allowed to operate on, the strawberry introduced permission classes (see https://strawberry.rocks/docs/guides/permissions).
This is high granularity tool which perfectly fits the needs. 
It is commond that entities have their rbacobject (uuid key) from which is possible to derive who can work with entity or/and its attributes. 

rbacobject can be an user id or group id.
In both casese there are users in roles for the group (rbacobject) and its mastergoups or in groups and its mastergroups where an user (rbacobject) is member.
For a point (entity or/and its attributes) there can be enlisted needed roles (reading and writing rights for queries and mutations).
Where role-based permissions are configured, they can restrict an operation
based on the logged-in user's roles towards the rbacobject.

## Deployment

The repository contains several independent Compose configurations:

- [`docker-compose.yml`](./docker-compose.yml): the original frontend and a
  larger collection of GraphQL services.
- [`docker-compose.hk2026.yml`](./docker-compose.hk2026.yml): the original
  frontend with UG, office, granting, and projects subgraphs.
- [`docker-compose.entra.yml`](./docker-compose.entra.yml): the fake Entra,
  bridge, and standalone catalog setup shown above. Uses the default network
  and publishes the same ports as `docker-compose.hk2026.yml`, so the two
  stacks can replace each other.
- [`docker-compose.entra.hardening.yml`](./docker-compose.entra.hardening.yml):
  the same stack with one internal network per service pair. Publishes only
  the browser entry points (33001, 33002).
- [`docker-compose.entra.online.yml`](./docker-compose.entra.online.yml): the
  same stack built entirely from registry images (`hrbolek/uois_bridge:latest`,
  `hrbolek/spa-catalog:latest`). Publishes the bridge on 33008 so a gql
  subgraph under development can validate the login cookie.

Review the selected file, its demo settings, exposed ports, and database
configuration before starting it. In particular, demo initialization may
recreate data. The fake Entra stack builds `uois_bridge` and `spa_catalog`
locally and uses published images for the other services:

```bash
docker compose -f docker-compose.entra.yml config
docker compose -f docker-compose.entra.yml up --build
```

For the isolated-network variant, substitute the file name:

```bash
docker compose -f docker-compose.entra.hardening.yml up --build
```

The registry-only variant needs no build step:

```bash
docker compose -f docker-compose.entra.online.yml up -d
```

### Developing a subgraph against the stack

The login cookie `authorization` set by the bridge **is** the internal RS256
JWT. A subgraph under development can therefore validate it against the
running stack without any extra identity provider.

`docker-compose.entra.online.yml` publishes the bridge on port 33008 for this
purpose. Start the development container with:

```yaml
environment:
  - JWTPUBLICKEYURL=http://host.docker.internal:33008/oauth/publickey
  - JWTRESOLVEUSERPATHURL=http://host.docker.internal:33008/oauth/userinfo
```

When the subgraph runs directly on the host, use `http://localhost:33008/...`
instead. Send each request with `Cookie: authorization=<jwt>`; the subgraph
verifies the signature locally and fetches `/oauth/userinfo` with
`Authorization: Bearer <access_token>` on first use, exactly like the
subgraphs inside the stack.

Verified behaviour: a cookie obtained from `http://localhost:33001/login`
returns the correct user and roles in a newly started container, and a request
without the cookie fails with `UGWhoAmIExtension: Unauthenticated`.

Use `curl.exe` for host-side tests. PowerShell `Invoke-RestMethod` can split
the ~770-character cookie header and produce a spurious authentication error.

Both variants use the same Compose project name, so stop one before starting
the other. They also share the same host ports, which prevents running them
side by side.

The bridge service was renamed from `frontend` to `uois_bridge`. When updating
an existing Compose project, the old `frontend` container may remain as an
orphan; review it before removing it.

The browser entry point is `http://localhost:33001/`. The stack does not
configure durable named volumes for its PostgreSQL databases; plan persistence
explicitly before using data that must survive container replacement.

### Publishing repository images

The [image publishing workflow](./.github/workflows/entraversion.yml) builds
the UOIS bridge and SPA catalog from this repository and
pushes each image to Docker Hub and GHCR. It runs on pushes to `latest`, version
tags matching `v*.*.*`, published GitHub releases, or manual dispatch. A tag
push followed by a release can run the workflow twice; runs for the same ref
are serialized.

Configure the repository secrets `DOCKER_USERNAME` and `DOCKER_PASSWORD` for
Docker Hub. GHCR uses `GITHUB_TOKEN` with package write permission; existing
packages must grant this repository access. Published packages must be public
or deployment must authenticate to the relevant registry.

The image names are `<Docker Hub username>/uois_bridge` and `spa-catalog`,
and `ghcr.io/<repository owner>/uois_bridge` and `spa-catalog`. The legacy
`frontend` image is no longer built here; existing published images are
unaffected. The bridge image was renamed from `frontend-entra`;
existing deployments using that name must be updated after the new image is
published. For example, tag `v1.2.3` publishes `v1.2.3` using Python
3.13 on bookworm and `v1.2.3-py3.12-bookworm`, `v1.2.3-py3.13-bookworm`,
`v1.2.3-py3.14-bookworm` and `v1.2.3-py3.14-trixie` for the individual
variants. Each variant is also tagged with the full source commit SHA.
The `latest` branch updates `latest` and its Python-specific variants.
Manual runs use the selected ref name, replacing `/` with `-`.

Each image is built once, checked for its Python version and application import,
then pushed to both registries. Jobs publish independently, so a failed run can
leave only some images or registries updated. Tags can be moved and dependencies
are not locked; use the resulting image digests for reproducible deployments.
The workflow does not provide an end-to-end deployment test.

### Bulk subgraph build

The [bulk build workflow](./.github/workflows/docker-publish-all.yml) clones the
`gql_*` repositories and builds all of them in one run. It publishes to Docker
Hub only.

GHCR is intentionally omitted. A GHCR package belongs to the repository that
published it first, and `GITHUB_TOKEN` from `_uois` cannot write to packages
owned by other repositories — the push fails with
`denied: permission_denied: write_package`. Each `gql_*` repository has its own
`docker-publish.yml` that publishes to its own GHCR package, so the bulk build
does not need to duplicate that.

Run it from **Actions → Build and Publish UOIS GQL Docker Images** with the
version tag (for example `0.12.0`), the seed file, and the target platforms.
The matrix covers 9 repositories × 4 Python variants.

### Image builds

All published images are multi-architecture (`linux/amd64` and `linux/arm64`)
and built for Python 3.12, 3.13 and 3.14. The default tag uses Python 3.13 on
bookworm; the other variants carry a `-py<version>-<suite>` suffix.

The Dockerfiles use a multi-stage build so the runtime image contains no
compiler toolchain:

| Image | Before | After | Main change |
| --- | --- | --- | --- |
| `gql_ug` | 1.09 GB | 541 MB | data files excluded, venv, no curl |
| `gql_granting` | 1.16 GB | 535 MB | same |
| `gql_office` | 971 MB | 543 MB | same |
| `gql_projects` | 883 MB | 536 MB | same |
| `apollo_federation` | 377 MB | 335 MB | `--omit=dev`, no pm2, no `chown -R` |
| `uois_bridge` | 287 MB | 286 MB | multi-stage, no toolchain |
| `spa-catalog` | 242 MB | 247 MB | healthcheck added |

The subgraph images no longer contain `systemdata*.json` (150–200 MB). Only
`systemdata.min.json` (30 kB, type lists) is copied as `/app/systemdata.json`,
so a container starts even without a mounted volume. The full demo data is
mounted by Compose as before.

`strawberry-graphql` and `graphql-core` are pinned in the subgraph
`requirements.txt`. Without the pin, a fresh build resolves a newer Strawberry
whose `SchemaExtension` API is incompatible with `uoishelpers`, and the
subgraph fails at startup with
`UGWhoAmIExtension.__init__() missing 1 required positional argument`.

Healthchecks use Python instead of `curl`, which removes a 24 MB layer from
each subgraph image.

### Locust smoke and load testing

The fake user `john.newbie@world.com` maps to local user
`51d101a0-81f1-44ca-8366-6cf51432e8d6`. In the HK2026 seed this user has
the `administrator` role for the university. Select **John Newbie** at
`http://localhost:33001/login`; fake login does not require a password.
The fake user's Entra role claims are separate from the local database roles.

The standalone [Locust Compose file](./locust/docker-compose.locust.yml)
starts its own fake Entra, bridge, SPA catalog, Apollo, GraphQL subgraphs,
PostgreSQL databases, pgAdmin, Valkey and Locust. It runs
[locustfile.py](./locust/locustfile.py) against its own fake Entra entry point.
It checks anonymous redirection, fake login, the catalog and SPA stylesheet,
the logged-in user and university administrator role, and read-only GraphQL
queries against UG, office, granting and projects. It does not create or
modify application data. GraphQL errors and missing demo data count as failures.

The Compose project `uois-locust` has its own network and PostgreSQL volumes;
it does not use or modify databases in the main stack. Demo initialization may
recreate data in its own databases, so do not use them for valuable data.
It can run alongside the main stack. Build and start it, then run one virtual
user for a headless smoke test:

```powershell
docker compose -f .\locust\docker-compose.locust.yml up -d --build
docker compose -f .\locust\docker-compose.locust.yml run --rm locust --headless -u 1 -r 1 -t 60s --stop-timeout 35
```

The command exits nonzero on request failures or if the run finishes before
all checks have executed. Inspect the automatically allocated localhost ports:

```powershell
docker compose -f .\locust\docker-compose.locust.yml port locust 8089
docker compose -f .\locust\docker-compose.locust.yml port entra 8000
docker compose -f .\locust\docker-compose.locust.yml port pgadmin 80
```

Open the reported Locust or fake Entra `127.0.0.1` address in a browser.
Docker assigns free host ports; PostgreSQL, Apollo, subgraphs and Valkey are
accessible only inside the Compose network. In Locust, the target URL is the
internal `http://entra:8000`. pgAdmin can connect to `postgres_gql` or
`postgres_credentials` on port 5432, using database `data`, user `postgres`,
and password `example`.

Stop only this stack with `docker compose -f .\locust\docker-compose.locust.yml down`.
Its PostgreSQL volumes remain for the next run. To remove those disposable
volumes too, use `docker compose -f .\locust\docker-compose.locust.yml down -v`.
Do not override the project name with the main stack's project name.

Use only a disposable demo database, and choose user counts carefully.

## Monitoring

Containers emit logs to their configured output. The syslog configuration
below is an example, not a configuration enabled by the Compose files.

syslog-ng usually listen at UDP port 514.
Python applications 
```python
import logging
import logging.handlers
import socket
logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s.%(msecs)03d\t%(levelname)s:\t%(message)s', 
    datefmt='%Y-%m-%dT%I:%M:%S')
my_logger = logging.getLogger()
my_logger.setLevel(logging.INFO)
handler = logging.handlers.SysLogHandler(address=('host.docker.internal', 514), socktype=socket.SOCK_DGRAM)
my_logger.addHandler(handler)
```

Prometheus can be used with Grafana (see https://grafana.com/).

The proper stack could be (begin of file is missing)

```yaml
  prometheus:
    image: prom/prometheus
    restart: always
    volumes:
      - ./prometheus:/etc/prometheus/
      # - prometheus_data:/prometheus
    command:
      - '--config.file=/etc/prometheus/prometheus.yml'
      - '--storage.tsdb.path=/prometheus'
      - '--web.console.libraries=/usr/share/prometheus/console_libraries'
      - '--web.console.templates=/usr/share/prometheus/consoles'
    ports:
      - 9090:9090
    # links:
    #   - cadvisor:cadvisor
    #   - alertmanager:alertmanager
    # depends_on:
    #   - cadvisor

  grafana:
    image: grafana/grafana
    user: '472'
    restart: always
    environment:
      GF_INSTALL_PLUGINS: 'grafana-clock-panel,grafana-simple-json-datasource'
    # volumes:
    #   - grafana_data:/var/lib/grafana
    #   - ./grafana/provisioning/:/etc/grafana/provisioning/
    # env_file:
    #   - ./grafana/config.monitoring
    ports:
      - 8300:3000
    depends_on:
      - prometheus
```

And content of `/etc/prometheus/prometheus.yml` is

```yaml
global:
  scrape_interval:     15s # By default, scrape targets every 15 seconds.

  # Attach these labels to any time series or alerts when communicating with
  # external systems (federation, remote storage, Alertmanager).
  external_labels:
    monitor: 'codelab-monitor'

# A scrape configuration containing exactly one endpoint to scrape:
# Here it's Prometheus itself.
scrape_configs:
  # The job name is added as a label `job=<job_name>` to any timeseries scraped from this config.
  - job_name: 'prometheus'

    # Override the global default and scrape targets from this job every 5 seconds.
    scrape_interval: 5s

    static_configs:
      - targets: ['localhost:9090']

  - job_name: 'uois'

    # Override the global default and scrape targets from this job every 5 seconds.
    scrape_interval: 5s

    static_configs:
      - targets: ['frontend:8000']
      # - metrics_path: ['/prometheus']
```

## Who participated on this project

| Person | Role  | Project Job              | Period          |
|:------:|:-----:|:------------------------:|:---------------:|
| AS     |Teacher|                          | 2022/9 - 2023/2 |
| AS     |Teacher| gql_ug                   | 2022/9 - 2023/2 |
| AS     |Teacher| gql_workflows            | 2022/9 - 2023/2 |
| AS     |Teacher| gql_externalids          | 2022/9 - 2023/2 |
| S+V    |Student| gql_facilities           | 2022/9 - 2023/2 |
| B+Z    |Student| gql_events               | 2022/9 - 2023/2 |
| R+M    |Student| gql_attendance           | 2022/9 - 2023/2 |
| D+V    |Student| gql_granting             | 2022/9 - 2023/2 |
| K+C    |Student| gql_thesis               | 2022/9 - 2023/2 |
| N+N    |Student| gql_lessons              | 2022/9 - 2023/2 |
| D+N    |Student| gql_forms                | 2022/9 - 2023/2 |
| P+B    |Student| gql_publications         | 2022/9 - 2023/2 |
| H+L    |Student| gql_personalities        | 2022/9 - 2023/2 |
| Ch+H   |Student| gql_projects             | 2022/9 - 2023/2 |
| R+S    |Student| gql_surveys              | 2022/9 - 2023/2 |
|        |       |                          |                 |
| AS     |Teacher|                          | 2023/3 - 2023/6 |
| AS     |Teacher| frontend                 | 2023/3 - 2023/6 |
| AS     |Teacher| gql_preferences          | 2023/3 - 2023/6 |
|        |       | frontend - lessons       | 2023/3 - 2023/6 |
|        |       | frontend - users+groups  | 2023/3 - 2023/6 |
|        |       | frontend - facilities    | 2023/3 - 2023/6 |
|        |       | frontend - projects      | 2023/3 - 2023/6 |
|        |       | frontend - publications  | 2023/3 - 2023/6 |
|        |       | frontend - presences     | 2023/3 - 2023/6 |
|        |       | frontend - events        | 2023/3 - 2023/6 |
|        |       | frontend - surveys       | 2023/3 - 2023/6 |
|        |       | frontend - workflow      | 2023/3 - 2023/6 |
|        |       | frontend - authorizations| 2023/3 - 2023/6 |
|        |       |                          |                 |
| AS     |Teacher|                          | 2023/9 - 2024/1 |
| AS     |Teacher| frontend                 | 2023/9 - 2024/1 |
| AS     |Teacher| gql_forms                | 2023/9 - 2024/1 |
|        |       | gql_events               | 2023/9 - 2024/1 |
|        |       | gql_externalids          | 2023/9 - 2024/1 |
|        |       | gql_facilities           | 2023/9 - 2024/1 |
|        |       | gql_granting             | 2023/9 - 2024/1 |
|        |       | gql_publications         | 2023/9 - 2024/1 |
|        |       | gql_lessons              | 2023/9 - 2024/1 |
|        |       | gql_preferences          | 2023/9 - 2024/1 |
|        |       | gql_projects             | 2023/9 - 2024/1 |
|        |       | gql_surveys              | 2023/9 - 2024/1 |
|        |       | gql_ug                   | 2023/9 - 2024/1 |
|        |       | gql_workflow             | 2023/9 - 2024/1 |
|        |       | gql_presences            | 2023/9 - 2024/1 |
|        |       | sql performace measuring | 2023/9 - 2024/1 |

### Student repositories

Public availability was checked on 2026-11-30 without GitHub authentication.
The result is a snapshot and does not assess repository contents.


## Current Notes
The Compose configurations bind-mount system data files from the host.
Review demo initialization settings before running them.

There is problem with sessions and persistence of SQLAlchemy memory objects which has been solved with introduction of derived class.
This class open a session, store it and allow to access it trought context

A healthcheck has been added to docker-compose. It is based on QGL endpoint. The query retrieves list of entities.
Unfortunatelly unhealthy containers are not restarted.

The federation uses resolve_reference class method to instantiate a class.
This must be solved in federation member which is responsible for the type (class) but also in federation member which extends this type
Both methods are implemented by different way.

Apollo queries its configured subgraphs for their schemas to compose a
supergraph. Subgraphs need to be ready to serve those requests; plain
`depends_on` does not wait for service health.

During initialization is possible to store type lists (as is used) which acts as a system data.

gql_ug provides data structures for users, groups, their relations and types.
There are also roles which allow to define a member which plays a special role in a group.

gql_externalids is probably the simplest federation member.
It allows to link external ids, from other information systems to internal ids.
A user can have several ids. In IS this can be used for visualisation of link to other IS.
This federation member extends users and groups.

gql_workflow manages a statefull machine on processed data structures.

gql_empty is template for a federation member.
It allows to quite fast implement a new federation member.
It is expected that this order is followed:

1. DBDefinitions.py contains a db models (based on SQLAlchemy).

2. GraphResolvers.py contains a functions for mapping a set of parameters into a DB based result.
There is a library (out of Pypi) which has a set of functions creating a standard resolvers.

3. GraphTypeDefinitions.py contains a GraphQL models (based on Strawberry).
Resolvers should be taken from step 2.

4. DBFeeder.py contains a scripts for DB initializations

5. Add the service and its URL to the selected Compose file's Apollo `SERVICES`
configuration.

## Lessons learned
## Naming convention
Names should be composed according given naming convention.
DB table names should be in plural.
Foreign keys should be in singular followed by undescore and id (aka user_id).
Both table name and attribute name should not have capitalized letters otherwise there may be conficts in some db servers.
SQLAlchemy models should be in singular followed by Model (aka UserModel).
GraphQL models should be in singulart form folowed by GQLModel (aka UserGQLModel).

### Hybrid development
There are groups of tasks which can be developen and run isolated.
The first is development of db structure and sqlalchemy models.
The second is development of resolvers and retrieving data from database
The third is development of qraphQL models outside of federation.

All those steps can be done in Jupyter which can help in most cases. To prepare this a user should be familiar with commands:

`docker run -d --restart unless-stopped --name jupyterdevelop -p 8888:8888 -p 8999:9992 -v "C:\FULLPATH\TO\dirwithipnb\files":/home/jovyan/work jupyter/scipy-notebook`

The new container will be named "jupyterdevelop".

As the container will be out of docker stack, it must be connected to other containers (especially with postgres). To configure this, use the next command
see (https://docs.docker.com/engine/reference/commandline/network_connect/)

`docker network connect --alias jupyter uois_default jupyterdevelop`

The container will be joined with network "uois_default" which is default network name for this project. Also the container will be available inside this network with host name "jupyter". Such connection allows to use same connection strings in jupyter environment as in the project.

### DB
In asynchronous environment it should be used context managers creating sessions. If single session is created for call errors could occur.
This is not deterministic behaviour. The problem appears more often if query trought multiple federation members is asked.

As this project aim for distributed usage (API and  web UI), some concurency editing could happen. This must be detected.
Timestamp as an attribute can play this role. For this project has been chosen

`lastchange = Column(DateTime, server_default=sqlalchemy.sql.func.now())`

Use of UUID as primary key can help in many cases, especially when importing data. Unfortunately this is not supported by many DB systems.

The following commands delete the entire `public` schema and its contents.
Use them only against a disposable database:

```sql
DROP SCHEMA public CASCADE;
CREATE SCHEMA public;
GRANT ALL ON SCHEMA public TO postgres;
GRANT ALL ON SCHEMA public TO public;
```


### Strawberry / GraphQL
Federation reference resolution and dataloaders can affect response time.
Measure query behavior and consider batching where appropriate.

Top on this, creation of Dataloaders working with Redis would make a miracle regarding the server response time.

It is usefull to create a file per entity. This file should contain also mutations and other specific resolvers.

## Proper initialization
The order and readiness of database and subgraph initialization matter for
startup; check the selected Compose configuration.

## UI Catalog
Storybook in frontend is used

## Monorepo
Frontend code is organized under [`apps`](./apps/) and [`packages`](./packages/).
The apps include development applications and Storybook; shared code is under
`packages`.

## Run the catalog locally

Install the catalog's [requirements](./spa_catalog/requirements.txt), then run:

```bash
uvicorn spa_catalog.main:app --port 8000
```
