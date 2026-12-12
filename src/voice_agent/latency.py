"""Đo latency tự động theo từng lượt hội thoại (Bài nâng cao C).

Observer lắng nghe ``UserStoppedSpeakingFrame`` và ``BotStartedSpeakingFrame`` trong
pipeline Pipecat, tính độ trễ phản hồi rồi ghi vào transcript JSONL.
"""

from __future__ import annotations

import glob
import math
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from loguru import logger
from pipecat.frames.frames import BotStartedSpeakingFrame, UserStoppedSpeakingFrame
from pipecat.observers.base_observer import BaseObserver, FramePushed

from .transcript import TranscriptLogger, read_transcript


@dataclass(frozen=True)
class LatencySummary:
    """Thống kê độ trễ (giây) cho một hoặc nhiều file transcript."""

    count: int
    mean_s: float
    p50_s: float
    p90_s: float
    min_s: float
    max_s: float


class LatencyObserver(BaseObserver):
    """Đo khoảng thời gian từ lúc người dùng ngừng nói đến lúc bot bắt đầu nói."""

    def __init__(
        self,
        transcript: TranscriptLogger,
        clock: Callable[[], float] = time.monotonic,
        **kwargs,
    ):
        super().__init__(**kwargs)
        self._transcript = transcript
        self._clock = clock
        self._user_stopped_at: float | None = None
        self._measured_turn = False
        self._seen_frame_ids: set[int] = set()

    async def on_push_frame(self, data: FramePushed) -> None:
        frame = data.frame
        frame_id = getattr(frame, "id", None)
        if frame_id is not None:
            if frame_id in self._seen_frame_ids:
                return
            self._seen_frame_ids.add(frame_id)
            if len(self._seen_frame_ids) > 2048:
                self._seen_frame_ids.clear()

        if isinstance(frame, UserStoppedSpeakingFrame):
            self._user_stopped_at = self._clock()
            self._measured_turn = False
        elif (
            isinstance(frame, BotStartedSpeakingFrame)
            and self._user_stopped_at is not None
            and not self._measured_turn
        ):
            latency_s = round(max(0.0, self._clock() - self._user_stopped_at), 3)
            self._measured_turn = True
            self._transcript.write("latency", f"{latency_s:.3f}s", latency_s=latency_s)
            logger.info("Turn latency: {:.3f}s", latency_s)


def percentile(values: Sequence[float], p: float) -> float:
    """Tính phân vị p (0..100) bằng nội suy tuyến tính."""
    if not values:
        raise ValueError("Danh sách rỗng, không tính được phân vị")
    if not 0.0 <= p <= 100.0:
        raise ValueError(f"Phân vị phải nằm trong [0, 100], nhận {p}")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (p / 100.0)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (rank - lo)


def extract_latencies(paths: Sequence[Path]) -> list[float]:
    """Đọc tất cả giá trị ``latency_s`` từ các file transcript JSONL."""
    values: list[float] = []
    for path in paths:
        for row in read_transcript(path):
            if row.get("role") == "latency" and isinstance(row.get("latency_s"), int | float):
                values.append(float(row["latency_s"]))
    return values


def summarize_latencies(values: Sequence[float]) -> LatencySummary:
    """Tính trung bình, p50, p90, min, max cho danh sách số đo latency."""
    if not values:
        raise ValueError("Chưa có số đo latency nào")
    return LatencySummary(
        count=len(values),
        mean_s=sum(values) / len(values),
        p50_s=percentile(values, 50),
        p90_s=percentile(values, 90),
        min_s=min(values),
        max_s=max(values),
    )


def expand_log_paths(patterns: Sequence[str]) -> list[Path]:
    """Mở rộng đường dẫn hoặc glob pattern (hỗ trợ cả PowerShell trên Windows)."""
    resolved: list[Path] = []
    seen: set[Path] = set()
    for raw in patterns:
        matches = sorted(glob.glob(raw))
        candidates = [Path(m) for m in matches] if matches else [Path(raw)]
        for path in candidates:
            if path.is_file() and path not in seen:
                seen.add(path)
                resolved.append(path)
    return resolved
