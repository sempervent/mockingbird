"""Structured interaction pipeline from utterance to validated action."""

from __future__ import annotations

from typing import Any

from mockingbird.capabilities.models import ActionRequest
from mockingbird.conversation.authorization import spoken_yes_is_insufficient
from mockingbird.interaction.intents import parse_llm_proposal, resolve_intent
from mockingbird.providers.llm.sanitize import looks_like_tool_proposal, sanitize_spoken_text


class InteractionPipeline:
    def __init__(self, runtime: Any) -> None:
        self.runtime = runtime

    async def handle(
        self,
        text: str,
        *,
        operator_authenticated: bool = False,
        source: str = "voice",
    ) -> dict[str, Any]:
        runtime = self.runtime
        runtime.context.expire_if_needed()
        if looks_like_tool_proposal(text):
            return self._reply("I cannot carry out that request.", ok=False)
        if spoken_yes_is_insufficient(text) and runtime.context.pending_capability:
            descriptor = runtime.registry.capability(runtime.context.pending_capability)
            if descriptor.risk.value == "sensitive":
                return self._reply("Spoken confirmation is not sufficient authorization.", ok=False)
        intent = resolve_intent(
            text, runtime.context, timezone=runtime.settings.notifications.timezone
        )
        if intent is None and runtime.llm is not None:
            intent = await self._llm_intent(text)
        if intent is None:
            return {"handled": False, "spoken": None}
        if intent.spoken_cancel:
            runtime.executor.cancel_pending()
            runtime.context.pending_capability = None
            runtime.context.pending_confirmation = None
            runtime.presentation.home()
            return self._reply("Cancelled.")
        if intent.confirmation:
            return await self._confirm(operator_authenticated=operator_authenticated, source=source)
        if not runtime.registry.has_capability(intent.capability):
            return self._reply("That capability is not available.", ok=False)
        arguments = dict(intent.arguments)
        if intent.capability.startswith("shopping.") and "list" not in arguments:
            arguments["list"] = runtime.context.selected_list
        if intent.capability.startswith("weather.") and "location" not in arguments:
            arguments["location"] = runtime.context.selected_location
        result, receipt = await runtime.executor.execute(
            ActionRequest(
                capability=intent.capability,
                arguments=arguments,
                source=source,
                operator_authenticated=operator_authenticated,
            )
        )
        if result.data.get("pending"):
            runtime.context.pending_capability = intent.capability
            runtime.context.pending_arguments = arguments
            runtime.context.pending_confirmation = str(result.data.get("pending"))
            runtime.context.touch()
            return self._reply(result.spoken, ok=False, receipt=receipt.as_dict(), data=result.data)
        if result.ok:
            self._apply_success(intent.capability, arguments, result)
        spoken = sanitize_spoken_text(result.spoken)
        return self._reply(
            spoken,
            ok=result.ok,
            receipt=receipt.as_dict(),
            data=result.data,
            view=runtime.presentation.state.view,
        )

    async def _confirm(self, *, operator_authenticated: bool, source: str) -> dict[str, Any]:
        runtime = self.runtime
        capability = runtime.context.pending_capability
        if not capability:
            return self._reply("There is nothing to confirm.", ok=False)
        descriptor = runtime.registry.capability(capability)
        if descriptor.risk.value == "sensitive" and not operator_authenticated:
            return self._reply("Spoken confirmation is not sufficient authorization.", ok=False)
        result, receipt = await runtime.executor.execute(
            ActionRequest(
                capability=capability,
                arguments=runtime.context.pending_arguments,
                source=source,
                confirmed=True,
                operator_authenticated=operator_authenticated,
            )
        )
        runtime.context.pending_capability = None
        runtime.context.pending_arguments = {}
        if result.ok:
            self._apply_success(capability, {}, result)
        return self._reply(result.spoken, ok=result.ok, receipt=receipt.as_dict(), data=result.data)

    async def _llm_intent(self, text: str):
        runtime = self.runtime
        capabilities = ", ".join(
            item["identifier"] for item in runtime.registry.list_capabilities()
        )
        prompt = (
            "Propose one JSON object with keys capability and arguments. "
            "Use only these capabilities: "
            f"{capabilities}. "
            "Do not invent endpoints or shell commands. "
            f"User request: {text}"
        )
        try:
            from mockingbird.providers.types import ChatMessage

            result = await runtime.llm.complete([ChatMessage("user", prompt)])
        except Exception:
            return None
        proposal = parse_llm_proposal(result.text)
        if proposal is None:
            return None
        if not runtime.registry.has_capability(proposal.capability):
            return None
        return proposal

    def _apply_success(self, capability: str, arguments: dict[str, Any], result: Any) -> None:
        runtime = self.runtime
        if result.display_view:
            date = arguments.get("date") or result.data.get("date")
            runtime.presentation.show(result.display_view, selected_date=date)
        if capability.startswith("shopping."):
            list_name = arguments.get("list") or runtime.context.selected_list
            runtime.presentation.set_list(str(list_name))
            runtime.context.selected_list = str(list_name)
        if capability.startswith("weather.") and arguments.get("location"):
            runtime.presentation.set_location(str(arguments["location"]))
            runtime.context.selected_location = str(arguments["location"])
        if arguments.get("date"):
            runtime.context.selected_date = str(arguments["date"])
            runtime.presentation.state.selected_date = str(arguments["date"])
        runtime.context.current_view = runtime.presentation.state.view
        runtime.context.touch()

    def _reply(
        self,
        spoken: str,
        *,
        ok: bool = True,
        receipt: dict[str, Any] | None = None,
        data: dict[str, Any] | None = None,
        view: str | None = None,
    ) -> dict[str, Any]:
        return {
            "handled": True,
            "ok": ok,
            "spoken": spoken,
            "receipt": receipt,
            "data": data or {},
            "view": view or self.runtime.presentation.state.view,
            "presentation": self.runtime.presentation.state.as_dict(),
            "context": self.runtime.context.as_dict(),
        }
