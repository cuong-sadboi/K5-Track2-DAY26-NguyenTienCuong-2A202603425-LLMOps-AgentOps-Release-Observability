"""Test riêng cho B1 — canary giữ nguyên bundle theo session.

Chạy: pytest -q tests/test_my_canary.py
Ý chính: hash ổn định theo session_id chưa đủ. Nếu `assign` xét lại tỉ lệ ở MỖI lượt, khi tăng 5% -> 25% -> 50%
những ticket có bucket trong [5, 50) sẽ bị đổi từ stable sang canary giữa chừng hội thoại.
"""

from lab.canary import StickyRouter

SESSIONS = [f"ticket-{i:03d}" for i in range(300)]


def test_ramp_up_does_not_move_open_sessions():
    router = StickyRouter()
    router.set_percent(5)
    first = {sid: router.assign(sid) for sid in SESSIONS}

    # Các session này là "nạn nhân" nếu assign bốc thăm lại theo tỉ lệ mới -> test chỉ có ý nghĩa khi chúng tồn tại.
    movers = [sid for sid in SESSIONS if 5 <= router.bucket(sid) < 50]
    assert movers, "bộ session thử phải có bucket trong [5, 50)"
    assert all(first[sid] == "stable" for sid in movers)

    for percent in (25, 50):
        router.set_percent(percent)
        for sid in SESSIONS:  # lượt tiếp theo của cùng ticket
            assert router.assign(sid) == first[sid], f"{sid} bị đổi bundle khi tăng canary lên {percent}%"


def test_new_sessions_follow_current_percent():
    router = StickyRouter()
    router.set_percent(5)
    for sid in SESSIONS:
        router.assign(sid)

    router.set_percent(50)
    fresh = [f"new-{i:03d}" for i in range(300)]
    for sid in fresh:
        expected = "canary" if router.bucket(sid) < 50 else "stable"
        assert router.assign(sid) == expected
    assert any(router.assign(sid) == "canary" for sid in fresh)


def test_ramp_down_keeps_canary_sessions_until_closed():
    router = StickyRouter()
    router.set_percent(100)
    assert router.assign("ticket-x") == "canary"

    router.set_percent(0)
    assert router.assign("ticket-x") == "canary"  # vẫn giữ bundle canary tới khi ticket đóng

    router.end_session("ticket-x")
    assert router.assign("ticket-x") == "stable"  # ticket mới (cùng id) được xét lại theo tỉ lệ hiện tại


def test_abort_drains_canary_and_sends_new_sessions_to_stable():
    router = StickyRouter()
    router.set_percent(50)
    cohorts = {sid: router.assign(sid) for sid in SESSIONS}
    canary = sorted(sid for sid, cohort in cohorts.items() if cohort == "canary")
    assert canary

    router.end_session(canary[0])  # ticket đã đóng thì không còn trong danh sách drain
    drained = router.abort()
    assert drained == canary[1:]
    assert drained == sorted(drained)
    assert router.aborted and router.canary_percent == 0

    # Session canary đang mở vẫn giữ cohort cũ để drain có kiểm soát, không bị đổi giữa chừng.
    assert all(router.assign(sid) == "canary" for sid in drained)

    # Mọi session mới đi stable, kể cả session có bucket nhỏ hơn tỉ lệ cũ.
    low_bucket = [sid for sid in (f"after-{i:03d}" for i in range(300)) if router.bucket(sid) < 50]
    assert low_bucket
    assert all(router.assign(sid) == "stable" for sid in low_bucket)

    # set_percent sau abort cũng không mở lại canary cho session mới (luật: canary chỉ khi CHƯA abort).
    router.set_percent(50)
    late = next(sid for sid in (f"late-{i:03d}" for i in range(300)) if router.bucket(sid) < 50)
    assert router.assign(late) == "stable"
