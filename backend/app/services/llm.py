"""Calls an AI provider with the user's own key. The key is used for the request and never stored or logged."""

import logging
from contextvars import ContextVar
from urllib.parse import quote

import httpx
from fastapi import HTTPException

from app.core.settings import settings
from app.schemas.meeting import LlmAccount, LlmChoice

logger = logging.getLogger(__name__)

# A fixed list, so that nobody can make the server call an address of their choice.
BASE_URLS = {
    'gemini': 'https://generativelanguage.googleapis.com/v1beta',
    'openai': 'https://api.openai.com/v1',
    'deepseek': 'https://api.deepseek.com',
    'openrouter': 'https://openrouter.ai/api/v1',
}

_key: ContextVar[str] = ContextVar('llm_key', default='')


def redact_key(text: str) -> str:
    # Google repeats the key in some errors, e.g. "Consumer 'api_key:...' has been suspended".
    key = _key.get()
    return text.replace(key, '[redacted]') if key else text


class RedactKeyFilter(logging.Filter):
    # Replies are logged as previews and inside validation errors, so redact every line in one place.
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = redact_key(message)
        if redacted != message:
            record.msg, record.args = redacted, None
        return True


logger.addFilter(RedactKeyFilter())


async def _request(account: LlmAccount, method: str, path: str, body: dict | None = None) -> dict:
    provider = account.provider
    key = account.api_key.get_secret_value().strip()
    # httpcore logs an illegal header value in full at DEBUG.
    if not (key and key.isascii() and key.isprintable()):
        raise HTTPException(status_code=400, detail='The API key contains invalid characters')
    _key.set(key)
    headers = {'x-goog-api-key': key} if provider == 'gemini' else {'Authorization': f'Bearer {key}'}

    try:
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.request(method, BASE_URLS[provider] + path, headers=headers, json=body)
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail=f'{provider}: request timeout')
    except httpx.RequestError as exc:
        # The message can quote the request headers, so only the error type is reported.
        logger.error('[LLM] %s: %s', provider, type(exc).__name__)
        raise HTTPException(status_code=502, detail=f'{provider}: request failed') from None

    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict):
        data = {}
    error = data.get('error')
    if response.status_code != 200 or error:
        logger.warning('[LLM] %s: HTTP %s', provider, response.status_code)
        message = error.get('message') if isinstance(error, dict) else error
        # Always 502: a 401 of the provider must not look like an expired Verba session.
        raise HTTPException(
            status_code=502,
            detail=f'{provider}: {redact_key(str(message or f"HTTP {response.status_code}"))[:300]}',
        )
    return data


async def list_models(account: LlmAccount) -> list[str]:
    if account.provider == 'gemini':
        data = await _request(account, 'GET', '/models?pageSize=1000')
        names = [
            model['name'].removeprefix('models/')
            for model in data.get('models', [])
            if 'generateContent' in model.get('supportedGenerationMethods', [])
        ]
    else:
        data = await _request(account, 'GET', '/models')
        names = [model['id'] for model in data.get('data', [])]
    return sorted(names)


async def complete_json(choice: LlmChoice, prompt: str, attempt: int = 1) -> tuple[str, bool]:
    """The reply, and whether it was cut short. A second attempt allows Gemini a longer one."""
    if choice.provider == 'gemini':
        max_output_tokens = settings.gemini_summary_max_output_tokens
        if attempt > 1:
            max_output_tokens = max(max_output_tokens * 2, 8192)
        data = await _request(
            choice,
            'POST',
            f'/models/{quote(choice.model, safe="")}:generateContent',
            {
                'contents': [{'parts': [{'text': prompt}]}],
                'generationConfig': {
                    'temperature': 0.1,
                    'maxOutputTokens': max_output_tokens,
                    'responseMimeType': 'application/json',
                },
            },
        )
        candidate = (data.get('candidates') or [{}])[0]
        parts = (candidate.get('content') or {}).get('parts') or [{}]
        content, finish_reason = parts[0].get('text'), candidate.get('finishReason')
    else:
        # No temperature or token limit: the newer OpenAI models refuse them.
        data = await _request(
            choice,
            'POST',
            '/chat/completions',
            {
                'model': choice.model,
                'messages': [{'role': 'user', 'content': prompt}],
                'response_format': {'type': 'json_object'},
            },
        )
        answer = (data.get('choices') or [{}])[0]
        content, finish_reason = (answer.get('message') or {}).get('content'), answer.get('finish_reason')

    if not content or not content.strip():
        raise HTTPException(status_code=502, detail=f'{choice.provider}: empty reply')
    return content.strip(), finish_reason in ('MAX_TOKENS', 'length')
