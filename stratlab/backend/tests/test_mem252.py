"""mem252: the kept answers (swr) are bounded in bytes and count in the caches' one budget; the log says what the modules hold."""
from app import memguard, swr
from app.intel import net


def test_kept_answers_are_bounded_in_bytes_and_newest_stay():
    swr.clear()
    big = "x" * (4 * 1024 * 1024)
    for i in range(30):
        assert swr.get(("mem252", i), lambda i=i: big + str(i)) == big + str(i)
    assert swr._kept.bytes <= swr.MAX_BYTES
    assert ("mem252", 29) in swr._kept and ("mem252", 0) not in swr._kept
    swr.clear()


def test_kept_answers_count_in_the_one_budget():
    swr.clear()
    swr.get("mem252", lambda: "y" * (2 * 1024 * 1024))
    assert swr._kept in net.caches()
    net.shrink_caches(0)
    assert len(swr._kept) == 0
    assert swr.get("mem252", lambda: "again") == "again"           # nothing lost but a repeat read
    swr.clear()


def test_the_sizes_line_names_what_is_held(monkeypatch, capsys):
    monkeypatch.setattr(memguard, "_mem252_store", {i: f"{i:1024d}" for i in range(4096)}, raising=False)
    rows = memguard.module_sizes()
    row = next(r for r in rows if r[0] == "memguard._mem252_store")
    assert row[1] == 4096 and 3 < row[2] < 8
    monkeypatch.setattr(memguard, "_sizes_at", [0.0])
    assert memguard.say_sizes(now=memguard.SIZES_EVERY + 1) and not memguard.say_sizes(now=memguard.SIZES_EVERY + 2)
    assert "memguard._mem252_store 4096" in capsys.readouterr().out
