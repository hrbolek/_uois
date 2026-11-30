import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

from locust.exception import StopUser

from locustfile import (
    ADMIN_ROLE_TYPE_ID,
    LOCAL_USER_ID,
    UNIVERSITY_ID,
    StackUser,
    require_complete_smoke,
)


def response(status=200, payload=None):
    result = MagicMock()
    result.status_code = status
    result.json.return_value = payload
    result.failure = Mock()
    result.__enter__.return_value = result
    return result


class SmokeChecksTest(unittest.TestCase):
    def test_graphql_errors_are_failures_even_with_http_200(self):
        result = response(payload={"errors": [{"message": "broken resolver"}]})
        user = SimpleNamespace(client=SimpleNamespace(post=Mock(return_value=result)))
        StackUser.check_graphql(user, "office", "query", "eventPage")
        result.failure.assert_called_once_with("GraphQL errors: broken resolver")

    def test_identity_requires_the_university_admin_role(self):
        result = response(payload={"data": {"me": {"id": LOCAL_USER_ID}, "roleByUser": []}})
        user = SimpleNamespace(client=SimpleNamespace(post=Mock(return_value=result)))
        StackUser.check_graphql(user, "identity", "query", "me")
        result.failure.assert_called_once_with("University administrator role is missing")

        result = response(payload={"data": {
            "me": {"id": LOCAL_USER_ID},
            "roleByUser": [{
                "groupId": UNIVERSITY_ID,
                "valid": True,
                "roletype": {"id": ADMIN_ROLE_TYPE_ID},
            }],
        }})
        user.client.post.return_value = result
        StackUser.check_graphql(user, "identity", "query", "me")
        result.failure.assert_not_called()

    def test_failed_login_is_recorded_before_user_stops(self):
        redirect = response(status=303)
        redirect.headers = {"location": "/login?next=/index"}
        login = response(status=200)
        user = SimpleNamespace(client=SimpleNamespace(
            get=Mock(return_value=redirect), post=Mock(return_value=login), cookies={},
        ))
        with self.assertRaises(StopUser):
            StackUser.on_start(user)
        login.failure.assert_called_once_with("Fake login did not establish a session")

    def test_incomplete_headless_run_fails(self):
        environment = SimpleNamespace(
            parsed_options=SimpleNamespace(headless=True),
            stats=SimpleNamespace(get=Mock(return_value=SimpleNamespace(num_requests=0))),
            process_exit_code=None,
        )
        require_complete_smoke(environment)
        self.assertEqual(environment.process_exit_code, 1)


if __name__ == "__main__":
    unittest.main()
