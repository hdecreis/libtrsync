"""Subscription bookkeeping in ``TRSession``: a sub whose frame never left
must not stay registered — on reconnect every registered sub is replayed, and
thousands of leaked ones make TR reject the session ("Too many subscriptions").
"""

import asyncio

import pytest

from traderepublic_sync import TRSession


class _DeadWS:
    async def send(self, frame):
        raise ConnectionError("keepalive ping timeout; no close frame received")


class _RecordingWS:
    def __init__(self):
        self.sent = []

    async def send(self, frame):
        self.sent.append(frame)


def test_subscribe_on_dead_socket_does_not_leak():
    sess = TRSession(token="tok")
    sess._ws = _DeadWS()
    with pytest.raises(ConnectionError):
        asyncio.run(sess.subscribe("ticker", {"id": "X.LSX"}, lambda d: None))
    assert sess._subs == {}


def test_request_on_dead_socket_does_not_leak():
    sess = TRSession(token="tok")
    sess._ws = _DeadWS()
    for _ in range(50):
        with pytest.raises(ConnectionError):
            asyncio.run(sess.request("ticker", {"id": "X.LSX"}, timeout=0.01))
    assert sess._subs == {}


def test_request_timeout_unsubscribes():
    sess = TRSession(token="tok")
    sess._ws = ws = _RecordingWS()
    assert asyncio.run(sess.request("ticker", {"id": "X.LSX"}, timeout=0.01)) == {}
    assert sess._subs == {}
    assert ws.sent[0].startswith("sub 1 ") and ws.sent[1] == "unsub 1"


def test_live_subscription_is_kept_for_replay():
    sess = TRSession(token="tok")
    sess._ws = _RecordingWS()
    sub_id = asyncio.run(sess.subscribe("ticker", {"id": "X.LSX"}, lambda d: None))
    assert sub_id in sess._subs
