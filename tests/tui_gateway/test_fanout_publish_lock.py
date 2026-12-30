"""A stalled drain-writer start must not hold ``SessionEvents.lock`` while the loop waits on it.

#179611: ``FanoutTransport.write`` started the per-peer writer with ``Thread.start()`` under the
fanout lock (and its caller's ``SessionEvents.lock``). ``Thread.start()`` waits until the new
thread takes the GIL; while that wait stalled, the gateway event loop blocked acquiring the same
lock and the liveness watchdog killed the process (exit 75). The publisher must not wait for the
writer's bootstrap.
"""
import threading

from gateway.session_events import SessionEvents


class _Peer:
    def __init__(self):
        self.frames = []
        self.received = threading.Event()

    def write(self, frame):
        self.frames.append(frame)
        self.received.set()
        return True

    def close(self):
        return None


def test_a_stalled_writer_start_does_not_hold_the_publisher_lock(monkeypatch):
    events = SessionEvents()
    peer = _Peer()
    events.fanout.attach(peer)
    real_start = threading.Thread.start
    start_entered, release_start, published = threading.Event(), threading.Event(), threading.Event()

    def stalled_start(self):
        start_entered.set()
        release_start.wait(10)
        return real_start(self)

    def publish():
        try:
            events.publish("s", {"n": 1}, event_type="message.delta")
        finally:
            published.set()

    monkeypatch.setattr(threading.Thread, "start", stalled_start)
    publisher = threading.Thread(target=publish, daemon=True)
    real_start(publisher)  # the publishing thread itself is not subject to the stalled start
    try:
        assert published.wait(2), "publish waited for the writer thread to bootstrap"
        assert events.lock.acquire(timeout=1), "SessionEvents.lock stayed held across the stalled start"
        events.lock.release()
    finally:
        release_start.set()
        publisher.join(10)
    assert not publisher.is_alive()
    assert peer.received.wait(5), "the frame was never drained"
    assert peer.frames == [{"jsonrpc": "2.0", "method": "event",
                            "params": {"type": "message.delta", "session_id": "s",
                                       "payload": {"n": 1}, "seq": 1, "replay_epoch": events.epoch}}]
