import asyncio
import json
import logging
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.settings import settings
from app.services import summary_service

FAKE_KEY = 'fake-gemini-key'
SUMMARY = {'summary': 'Chốt kế hoạch', 'decisions': [], 'tasks': [], 'deadlines': []}


def gemini_reply(text, finish_reason='STOP'):
    return httpx.Response(
        200,
        json={'candidates': [{'finishReason': finish_reason, 'content': {'parts': [{'text': text}]}}]},
    )


@pytest.fixture(autouse=True)
def key(monkeypatch, caplog):
    monkeypatch.setenv('GEMINI_API_KEY', FAKE_KEY)
    monkeypatch.delenv('LLM_API_KEY', raising=False)
    caplog.set_level(logging.DEBUG)


@pytest.fixture
def gemini(monkeypatch):
    """Answers each request with the next queued response, or raises it."""
    replies, requests = [], []

    def handler(request):
        requests.append(request)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(summary_service.httpx, 'AsyncClient', client)
    return replies, requests


def summarize():
    return asyncio.run(summary_service.call_gemini_summarize('transcript'))


def max_tokens(request):
    return json.loads(request.content)['generationConfig']['maxOutputTokens']


def test_key_is_sent_in_the_header_only(gemini, caplog):
    replies, requests = gemini
    replies.append(gemini_reply(json.dumps(SUMMARY)))

    assert summarize() == SUMMARY
    assert requests[0].headers['x-goog-api-key'] == FAKE_KEY
    assert FAKE_KEY not in str(requests[0].url)
    assert 'HTTP Request' in caplog.text
    assert FAKE_KEY not in caplog.text


def test_rate_limit_is_reported_without_trying_other_keys(gemini, monkeypatch, caplog):
    monkeypatch.setenv('GEMINI_API_KEY1', 'fake-second-key')
    monkeypatch.setenv('GEMINI_API_KEY2', 'fake-third-key')
    replies, requests = gemini
    replies.append(httpx.Response(429, json={'error': {'status': 'RESOURCE_EXHAUSTED'}}))

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert caught.value.status_code == 502
    assert 'rate limit' in caught.value.detail
    assert [request.headers['x-goog-api-key'] for request in requests] == [FAKE_KEY]


@pytest.mark.parametrize(
    'reply',
    [
        httpx.Response(403, text=f"Consumer 'api_key:{FAKE_KEY}' has been suspended."),
        httpx.Response(200, json={'error': {'message': f"Consumer 'api_key:{FAKE_KEY}' has been suspended."}}),
        httpx.Response(200, json={'error': {'reason': f'api_key:{FAKE_KEY}'}}),
        httpx.LocalProtocolError(f"Illegal header value b'{FAKE_KEY}'"),
        httpx.ConnectError(f'cannot reach https://example.test/?key={FAKE_KEY}'),
    ],
)
def test_failures_never_expose_the_key(gemini, caplog, reply):
    gemini[0].append(reply)

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert caught.value.status_code == 502
    assert FAKE_KEY not in caught.value.detail
    # The endpoints log unexpected errors with their traceback.
    logging.getLogger('test').error('failed', exc_info=caught.value)
    assert FAKE_KEY not in caplog.text


def test_reply_that_echoes_the_key_is_not_logged(gemini, caplog):
    gemini[0].append(gemini_reply(f'not json, key {FAKE_KEY}', finish_reason=FAKE_KEY))

    with pytest.raises(HTTPException):
        summarize()
    assert 'Content preview' in caplog.text
    assert FAKE_KEY not in caplog.text


def test_invalid_summary_that_echoes_the_key_is_not_logged(gemini, caplog):
    gemini[0].append(gemini_reply(json.dumps({**SUMMARY, 'tasks': [{'owner': FAKE_KEY}]})))

    with pytest.raises(HTTPException):
        asyncio.run(summary_service.generate_and_store_summary(None, 'm1', 'transcript'))
    assert 'Validation error' in caplog.text
    assert FAKE_KEY not in caplog.text


def test_timeout_answers_504(gemini):
    gemini[0].append(httpx.ReadTimeout('slow'))

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert caught.value.status_code == 504


def test_truncated_summary_is_retried_with_more_tokens(gemini):
    replies, requests = gemini
    replies.append(gemini_reply('{"summary": "Chốt', 'MAX_TOKENS'))
    replies.append(gemini_reply(json.dumps(SUMMARY)))

    assert summarize() == SUMMARY
    assert len(requests) == 2
    assert max_tokens(requests[1]) > max_tokens(requests[0])


def test_summary_truncated_twice_answers_502(gemini):
    replies, requests = gemini
    replies.extend(gemini_reply('{"summary": "Chốt', 'MAX_TOKENS') for _ in range(2))

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert caught.value.status_code == 502
    assert len(requests) == 2


def test_summary_that_fails_validation_is_not_stored(gemini):
    gemini[0].append(gemini_reply(json.dumps({**SUMMARY, 'tasks': [{'owner': 'An'}]})))

    # db=None: reaching the UPDATE would fail with a different status code.
    with pytest.raises(HTTPException) as caught:
        asyncio.run(summary_service.generate_and_store_summary(None, 'm1', 'transcript'))
    assert caught.value.status_code == 502


def test_missing_key_is_reported_without_a_request(gemini, monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY')

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert caught.value.detail == 'GEMINI_API_KEY not configured'
    assert gemini[1] == []


def test_malformed_key_is_refused_before_a_request(gemini, monkeypatch, caplog):
    # httpcore logs an illegal header value at DEBUG, below anything this module can redact.
    monkeypatch.setenv('GEMINI_API_KEY', f'{FAKE_KEY}\n{FAKE_KEY}')

    with pytest.raises(HTTPException) as caught:
        summarize()
    assert FAKE_KEY not in caught.value.detail
    assert FAKE_KEY not in caplog.text
    assert gemini[1] == []


def test_the_documented_llm_api_key_name_still_works(monkeypatch):
    monkeypatch.delenv('GEMINI_API_KEY')
    monkeypatch.setenv('LLM_API_KEY', f' {FAKE_KEY}\n')

    assert settings.gemini_api_key == FAKE_KEY
    assert FAKE_KEY not in repr(settings)
