import asyncio
import json
import logging
import sys
from functools import partial
from pathlib import Path

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.meeting import LlmAccount, LlmChoice
from app.services import llm, summary_service

FAKE_KEY = 'fake-gemini-key'
SUMMARY = {'summary': 'Chốt kế hoạch', 'decisions': [], 'tasks': [], 'deadlines': []}


def gemini_reply(text, finish_reason='STOP'):
    return httpx.Response(
        200,
        json={'candidates': [{'finishReason': finish_reason, 'content': {'parts': [{'text': text}]}}]},
    )


@pytest.fixture(autouse=True)
def log_everything(caplog):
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
    monkeypatch.setattr(llm.httpx, 'AsyncClient', client)
    return replies, requests


def choice(provider='gemini', key=FAKE_KEY, model='some-model'):
    return LlmChoice(provider=provider, api_key=key, model=model)


def summarize(**account):
    return asyncio.run(summary_service.summarize_chunk('transcript', choice(**account)))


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


def test_rate_limit_is_reported_without_trying_other_keys(gemini, monkeypatch):
    monkeypatch.setenv('GEMINI_API_KEY', 'fake-server-key')
    replies, requests = gemini
    replies.append(httpx.Response(429, json={'error': {'message': 'rate limit reached'}}))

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
        asyncio.run(summary_service.generate_and_store_summary(None, 'm1', 'transcript', choice()))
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
        asyncio.run(summary_service.generate_and_store_summary(None, 'm1', 'transcript', choice()))
    assert caught.value.status_code == 502


def test_malformed_key_is_refused_before_a_request(gemini, caplog):
    # httpcore logs an illegal header value at DEBUG, below anything this module can redact.
    with pytest.raises(HTTPException) as caught:
        summarize(key=f'{FAKE_KEY}\n{FAKE_KEY}')
    assert caught.value.status_code == 400
    assert FAKE_KEY not in caught.value.detail
    assert FAKE_KEY not in caplog.text
    assert gemini[1] == []


@pytest.mark.parametrize(
    'provider, url',
    [
        ('openai', 'https://api.openai.com/v1/chat/completions'),
        ('deepseek', 'https://api.deepseek.com/chat/completions'),
        ('openrouter', 'https://openrouter.ai/api/v1/chat/completions'),
    ],
)
def test_other_providers_get_the_chosen_model_and_the_key_of_the_request(gemini, caplog, provider, url):
    replies, requests = gemini
    replies.append(
        httpx.Response(200, json={'choices': [{'finish_reason': 'stop', 'message': {'content': json.dumps(SUMMARY)}}]})
    )

    assert summarize(provider=provider, model='vendor/model-1:free') == SUMMARY
    assert str(requests[0].url) == url
    assert requests[0].headers['authorization'] == f'Bearer {FAKE_KEY}'
    assert json.loads(requests[0].content)['model'] == 'vendor/model-1:free'
    assert FAKE_KEY not in caplog.text


def test_a_provider_outside_the_list_is_refused():
    with pytest.raises(ValidationError):
        choice(provider='http://169.254.169.254')


def test_a_model_name_cannot_change_the_address(gemini):
    gemini[0].append(gemini_reply(json.dumps(SUMMARY)))
    summarize(model='x/../../../other:method')
    assert gemini[1][0].url.raw_path == b'/v1beta/models/x%2F..%2F..%2F..%2Fother%3Amethod:generateContent'


def test_key_is_hidden_when_the_request_is_printed():
    assert FAKE_KEY not in repr(choice())


def test_models_of_the_key_are_listed(gemini):
    gemini[0].extend(
        [
            httpx.Response(
                200,
                json={
                    'models': [
                        {'name': 'models/gemini-b', 'supportedGenerationMethods': ['generateContent']},
                        {'name': 'models/embedding', 'supportedGenerationMethods': ['embedContent']},
                        {'name': 'models/gemini-a', 'supportedGenerationMethods': ['generateContent']},
                    ]
                },
            ),
            httpx.Response(200, json={'data': [{'id': 'deepseek-b'}, {'id': 'deepseek-a'}]}),
        ]
    )
    listed = [
        asyncio.run(llm.list_models(LlmAccount(provider=provider, api_key=FAKE_KEY)))
        for provider in ('gemini', 'deepseek')
    ]
    assert listed == [['gemini-a', 'gemini-b'], ['deepseek-a', 'deepseek-b']]
