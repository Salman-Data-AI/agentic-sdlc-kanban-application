import os
from typing import Literal, TypedDict

import httpx

OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "openai/gpt-oss-120b"


class OpenRouterMessage(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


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
    return await complete_chat(
        [{"role": "user", "content": prompt}],
        api_key=api_key,
        transport=transport,
    )


async def complete_chat(
    messages: list[OpenRouterMessage],
    *,
    response_format: dict[str, object] | None = None,
    max_tokens: int = 512,
    api_key: str | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> str:
    key = api_key or os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise OpenRouterConfigurationError(
            "OPENROUTER_API_KEY is not configured"
        )

    request_body: dict[str, object] = {
        "model": OPENROUTER_MODEL,
        "messages": messages,
        "reasoning": {"effort": "low"},
        "max_tokens": max_tokens,
    }
    if response_format is not None:
        request_body["response_format"] = response_format
        request_body["provider"] = {"require_parameters": True}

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
    message = choice.get("message")
    if not isinstance(message, dict):
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    content = message.get("content")
    if not isinstance(content, str):
        if content is None and choice.get("finish_reason") == "length":
            raise OpenRouterProviderError(
                "OpenRouter response was truncated at the token limit"
            )
        raise OpenRouterProviderError("OpenRouter returned an invalid response")
    return content
