from __future__ import annotations

from types import SimpleNamespace

import pytest
from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame

from voice_agent.cli import main as cli_main
from voice_agent.latency import (
    LatencyObserver,
    expand_log_paths,
    extract_latencies,
    percentile,
    summarize_latencies,
)
from voice_agent.transcript import TranscriptLogger, read_transcript


def _push(frame):
    return SimpleNamespace(frame=frame)


async def test_latency_observer_records_turn_and_ignores_greeting(tmp_path):
    now = [10.0]
    transcript = TranscriptLogger("lat1", log_dir=tmp_path)
    observer = LatencyObserver(transcript, clock=lambda: now[0])

    # Greeting trước khi người dùng nói: không ghi latency
    await observer.on_push_frame(_push(BotStartedSpeakingFrame()))
    assert not transcript.path.exists()

    # Lượt 1: người dùng ngừng nói lúc 10.0s, bot bắt đầu nói lúc 11.425s
    await observer.on_push_frame(_push(UserStoppedSpeakingFrame()))
    now[0] = 11.425
    await observer.on_push_frame(_push(BotStartedSpeakingFrame()))

    rows = read_transcript(transcript.path)
    assert len(rows) == 1
    assert rows[0]["role"] == "latency"
    assert rows[0]["latency_s"] == pytest.approx(1.425)


async def test_latency_observer_deduplicates_same_frame_id(tmp_path):
    now = [5.0]
    transcript = TranscriptLogger("lat2", log_dir=tmp_path)
    observer = LatencyObserver(transcript, clock=lambda: now[0])

    stop_frame = UserStoppedSpeakingFrame()
    await observer.on_push_frame(_push(stop_frame))
    await observer.on_push_frame(_push(stop_frame))

    now[0] = 6.2
    bot_frame = BotStartedSpeakingFrame()
    await observer.on_push_frame(_push(bot_frame))
    await observer.on_push_frame(_push(bot_frame))

    assert extract_latencies([transcript.path]) == [pytest.approx(1.2)]


async def test_latency_observer_multiple_turns_and_barge_in(tmp_path):
    now = [1.0]
    transcript = TranscriptLogger("lat3", log_dir=tmp_path)
    observer = LatencyObserver(transcript, clock=lambda: now[0])

    # Lượt 1 bị ngắt trước khi bot kịp nói -> reset ở lượt 2
    await observer.on_push_frame(_push(UserStoppedSpeakingFrame()))
    now[0] = 3.0
    await observer.on_push_frame(_push(UserStoppedSpeakingFrame()))
    now[0] = 3.85
    await observer.on_push_frame(_push(BotStartedSpeakingFrame()))

    assert extract_latencies([transcript.path]) == [pytest.approx(0.85)]


def test_percentile_and_summary():
    values = [1.0, 2.0, 3.0, 4.0, 5.0]
    assert percentile(values, 50) == pytest.approx(3.0)
    assert percentile(values, 90) == pytest.approx(4.6)
    summary = summarize_latencies(values)
    assert summary.count == 5
    assert summary.mean_s == pytest.approx(3.0)
    assert summary.min_s == pytest.approx(1.0)
    assert summary.max_s == pytest.approx(5.0)


def test_cli_latency_command_with_glob_and_empty(tmp_path, capsys):
    log1 = tmp_path / "transcript-a.jsonl"
    t1 = TranscriptLogger("a", log_dir=tmp_path)
    t1.write("latency", "1.000s", latency_s=1.0)
    t1.write("latency", "2.000s", latency_s=2.0)

    assert len(expand_log_paths([str(tmp_path / "transcript-*.jsonl")])) == 1
    code = cli_main(["latency", str(tmp_path / "transcript-*.jsonl")])
    out = capsys.readouterr().out
    assert code == 0
    assert "Mean   : 1.500s" in out
    assert "p90    : 1.900s" in out

    empty = tmp_path / "empty.jsonl"
    empty.write_text('{"role": "user", "text": "hi"}\n', encoding="utf-8")
    assert cli_main(["latency", str(empty)]) == 1
    assert log1.exists()
