import logging

from locust import HttpUser, between, events, task
from locust.exception import StopUser


FAKE_USER = "john.newbie@world.com"
LOCAL_USER_ID = "51d101a0-81f1-44ca-8366-6cf51432e8d6"
ADMIN_ROLE_TYPE_ID = "ced46aa4-3217-4fc1-b79d-f6be7d21c6b6"
UNIVERSITY_ID = "d75d64a4-bf5f-43c5-9c14-8fda7aff6c09"

IDENTITY_QUERY = """
query SmokeIdentity($userId: UUID!) {
  me { id }
  roleByUser(userId: $userId) {
    groupId
    valid
    roletype { id }
  }
}
"""

SUBGRAPH_QUERIES = (
    ("office", "query SmokeOffice { eventPage(limit: 1) { id } }", "eventPage"),
    ("granting", "query SmokeGranting { programPage(limit: 1) { id } }", "programPage"),
    ("projects", "query SmokeProjects { projectPage(limit: 1) { id } }", "projectPage"),
)

REQUIRED_REQUESTS = (
    ("auth: anonymous redirect", "GET"),
    ("auth: fake login", "POST"),
    ("catalog: index", "GET"),
    ("catalog: SPA", "GET"),
    ("catalog: CSS", "GET"),
    ("graphql: identity", "POST"),
    ("graphql: office", "POST"),
    ("graphql: granting", "POST"),
    ("graphql: projects", "POST"),
)


@events.quitting.add_listener
def require_complete_smoke(environment, **kwargs):
    if not environment.parsed_options.headless:
        return
    missing = [
        name for name, method in REQUIRED_REQUESTS
        if environment.stats.get(name, method).num_requests == 0
    ]
    if missing:
        logging.error("Smoke test did not complete: %s", ", ".join(missing))
        environment.process_exit_code = 1


class StackUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self):
        redirected = True
        with self.client.get(
            "/index", name="auth: anonymous redirect", allow_redirects=False,
            catch_response=True, timeout=30,
        ) as response:
            location = response.headers.get("location", "")
            if response.status_code not in (302, 303, 307) or not location.startswith("/login"):
                response.failure("Anonymous catalog request was not redirected to login")
                redirected = False
        if not redirected:
            raise StopUser()

        authenticated = True
        with self.client.post(
            "/login", data={"user": FAKE_USER, "next": "/"},
            name="auth: fake login", allow_redirects=False,
            catch_response=True, timeout=30,
        ) as response:
            if response.status_code != 303 or not self.client.cookies.get("fake_easy_entra_user"):
                response.failure("Fake login did not establish a session")
                authenticated = False
        if not authenticated:
            raise StopUser()

    def check_html(self, path, name, expected):
        with self.client.get(
            path, name=name, allow_redirects=False, catch_response=True, timeout=30,
        ) as response:
            if response.status_code != 200 or expected not in response.text:
                response.failure(f"Expected {name} content, got HTTP {response.status_code}")

    def check_graphql(self, name, query, field, variables=None):
        with self.client.post(
            "/api/gql", json={"query": query, "variables": variables or {}},
            name=f"graphql: {name}", allow_redirects=False,
            catch_response=True, timeout=30,
        ) as response:
            if response.status_code != 200:
                response.failure(f"GraphQL returned HTTP {response.status_code}")
                return
            try:
                payload = response.json()
            except ValueError:
                response.failure("GraphQL response is not JSON")
                return
            if not isinstance(payload, dict):
                response.failure("GraphQL response is not an object")
                return
            errors = payload.get("errors")
            if errors:
                messages = [str(error.get("message", error)) if isinstance(error, dict) else str(error) for error in errors]
                response.failure(f"GraphQL errors: {'; '.join(messages)}")
                return
            data = payload.get("data")
            if not isinstance(data, dict) or field not in data:
                response.failure(f"GraphQL response is missing {field}")
                return
            if name == "identity":
                roles = data.get("roleByUser")
                me = data.get("me")
                if not isinstance(me, dict) or me.get("id") != LOCAL_USER_ID:
                    response.failure("GraphQL returned the wrong authenticated user")
                elif not isinstance(roles, list) or not any(
                    isinstance(role, dict)
                    and role.get("groupId") == UNIVERSITY_ID
                    and role.get("valid") is True
                    and isinstance(role.get("roletype"), dict)
                    and role["roletype"].get("id") == ADMIN_ROLE_TYPE_ID
                    for role in roles
                ):
                    response.failure("University administrator role is missing")
            elif not isinstance(data[field], list) or not data[field]:
                response.failure(f"{field} did not return demo data")

    def check_css(self):
        with self.client.get(
            "/generic/app_dynamic.css", name="catalog: CSS",
            allow_redirects=False, catch_response=True, timeout=30,
        ) as response:
            if (
                response.status_code != 200
                or not response.content
                or "text/css" not in response.headers.get("content-type", "")
            ):
                response.failure("The SPA stylesheet was not served")

    @task
    def smoke(self):
        self.check_html("/index", "catalog: index", "Laboratory IS")
        self.check_html("/ug/", "catalog: SPA", "/generic/es/StandaloneEntry.js")
        self.check_css()
        self.check_graphql("identity", IDENTITY_QUERY, "me", {"userId": LOCAL_USER_ID})
        for name, query, field in SUBGRAPH_QUERIES:
            self.check_graphql(name, query, field)
