"""Smoke test phần Pipecat: dựng service và context mà không cần mạng hay mic.

Fail ở đây thường do (1) đổi provider mà chưa cập nhật services.py, hoặc
(2) nâng version Pipecat làm đổi API.
"""

from __future__ import annotations

import pytest

from voice_agent.config import ConfigError, load_config
from voice_agent.prompts import build_system_prompt
from voice_agent.services import build_llm, build_stt, build_tts, build_vad
from voice_agent.tools import SEARCH_KNOWLEDGE, knowledge_tool_schema, make_knowledge_handler


def test_bot_module_imports():
    import voice_agent.bot as bot

    assert callable(bot.bot)


@pytest.mark.parametrize(
    ("overrides", "stt_cls", "llm_cls", "tts_cls"),
    [
        ({}, "OpenAISTTService", "OpenAILLMService", "OpenAIRealtimeTTSService"),
        (
            {
                "LLM_PROVIDER": "anthropic",
                "ANTHROPIC_API_KEY": "sk-ant-test",
                "STT_PROVIDER": "deepgram",
                "DEEPGRAM_API_KEY": "dg-test",
                "STT_MODEL": "",
                "TTS_PROVIDER": "cartesia",
                "CARTESIA_API_KEY": "ck-test",
                "TTS_MODEL": "",
                "TTS_VOICE": "71a7ad14-091c-4e8e-a314-022ece01c121",
            },
            "DeepgramSTTService",
            "AnthropicLLMService",
            "CartesiaTTSService",
        ),
        (
            {
                "LLM_PROVIDER": "openai",
                "LLM_BASE_URL": "https://api.groq.com/openai/v1",
                "LLM_MODEL": "qwen/qwen3.8-27b",
                "STT_PROVIDER": "groq",
                "GROQ_API_KEY": "gsk-test",
                "TTS_PROVIDER": "edge",
                "TTS_VOICE": "vi-VN-HoaiMyNeural",
            },
            "GroqSTTService",
            "OpenAILLMService",
            "EdgeTTSService",
        ),
        (
            {
                "LLM_PROVIDER": "google",
                "GOOGLE_API_KEY": "AIza-test",
                "LLM_MODEL": "",
                "STT_PROVIDER": "groq",
                "GROQ_API_KEY": "gsk-test",
                "TTS_PROVIDER": "edge",
                "TTS_VOICE": "vi-VN-HoaiMyNeural",
            },
            "GroqSTTService",
            "GoogleLLMService",
            "EdgeTTSService",
        ),
    ],
)
def test_service_factory(base_env, overrides, stt_cls, llm_cls, tts_cls):
    cfg = load_config({**base_env, **overrides})
    cfg.validate()
    assert type(build_stt(cfg)).__name__ == stt_cls
    assert type(build_llm(cfg, build_system_prompt(cfg))).__name__ == llm_cls
    assert type(build_tts(cfg)).__name__ == tts_cls
    assert build_vad(cfg) is not None


def test_openai_compatible_base_url(base_env):
    default_llm = build_llm(load_config(base_env), "x")
    assert default_llm.supports_developer_role is True

    cfg = load_config({**base_env, "LLM_BASE_URL": "http://localhost:11434/v1"})
    llm = build_llm(cfg, "x")
    assert "localhost:11434" in str(llm._client.base_url)
    assert llm.supports_developer_role is False


def test_tool_registers_on_llm(base_env):
    from voice_agent.knowledge import KnowledgeBase

    cfg = load_config(base_env)
    llm = build_llm(cfg, "x")
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    llm.register_function(SEARCH_KNOWLEDGE, make_knowledge_handler(kb, cfg))
    assert llm.has_function(SEARCH_KNOWLEDGE)
    assert knowledge_tool_schema().name == SEARCH_KNOWLEDGE


async def test_tool_handler_returns_result(base_env):
    from voice_agent.knowledge import KnowledgeBase

    cfg = load_config(base_env)
    kb = KnowledgeBase.from_file(cfg.knowledge_path)
    captured = {}

    class Params:
        arguments = {"query": "câu hỏi"}

        @staticmethod
        async def result_callback(result):
            captured.update(result)

    await make_knowledge_handler(kb, cfg)(Params())
    assert captured["found"] is True


def test_system_prompt_enforces_voice_and_grounding(base_env):
    prompt = build_system_prompt(load_config({**base_env, "AGENT_NAME": "Mai"}))
    assert "Mai" in prompt
    assert SEARCH_KNOWLEDGE in prompt
    assert "markdown" in prompt


def test_speed_to_edge_rate():
    from voice_agent.edge_tts_service import speed_to_edge_rate

    assert speed_to_edge_rate(1.0) == "+0%"
    assert speed_to_edge_rate(1.2) == "+20%"
    assert speed_to_edge_rate(0.85) == "-15%"


def test_split_tts_chunks():
    from voice_agent.edge_tts_service import split_tts_chunks

    text = (
        "Cửa hàng bảo hành laptop từ 12 đến 24 tháng. "
        "Phụ kiện bảo hành 12 tháng nếu có lỗi từ nhà sản xuất."
    )
    chunks = split_tts_chunks(text, max_len=60)
    assert len(chunks) >= 2
    assert all(len(c) <= 60 for c in chunks)


def test_google_llm_requires_key_and_defaults_model(base_env):
    cfg = load_config({**base_env, "LLM_PROVIDER": "google", "LLM_MODEL": ""})
    with pytest.raises(ConfigError, match="GOOGLE_API_KEY"):
        cfg.validate()
    assert cfg.model_for("llm") == "gemini-3.6-flash"


def test_edge_circuit_breaker_skips_edge_during_cooldown():
    from voice_agent.edge_tts_service import EdgeCircuitBreaker

    now = [100.0]
    breaker = EdgeCircuitBreaker(cooldown_s=60, clock=lambda: now[0])
    assert breaker.allow()
    breaker.record_failure()
    assert not breaker.allow()
    now[0] += 61
    assert breaker.allow()
    breaker.record_failure()
    breaker.record_success()
    assert breaker.allow()
