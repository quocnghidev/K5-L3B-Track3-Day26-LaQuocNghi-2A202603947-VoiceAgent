"""Text-to-Speech miễn phí qua Microsoft Edge Neural TTS (có fallback Google TTS)."""

from __future__ import annotations

import asyncio
import io
import time
from collections.abc import AsyncGenerator

import av
import edge_tts
import httpx
from loguru import logger
from pipecat.frames.frames import ErrorFrame, Frame, TTSAudioRawFrame
from pipecat.services.settings import TTSSettings
from pipecat.services.tts_service import TTSService


def speed_to_edge_rate(speed: float) -> str:
    """Chuyển hệ số tốc độ (0.25..1.5) sang chuỗi phần trăm cho Edge TTS."""
    pct = round((speed - 1.0) * 100)
    pct = max(-75, min(100, pct))
    return f"{pct:+d}%"


def split_tts_chunks(text: str, max_len: int = 180) -> list[str]:
    """Chia văn bản dài thành các đoạn <= ``max_len`` ký tự, ưu tiên ngắt ở dấu câu/khoảng trắng."""
    cleaned = " ".join(text.split())
    if not cleaned:
        return []
    if len(cleaned) <= max_len:
        return [cleaned]

    chunks: list[str] = []
    remaining = cleaned
    while len(remaining) > max_len:
        window = remaining[:max_len]
        cut = max(window.rfind(sep) for sep in (". ", ", ", "; ", "? ", "! "))
        if cut < max_len // 3:
            cut = window.rfind(" ")
        if cut <= 0:
            cut = max_len
        else:
            cut += 1
        chunks.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def decode_mp3_to_pcm(mp3_bytes: bytes, sample_rate: int = 24000) -> bytes:
    """Giải mã MP3 sang raw PCM 16-bit mono."""
    resampler = av.audio.resampler.AudioResampler(
        format="s16",
        layout="mono",
        rate=sample_rate,
    )
    chunks: list[bytes] = []
    with av.open(io.BytesIO(mp3_bytes), format="mp3") as container:
        for frame in container.decode(audio=0):
            for resampled in resampler.resample(frame):
                chunks.append(bytes(resampled.planes[0]))
        for resampled in resampler.resample(None):
            chunks.append(bytes(resampled.planes[0]))
    return b"".join(chunks)


async def _fetch_google_tts_pcm(text: str, sample_rate: int = 24000, lang: str = "vi") -> bytes:
    """Fallback TTS qua Google Translate TTS khi Edge TTS bị timeout/nghẽn."""
    pcm_parts: list[bytes] = []
    async with httpx.AsyncClient(timeout=8.0) as client:
        for part in split_tts_chunks(text):
            resp = await client.get(
                "https://translate.google.com/translate_tts",
                params={"ie": "UTF-8", "q": part, "tl": lang, "client": "tw-ob"},
            )
            resp.raise_for_status()
            pcm_parts.append(decode_mp3_to_pcm(resp.content, sample_rate=sample_rate))
    return b"".join(pcm_parts)


class EdgeCircuitBreaker:
    """Sau khi Edge lỗi, bỏ qua Edge trong ``cooldown_s`` giây để mỗi câu không phải chờ timeout."""

    def __init__(self, cooldown_s: float = 60.0, clock=time.monotonic):
        self._cooldown_s = cooldown_s
        self._clock = clock
        self._open_until = 0.0

    def allow(self) -> bool:
        return self._clock() >= self._open_until

    def record_failure(self) -> None:
        self._open_until = self._clock() + self._cooldown_s

    def record_success(self) -> None:
        self._open_until = 0.0


class EdgeTTSService(TTSService):
    """TTSService dùng edge-tts, tự động fallback sang Google TTS nếu Edge chậm.

    Edge bị timeout/lỗi thì chuyển sang Google ngay và ngắt Edge trong một khoảng thời gian
    (circuit breaker), tránh cộng thêm vài giây chờ vào mỗi câu trả lời.
    """

    def __init__(
        self,
        *,
        voice: str = "vi-VN-HoaiMyNeural",
        speed: float = 1.0,
        sample_rate: int = 24000,
        edge_timeout_s: float = 2.0,
        edge_cooldown_s: float = 60.0,
        **kwargs,
    ):
        chosen_voice = voice or "vi-VN-HoaiMyNeural"
        super().__init__(
            sample_rate=sample_rate,
            push_start_frame=True,
            push_stop_frames=True,
            settings=TTSSettings(model="edge-tts", voice=chosen_voice, language=None),
            **kwargs,
        )
        self._voice = chosen_voice
        self._rate = speed_to_edge_rate(speed)
        self._edge_timeout_s = edge_timeout_s
        self._breaker = EdgeCircuitBreaker(edge_cooldown_s)

    async def _collect_mp3(self, text: str) -> bytes:
        mp3_buf = bytearray()
        communicate = edge_tts.Communicate(text, voice=self._voice, rate=self._rate)
        async for chunk in communicate.stream():
            if chunk.get("type") == "audio" and chunk.get("data"):
                mp3_buf.extend(chunk["data"])
        return bytes(mp3_buf)

    async def _synthesize_pcm(self, text: str) -> bytes:
        if not self._breaker.allow():
            return await _fetch_google_tts_pcm(text, sample_rate=self.sample_rate)
        try:
            mp3_bytes = await asyncio.wait_for(
                self._collect_mp3(text), timeout=self._edge_timeout_s
            )
            if mp3_bytes:
                pcm = decode_mp3_to_pcm(mp3_bytes, sample_rate=self.sample_rate)
                if pcm:
                    self._breaker.record_success()
                    return pcm
            logger.warning("Edge TTS trả dữ liệu rỗng, chuyển sang Google TTS fallback")
        except Exception as exc:
            logger.warning(
                "Edge TTS lỗi/chậm ({}), dùng Google TTS và tạm bỏ qua Edge",
                type(exc).__name__,
            )
        self._breaker.record_failure()
        return await _fetch_google_tts_pcm(text, sample_rate=self.sample_rate)

    async def run_tts(self, text: str, context_id: str) -> AsyncGenerator[Frame, None]:
        try:
            pcm = await self._synthesize_pcm(text)
            if not pcm:
                yield ErrorFrame(error="TTS giải mã PCM rỗng")
                return

            await self.start_tts_usage_metrics(text)
            chunk_size = self.chunk_size or 4800
            first = True
            for offset in range(0, len(pcm), chunk_size):
                piece = pcm[offset : offset + chunk_size]
                if first:
                    await self.stop_ttfb_metrics()
                    first = False
                yield TTSAudioRawFrame(piece, self.sample_rate, 1, context_id=context_id)
        except Exception as exc:
            logger.error("Edge TTS lỗi: {}", exc)
            yield ErrorFrame(error=f"Edge TTS lỗi: {exc}")
