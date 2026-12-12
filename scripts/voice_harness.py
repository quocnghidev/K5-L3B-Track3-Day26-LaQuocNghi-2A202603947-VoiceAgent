"""Phát giọng nói tổng hợp qua pipeline thật để đo tuning / đánh giá end-to-end.

Không dùng micro: câu hỏi được đọc bằng Google Translate TTS (16 kHz PCM) rồi đẩy theo thời
gian thực vào pipeline giống ``bot.py`` (Silero VAD -> STT -> LLM + search_knowledge -> TTS).
Mỗi câu hỏi chờ bot trả lời xong (tối đa 30s) rồi mới hỏi câu kế tiếp. STT, LLM, TTS đều gọi
provider thật theo ``.env``; biến môi trường trên dòng lệnh được ưu tiên hơn ``.env``.

    python scripts/voice_harness.py --mode tuning --name tuneA
    VAD_STOP_SECS=0.2 python scripts/voice_harness.py --mode tuning --name tuneB
    python scripts/voice_harness.py --mode e2e --name e2e
    python scripts/voice_harness.py --mode custom --name ambig --text "cái đó bao nhiêu tiền vậy"
    python scripts/voice_harness.py --mode custom --name idle --silence 8

Transcript ghi ở ``logs/transcript-<name>-<id>.jsonl``; thống kê bằng ``voice-agent latency``.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
import uuid
from pathlib import Path

import httpx
from pipecat.adapters.llm.schemas.tools_schema import ToolsSchema
from pipecat.frames.frames import EndFrame, InputAudioRawFrame, OutputAudioRawFrame, StartFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker
from pipecat.processors.aggregators.llm_context import LLMContext
from pipecat.processors.aggregators.llm_response_universal import (
    LLMContextAggregatorPair,
    LLMUserAggregatorParams,
)
from pipecat.transports.base_input import BaseInputTransport
from pipecat.transports.base_output import BaseOutputTransport
from pipecat.transports.base_transport import BaseTransport, TransportParams
from pipecat.turns.user_mute.always_user_mute_strategy import AlwaysUserMuteStrategy
from pipecat.workers.runner import WorkerRunner

from voice_agent.config import PROJECT_ROOT, load_config
from voice_agent.edge_tts_service import decode_mp3_to_pcm
from voice_agent.knowledge import KnowledgeBase
from voice_agent.latency import LatencyObserver
from voice_agent.prompts import build_system_prompt
from voice_agent.services import build_llm, build_stt, build_tts, build_vad
from voice_agent.tools import SEARCH_KNOWLEDGE, knowledge_tool_schema, make_knowledge_handler
from voice_agent.transcript import TranscriptLogger, read_transcript

AUDIO_CACHE = PROJECT_ROOT / "logs" / "audio_cache"
SAMPLE_RATE = 16000
TURN_TIMEOUT_S = 30.0

# Câu dùng cho tuning. Số thực = khoảng im lặng (giây) chèn giữa câu để thử việc bị cắt lời.
TUNING_CASES: list[list[str | float]] = [
    ["Cho em hỏi", 0.45, "laptop mới mua được bảo hành bao lâu ạ"],
    ["Cửa hàng mình", 0.45, "có hỗ trợ mua trả góp không phần trăm không"],
    ["máy bị đổ nước vào bàn phím có được bảo hành không"],
    ["sinh viên mua máy có được giảm giá gì không"],
    ["giá vàng hôm nay bao nhiêu một lượng"],
]


async def speech_pcm(text: str) -> bytes:
    AUDIO_CACHE.mkdir(parents=True, exist_ok=True)
    cache = AUDIO_CACHE / f"{hashlib.sha256(text.encode()).hexdigest()[:16]}.pcm"
    if cache.is_file():
        return cache.read_bytes()
    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            "https://translate.google.com/translate_tts",
            params={"ie": "UTF-8", "q": text, "tl": "vi", "client": "tw-ob"},
        )
        resp.raise_for_status()
    pcm = decode_mp3_to_pcm(resp.content, sample_rate=SAMPLE_RATE)
    cache.write_bytes(pcm)
    return pcm


def silence(seconds: float) -> bytes:
    return b"\x00\x00" * int(SAMPLE_RATE * seconds)


async def utterance_pcm(segments: list[str | float]) -> bytes:
    parts = [silence(s) if isinstance(s, float) else await speech_pcm(s) for s in segments]
    return b"".join(parts)


class HarnessInput(BaseInputTransport):
    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def feed(self, pcm: bytes, chunk_ms: int = 20) -> None:
        """Đẩy audio theo thời gian thực, mỗi khung 20 ms."""
        size = SAMPLE_RATE * 2 * chunk_ms // 1000
        for offset in range(0, len(pcm), size):
            chunk = pcm[offset : offset + size].ljust(size, b"\x00")
            await self.push_audio_frame(
                InputAudioRawFrame(audio=chunk, sample_rate=SAMPLE_RATE, num_channels=1)
            )
            await asyncio.sleep(chunk_ms / 1000)


class HarnessOutput(BaseOutputTransport):
    async def start(self, frame: StartFrame):
        await super().start(frame)
        await self.set_transport_ready(frame)

    async def write_audio_frame(self, frame: OutputAudioRawFrame) -> bool:
        return True


class HarnessTransport(BaseTransport):
    def __init__(self):
        super().__init__()
        params = TransportParams(
            audio_in_enabled=True,
            audio_in_sample_rate=SAMPLE_RATE,
            audio_in_passthrough=True,
            audio_out_enabled=True,
            audio_out_sample_rate=24000,
        )
        self._in = HarnessInput(params)
        self._out = HarnessOutput(params)

    def input(self) -> HarnessInput:
        return self._in

    def output(self) -> HarnessOutput:
        return self._out


async def run_session(
    name: str, cases: list[list[str | float]], idle_secs: float = 0.0
) -> Path:
    cfg = load_config()
    cfg.validate()
    transcript = TranscriptLogger(f"{name}-{uuid.uuid4().hex[:6]}")
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    print(f"[{name}] {cfg.summary()['llm']} | vad={cfg.vad_stop_secs} top_k={cfg.kb_top_k}")

    transport = HarnessTransport()
    llm = build_llm(cfg, build_system_prompt(cfg))
    llm.register_function(SEARCH_KNOWLEDGE, make_knowledge_handler(kb, cfg))
    context = LLMContext(tools=ToolsSchema(standard_tools=[knowledge_tool_schema()]))
    user_agg, assistant_agg = LLMContextAggregatorPair(
        context,
        user_params=LLMUserAggregatorParams(
            vad_analyzer=build_vad(cfg),
            user_mute_strategies=[] if cfg.allow_interruptions else [AlwaysUserMuteStrategy()],
        ),
    )
    pipeline = Pipeline(
        [
            transport.input(),
            build_stt(cfg),
            user_agg,
            llm,
            build_tts(cfg),
            transport.output(),
            assistant_agg,
        ]
    )
    worker = PipelineWorker(
        pipeline,
        params=PipelineParams(enable_metrics=True, enable_usage_metrics=True),
        observers=[LatencyObserver(transcript)],
    )
    runner = WorkerRunner(handle_sigint=False)
    await runner.add_workers(worker)
    turn_done = asyncio.Event()

    @user_agg.event_handler("on_user_turn_stopped")
    async def on_user_turn_stopped(aggregator, strategy, message):
        transcript.write("user", message.content)

    @assistant_agg.event_handler("on_assistant_turn_stopped")
    async def on_assistant_turn_stopped(aggregator, message):
        transcript.write("assistant", message.content, interrupted=message.interrupted)
        if message.content:
            turn_done.set()

    pcms = [await utterance_pcm(c) for c in cases]

    async def driver():
        try:
            await asyncio.sleep(1.5)
            if idle_secs:
                # Chỉ đẩy im lặng để kiểm tra bot không tự phát ngôn.
                await transport.input().feed(silence(idle_secs))
            for idx, pcm in enumerate(pcms, 1):
                turn_done.clear()
                started = time.monotonic()
                await transport.input().feed(pcm + silence(1.5))
                try:
                    await asyncio.wait_for(turn_done.wait(), timeout=TURN_TIMEOUT_S)
                except TimeoutError:
                    print(f"[{name}] #{idx}: không có câu trả lời sau {TURN_TIMEOUT_S:.0f}s")
                # Chờ tương đương thời gian bot đọc xong câu trả lời trước khi hỏi tiếp.
                await asyncio.sleep(3.0)
                print(f"[{name}] #{idx} xong sau {time.monotonic() - started:.1f}s", flush=True)
        finally:
            await worker.queue_frame(EndFrame())
            await asyncio.sleep(0.5)
            await runner.cancel()

    runner_task = asyncio.create_task(runner.run())
    await driver()
    try:
        await asyncio.wait_for(runner_task, timeout=5.0)
    except TimeoutError:
        runner_task.cancel()
    rows = read_transcript(transcript.path) if transcript.path.is_file() else []
    print(f"[{name}] {len(rows)} dòng -> {transcript.path}")
    return transcript.path


def e2e_cases() -> list[list[str | float]]:
    raw = json.loads((PROJECT_ROOT / "eval" / "questions.json").read_text(encoding="utf-8"))
    return [[item["question"]] for item in raw]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mode", choices=["tuning", "e2e", "custom"], required=True)
    parser.add_argument("--name", default="run")
    parser.add_argument("--text", action="append", default=[], help="câu hỏi cho --mode custom")
    parser.add_argument("--silence", type=float, default=0.0, help="giây im lặng trước câu hỏi")
    args = parser.parse_args()
    if args.mode == "tuning":
        cases = TUNING_CASES
    elif args.mode == "e2e":
        cases = e2e_cases()
    else:
        cases = [[t] for t in args.text]
    asyncio.run(run_session(args.name, cases, idle_secs=args.silence))
    return 0


if __name__ == "__main__":
    sys.exit(main())
