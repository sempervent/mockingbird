"""Todoist API v1 provider and deterministic mock."""

from __future__ import annotations

from typing import Any

import httpx

from mockingbird.capabilities.models import CapabilityCategory, DataFreshness, RiskLevel
from mockingbird.config import TodoistConfig
from mockingbird.errors import ProviderError
from mockingbird.integrations.framework import STRING, descriptor, fail, health, now_iso, ok

TODOIST_BASE = "https://api.todoist.com/api/v1"


class MockTodoistClient:
    def __init__(self) -> None:
        self.projects = [{"id": "p1", "name": "Household"}]
        self.tasks = [
            {"id": "t1", "content": "Buy feed", "project_id": "p1", "due": {"date": "2026-12-30"}},
        ]

    async def list_projects(self) -> list[dict[str, Any]]:
        return list(self.projects)

    async def list_tasks(self, project_id: str | None = None) -> list[dict[str, Any]]:
        if project_id:
            return [task for task in self.tasks if task.get("project_id") == project_id]
        return list(self.tasks)

    async def create_task(self, content: str, project_id: str | None = None) -> dict[str, Any]:
        task = {
            "id": f"t{len(self.tasks) + 1}",
            "content": content,
            "project_id": project_id or "p1",
        }
        self.tasks.append(task)
        return task

    async def close_task(self, task_id: str) -> dict[str, Any]:
        self.tasks = [task for task in self.tasks if task["id"] != task_id]
        return {"id": task_id, "closed": True}

    async def update_task(self, task_id: str, **fields: Any) -> dict[str, Any]:
        for task in self.tasks:
            if task["id"] == task_id:
                task.update(fields)
                return task
        raise ProviderError("todoist task not found", provider="todoist")


class TodoistClient:
    def __init__(self, config: TodoistConfig, client: httpx.AsyncClient | None = None) -> None:
        self.config = config
        self._client = client or httpx.AsyncClient(timeout=config.timeout_seconds)
        self._owns_client = client is None

    def _headers(self) -> dict[str, str]:
        if not self.config.token:
            raise ProviderError("todoist token is not configured", provider="todoist")
        return {"Authorization": f"Bearer {self.config.token}"}

    async def list_projects(self) -> list[dict[str, Any]]:
        payload = await self._get("/projects")
        return list(payload.get("results") or payload.get("projects") or [])

    async def list_tasks(self, project_id: str | None = None) -> list[dict[str, Any]]:
        params = {"project_id": project_id} if project_id else None
        payload = await self._get("/tasks", params=params)
        return list(payload.get("results") or [])

    async def filter_tasks(self, query: str) -> list[dict[str, Any]]:
        payload = await self._get("/tasks/filter", params={"query": query})
        return list(payload.get("results") or [])

    async def create_task(self, content: str, project_id: str | None = None) -> dict[str, Any]:
        body: dict[str, Any] = {"content": content}
        if project_id:
            body["project_id"] = project_id
        return await self._post("/tasks", body)

    async def close_task(self, task_id: str) -> dict[str, Any]:
        await self._post(f"/tasks/{task_id}/close", {})
        return {"id": task_id, "closed": True}

    async def update_task(self, task_id: str, **fields: Any) -> dict[str, Any]:
        return await self._post(f"/tasks/{task_id}", fields)

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            response = await self._client.get(
                TODOIST_BASE + path, headers=self._headers(), params=params
            )
        except httpx.HTTPError as exc:
            raise ProviderError(
                "todoist is unreachable", provider="todoist", retryable=True
            ) from exc
        if response.status_code >= 400:
            raise ProviderError(f"todoist HTTP {response.status_code}", provider="todoist")
        payload = response.json()
        if isinstance(payload, list):
            return {"results": payload}
        return payload

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            response = await self._client.post(
                TODOIST_BASE + path, headers=self._headers(), json=body
            )
        except httpx.HTTPError as exc:
            raise ProviderError(
                "todoist is unreachable", provider="todoist", retryable=True
            ) from exc
        if response.status_code >= 400:
            raise ProviderError(f"todoist HTTP {response.status_code}", provider="todoist")
        if not response.content:
            return {}
        return response.json()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()


class TodoistIntegration:
    identifier = "todoist"
    display_name = "Todoist"
    provider_type = "todoist-api-v1"

    def __init__(
        self,
        config: TodoistConfig,
        client: MockTodoistClient | TodoistClient | None = None,
        *,
        demo_mode: bool = False,
    ) -> None:
        self.config = config
        self.demo_mode = demo_mode
        if client is not None:
            self.client = client
        elif config.enabled and config.token:
            self.client = TodoistClient(config)
        elif demo_mode:
            self.client = MockTodoistClient()
        else:
            self.client = None
        self.mock = isinstance(self.client, MockTodoistClient)
        self.last_success_at: str | None = None

    def configuration_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "enabled": {"type": "boolean"},
                "token_file": {"type": "string"},
                "project_map": {"type": "object"},
            },
        }

    def capabilities(self) -> list:
        return [
            descriptor(
                "todoist.projects",
                self.identifier,
                "List Todoist projects",
                CapabilityCategory.READ,
            ),
            descriptor(
                "todoist.tasks",
                self.identifier,
                "List Todoist tasks",
                CapabilityCategory.READ,
                properties={"project": STRING, "due": STRING},
            ),
            descriptor(
                "todoist.create",
                self.identifier,
                "Create Todoist task",
                CapabilityCategory.CREATE,
                risk=RiskLevel.ROUTINE,
                properties={"content": STRING, "project": STRING},
                required=["content"],
                permission="todoist.write",
                idempotent=False,
            ),
            descriptor(
                "todoist.complete",
                self.identifier,
                "Complete Todoist task",
                CapabilityCategory.COMPLETE,
                risk=RiskLevel.ROUTINE,
                properties={"task_id": STRING},
                required=["task_id"],
                permission="todoist.write",
            ),
            descriptor(
                "todoist.update",
                self.identifier,
                "Update Todoist task",
                CapabilityCategory.UPDATE,
                risk=RiskLevel.ROUTINE,
                properties={"task_id": STRING, "content": STRING, "due_string": STRING},
                required=["task_id"],
                permission="todoist.write",
            ),
        ]

    def widgets(self) -> list[str]:
        return ["household"]

    def cache_policy(self) -> dict[str, Any]:
        return {"ttl_seconds": 120, "timeout_seconds": self.config.timeout_seconds}

    async def health(self):
        if self.client is None:
            return health(
                self.identifier,
                available=False,
                authenticated=False,
                detail="Todoist awaiting operator credentials",
                freshness=DataFreshness.UNAVAILABLE,
            )
        if self.mock:
            return health(
                self.identifier,
                available=True,
                authenticated=False,
                detail="mock Todoist; live credentials are not configured",
                freshness=DataFreshness.SIMULATED,
            )
        try:
            if self.client is None:
                raise ProviderError("todoist token is not configured", provider="todoist")
            await self.client.list_projects()
            self.last_success_at = now_iso()
            return health(
                self.identifier,
                available=True,
                authenticated=True,
                detail="Todoist API v1",
                last_success_at=self.last_success_at,
                freshness=DataFreshness.LIVE,
            )
        except ProviderError as exc:
            return health(
                self.identifier,
                available=False,
                authenticated=False,
                detail=str(exc),
                freshness=DataFreshness.ERROR,
            )

    async def execute(self, capability: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self.client is None:
            return fail(
                "Todoist is awaiting credentials.",
                freshness=DataFreshness.UNAVAILABLE,
                display_view="TASKS",
            )
        client = self.client
        if client is None:
            return fail(
                "Todoist is awaiting credentials.",
                freshness=DataFreshness.UNAVAILABLE,
                display_view="TASKS",
            )
        freshness = DataFreshness.SIMULATED if self.mock else DataFreshness.LIVE
        if capability == "todoist.projects":
            projects = await client.list_projects()
            return ok(
                "Todoist projects retrieved.",
                {"projects": projects},
                display_view="TASKS",
                freshness=freshness,
            )
        if capability == "todoist.tasks":
            project = arguments.get("project")
            project_id = self.config.project_map.get(str(project), project) if project else None
            tasks = await client.list_tasks(str(project_id) if project_id else None)
            if arguments.get("due") and isinstance(client, TodoistClient):
                tasks = await client.filter_tasks(str(arguments["due"]))
            titles = ", ".join(str(task.get("content")) for task in tasks[:8]) or "none"
            prefix = "Simulated Todoist: " if self.mock else ""
            return ok(
                f"{prefix}Tasks: {titles}.",
                {"tasks": tasks},
                display_view="TASKS",
                freshness=freshness,
            )
        if capability == "todoist.create":
            project = arguments.get("project")
            project_id = self.config.project_map.get(str(project), None) if project else None
            task = await client.create_task(str(arguments["content"]), project_id)
            return ok(
                f"Created task {task.get('content')}.",
                task,
                display_view="TASKS",
                freshness=freshness,
            )
        if capability == "todoist.complete":
            result = await client.close_task(str(arguments["task_id"]))
            return ok("Task completed.", result, display_view="TASKS", freshness=freshness)
        if capability == "todoist.update":
            fields = {key: arguments[key] for key in ("content", "due_string") if key in arguments}
            result = await client.update_task(str(arguments["task_id"]), **fields)
            return ok("Task updated.", result, display_view="TASKS", freshness=freshness)
        return fail("Unsupported Todoist capability.")
