from concurrent.futures import Future
from types import SimpleNamespace
import pytest
from shield.contracts import ReviewStatus
from shield.links import web_reviews as reviews

class FakeTimer:
    def __init__(self, delay, callback):
        self.deadline = self.now[0] + delay
        self.callback = callback
        self.active = False

    def start(self):
        self.active = True
        self.timers.append(self)

    def cancel(self):
        self.active = False

    @classmethod
    def advance(cls, end):
        while due := min((timer for timer in cls.timers if timer.active and timer.deadline <= end),
                         key=lambda timer: timer.deadline, default=None):
            cls.now[0] = due.deadline
            due.active = False
            due.callback()
        cls.now[0] = end

class HeldPool:
    def __init__(self):
        self.queued = []

    def submit(self, work, key):
        future = Future()
        self.queued.append((work, key, future))
        return future

    def shutdown(self, **_kwargs):
        pass

@pytest.fixture
def job(monkeypatch):
    FakeTimer.now, FakeTimer.timers = [0], []
    monkeypatch.setattr(reviews, "Timer", FakeTimer, raising=False)
    monkeypatch.setattr(reviews, "monotonic", lambda: FakeTimer.now[0])
    monkeypatch.setattr(reviews, "_live_enabled", lambda: True)
    monkeypatch.setattr(reviews, "enabled", lambda: True)
    cache = reviews.ReviewCache()
    cache.pool.shutdown()
    cache.pool = HeldPool()
    report, _ = cache.check("shop.example")
    work, key, future = cache.pool.queued[0]
    yield SimpleNamespace(cache=cache, report=report, work=work, key=key, future=future,
                          entry=cache._results[key])
    cache.shutdown()

def test_queued_ticket_is_final_at_45_seconds_without_polling(job, monkeypatch):
    assert job.entry.review.state == "pending"
    FakeTimer.advance(44.999)
    assert job.entry.review.state == "pending"
    FakeTimer.advance(45)
    assert job.entry.review.state == "error"
    called = []
    monkeypatch.setattr(reviews, "_lookup", lambda *args: called.append(args))
    job.work(job.key)
    assert called == []
    assert job.cache.status(job.report.ticket)[1] is None
    assert job.cache.attempts == 0

@pytest.mark.parametrize(("start", "transport_deadline", "deadline"), [(3, 33, 33), (20, 50, 45)])
def test_inflight_ticket_becomes_final_without_a_poll_and_rejects_late_success(
        job, monkeypatch, start, transport_deadline, deadline):
    observed = []

    def lookup(_key, before_send):
        observed.append(before_send(transport_deadline))
        FakeTimer.advance(deadline - 0.001)
        observed.append(job.entry.review.state)
        FakeTimer.advance(deadline)
        observed.append(job.entry.review.state)
        return ReviewStatus(state="ready")
    monkeypatch.setattr(reviews, "_lookup", lookup)
    FakeTimer.advance(start)
    job.work(job.key)
    assert observed == [True, "pending", "error"]
    assert job.entry.review.state == "error"
    assert job.cache.attempts == 1
    assert job.cache.status(job.report.ticket)[1] is not None

def test_a_future_failure_before_worker_runs_is_final(job):
    job.future.set_exception(RuntimeError("mock worker startup failure"))
    assert job.entry.review.state == "error"
    assert job.cache.attempts == 0

def test_an_ordinary_lookup_exception_already_becomes_final(job, monkeypatch):
    def lookup(_key, _before_send):
        raise RuntimeError("mock lookup failure")
    monkeypatch.setattr(reviews, "_lookup", lookup)
    job.work(job.key)
    assert job.entry.review.state == "error"
    assert job.cache.attempts == 0
