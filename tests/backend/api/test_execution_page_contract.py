import unittest
from unittest.mock import patch

from fastapi.routing import APIRoute

from app.backend.api.v1.identity.platform_authorization import (
    PlatformAuthorizationResponse,
)
from app.backend.api.v1.test_execution.runs import (
    query_execution_filter_options,
    query_execution_page,
    refresh_execution_page,
    query_runs_with_executions,
    router,
)
from app.backend.schemas.test_execution.runs import (
    ExecutionFilterOptionsRequest,
    ExecutionPageRequest,
    ExecutionRefreshRequest,
    ExecutionGetResponse,
    RunWithExecutionsQueryRequest,
    RunWithExecutionsResponse,
)


class ExecutionPageRouteContractTests(unittest.TestCase):
    def setUp(self):
        self.routes = {
            route.path: route
            for route in router.routes
            if isinstance(route, APIRoute)
        }

    def test_execution_page_query_routes_are_registered_as_post(self):
        expected_paths = {
            "/runs/{run_id}/execution-filters/query",
            "/runs/{run_id}/executions/query",
            "/runs/{run_id}/executions/refresh",
        }
        missing_paths = expected_paths.difference(self.routes)

        self.assertTrue(
            not missing_paths,
            f"Missing execution-page API routes: {missing_paths}",
        )
        for path in expected_paths:
            with self.subTest(path=path):
                self.assertEqual(self.routes[path].methods, {"POST"})

    def test_existing_full_execution_read_contracts_remain_registered(self):
        self.assertEqual(
            self.routes["/executions/get"].response_model,
            list[ExecutionGetResponse],
        )
        self.assertEqual(
            self.routes["/runs/with-executions/query"].response_model,
            list[RunWithExecutionsResponse],
        )

    def test_existing_full_run_query_uses_the_authenticated_user_id(self):
        request = RunWithExecutionsQueryRequest(
            queries=[],
            offset=0,
            limit=1,
        )
        permission_check = PlatformAuthorizationResponse(
            user_id=73,
            permission_code="TEST_EXECUTION_READ",
            has_permission=True,
        )

        with patch(
            "app.backend.api.v1.test_execution.runs.RunService"
        ) as service_class:
            service_class.return_value.query_with_executions.return_value = []
            response = query_runs_with_executions(
                request=request,
                db=object(),
                permission_check=permission_check,
            )

        self.assertEqual(response, [])
        service_class.return_value.query_with_executions.assert_called_once()
        service_request = (
            service_class.return_value.query_with_executions.call_args.args[0]
        )
        self.assertEqual(service_request.user_id, 73)

    def test_full_run_query_does_not_accept_a_client_user_id(self):
        with self.assertRaises(ValueError):
            RunWithExecutionsQueryRequest.model_validate(
                {
                    "queries": [],
                    "offset": 0,
                    "limit": 1,
                    "user_id": 12,
                }
            )

    def test_execution_page_routes_derive_user_id_from_permission_session(self):
        permission_check = PlatformAuthorizationResponse(
            user_id=73,
            permission_code="TEST_EXECUTION_READ",
            has_permission=True,
        )
        test_cases = (
            (
                "execution_filter_options",
                query_execution_filter_options,
                ExecutionFilterOptionsRequest(),
                "execution_filter_options",
            ),
            (
                "query_execution_page",
                query_execution_page,
                ExecutionPageRequest(),
                "query_execution_page",
            ),
            (
                "refresh_execution_rows",
                refresh_execution_page,
                ExecutionRefreshRequest(revisions={41: 2}),
                "refresh_execution_rows",
            ),
        )

        with patch(
            "app.backend.api.v1.test_execution.runs.RunService"
        ) as service_class:
            for _, route_handler, request, method_name in test_cases:
                service_method = getattr(service_class.return_value, method_name)
                service_method.return_value = object()
                response = route_handler(
                    run_id=42,
                    request=request,
                    db=object(),
                    permission_check=permission_check,
                )

                self.assertEqual(len(response), 1)
                service_request = service_method.call_args.args[0]
                self.assertEqual(service_request.run_id, 42)
                self.assertEqual(service_request.user_id, 73)

    def test_new_execution_page_requests_reject_client_user_ids(self):
        request_models = (
            (ExecutionFilterOptionsRequest, {}),
            (ExecutionPageRequest, {}),
            (ExecutionRefreshRequest, {"revisions": {41: 2}}),
        )

        for model, payload in request_models:
            with self.subTest(model=model.__name__):
                with self.assertRaises(ValueError):
                    model.model_validate({**payload, "user_id": 12})


if __name__ == "__main__":
    unittest.main()
