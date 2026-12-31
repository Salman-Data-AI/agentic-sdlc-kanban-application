import os
from typing import Literal, TypedDict

import httpx
from pydantic import BaseModel, Field, ValidationError

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "recursive/flint-v1.1:free"


class OpenRouterMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class FunctionCall(BaseModel):
    name: str
    arguments: str


class ToolCall(BaseModel):
    type: Literal["function"]
    function: FunctionCall


class AssistantMessage(BaseModel):
    content: str | None = None
    tool_calls: list[ToolCall] | None = Field(default=None, max_length=20)

    @property
    def action_names(self) -> list[str]:
        return [call.function.name for call in self.tool_calls or []]


class OpenRouterError(Exception):
    pass


class OpenRouterConfigurationError(OpenRouterError):
    pass


class OpenRouterTimeoutError(OpenRouterError):
    pass


class OpenRouterProviderError(OpenRouterError):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


async def complete_text(
    prompt: str,
    *,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    message = await complete_chat(
        [{"role": "user", "content": prompt}],
        api_key=api_key,
        transport=transport,
    )
    if not message.content or message.tool_calls:
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    return message.content


async def complete_chat(
    messages: list[OpenRouterMessage],
    *,
    tools: list[dict[str, object]] | None = None,
    max_tokens: int = 512,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AssistantMessage:
    key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise OpenRouterConfigurationError(
            "OPENROUTER_API_KEY is not configured"
        )

    request_body: dict[str, object] = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "provider": {
            "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        },
        "max_tokens": max_tokens,
    }
    if tools:
        request_body["tools"] = tools

    try:
        async with httpx.AsyncClient(
            timeout=30.0,
            transport=transport,
        ) as client:
            response = await client.post(
                OPENROUTER_API_URL,
                headers={"Authorization": f"Bearer {key}"},
                json=request_body,
            )
    except httpx.TimeoutException as error:
        raise OpenRouterTimeoutError("OpenRouter request timed out") from error
    except httpx.HTTPError as error:
        raise OpenRouterProviderError(
            f"OpenRouter transport failed ({type(error).__name__})"
        ) from error

    if not response.is_success:
        raise OpenRouterProviderError(
            f"OpenRouter returned HTTP {response.status_code}",
            status_code=response.status_code,
        )

    try:
        data: object = response.json()
    except ValueError as error:
        raise OpenRouterProviderError(
            "OpenRouter returned an invalid response"
        ) from error

    if not isinstance(data, dict):
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    choice = choices[0]
    if not isinstance(choice, dict):
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    if choice.get("finish_reason") == "length":
        raise OpenRouterProviderError(
            "OpenRouter response was truncated at the token limit"
        )
    if choice.get("finish_reason") not in ("stop", "tool_calls"):
        raise OpenRouterProviderError("OpenRouter returned an incomplete response")
    try:
        message = AssistantMessage.model_validate(choice.get("message"))
    except ValidationError as error:
        raise OpenRouterProviderError("OpenRouter returned an invalid response") from error
    if not message.tool_calls and (
        choice["finish_reason"] == "tool_calls" or not (message.content or "").strip()
    ):
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    return message
