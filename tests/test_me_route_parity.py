import pytest
from fastapi.routing import APIRoute

from api.main import create_app

ROUTES = {(route.path, method): route for route in create_app().routes if isinstance(route, APIRoute) for method in route.methods}

V1_AND_OLD = [
    (("/api/v1/me", "GET"), ("/api/users/{user_id}", "GET")),
    (("/api/v1/me", "PATCH"), ("/api/users/{user_id}", "PATCH")),
    (("/api/v1/me/tees", "GET"), ("/api/users/{user_id}/tees", "GET")),
    (("/api/v1/me/tees", "POST"), ("/api/users/{user_id}/tees", "POST")),
    (("/api/v1/me/tees/{tee_id}", "PATCH"), ("/api/users/{user_id}/tees/{tee_id}", "PUT")),
    (("/api/v1/me/tees/{tee_id}", "DELETE"), ("/api/users/{user_id}/tees/{tee_id}", "DELETE")),
]


@pytest.mark.parametrize(("v1", "old"), V1_AND_OLD, ids=[" ".join(reversed(v1)) for v1, _ in V1_AND_OLD])
def test_v1_routes_keep_the_old_routes_side_effects(v1, old):
    def side_effects(route: APIRoute) -> set:
        return {dependency.dependency for dependency in route.dependencies}

    assert side_effects(ROUTES[v1]) == side_effects(ROUTES[old])
