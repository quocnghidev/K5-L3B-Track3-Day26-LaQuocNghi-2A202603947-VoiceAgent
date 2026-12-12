# Voice Agent Architecture Record

Team cập nhật tài liệu này cùng source. Ghi quyết định kiểm chứng được (số liệu, file, lệnh),
không ghi API key. `voice-agent submission-check` fail nếu còn chữ `TODO`.

## 1. System overview

- **Domain:** Hỏi đáp chăm sóc khách hàng và tư vấn sản phẩm cho **Cửa hàng Công nghệ / Laptop Sao Việt** (`knowledge/faq.md`, 18 mục).
- **Người dùng mục tiêu:** Khách hàng cá nhân, sinh viên, nhân viên văn phòng và kỹ thuật cần hỏi nhanh về bảo hành, đổi trả, trả góp, giao hàng, nâng cấp phần cứng hoặc tư vấn chọn máy qua trình duyệt.
- **Phạm vi:** 18 chủ đề FAQ trong `knowledge/faq.md`. **Ngoài phạm vi:** sửa chữa điện thoại, thời tiết, giá vàng, đặt vé hoặc kiến thức ngoài tài liệu → từ chối lịch sự và gợi ý hỏi về sản phẩm/dịch vụ laptop của Sao Việt.

```text
Mic ─► WebRTC ─► Silero VAD ─► STT ─► LLM ◄──► search_knowledge (knowledge/faq.md)
                                       │
Loa ◄── WebRTC ◄────────────── TTS ◄───┘
                                       │
                        LatencyObserver ─► logs/transcript-<session>.jsonl
```

## 2. Thành phần và cấu hình chốt

| Thành phần | Provider / model | Tham số chính | Lý do chọn |
| --- | --- | --- | --- |
| STT | Groq `whisper-large-v3-turbo` | `AGENT_LANGUAGE=vi` | Miễn phí trên Groq, nhận dạng tiếng Việt nhanh |
| LLM | Google `gemini-3.6-flash` (`LLM_PROVIDER=google`, `GoogleLLMService` của Pipecat) | `temperature=0.2`, `max_tokens=150`, thinking `minimal` (mặc định low-latency của Pipecat) | Thay Qwen trên Groq vì 2 lỗi đo được: Qwen gọi sai tên tool (`search_k knowledge`, `search_khanh`) khiến Groq trả 400 và bot im lặng; giới hạn 8.000 token/phút của Groq free tier làm lượt bị treo 20–35s. Dùng service Gemini gốc (không qua endpoint tương thích OpenAI) để giữ thought signature của Gemini 3 khi gọi tool |
| TTS | Microsoft Edge Neural TTS (`edge-tts`), fallback Google Translate TTS (`src/voice_agent/edge_tts_service.py`) | `voice=vi-VN-HoaiMyNeural`, `speed=1.0`, Edge timeout `2s`, ngắt Edge `60s` sau khi lỗi | Miễn phí, không cần API key. Edge thường timeout từ mạng hiện tại nên có circuit breaker: lỗi một lần thì dùng thẳng Google trong 60s, tránh cộng thêm thời gian chờ timeout vào mỗi câu |
| VAD / turn-taking | Silero VAD | `VAD_STOP_SECS=0.8`, `VAD_CONFIDENCE=0.7`, `ALLOW_INTERRUPTIONS=true` | Tránh cắt lời khi người dùng ngập ngừng (`0.45s`), cho phép ngắt lời (barge-in) |
| Knowledge base | 18 mục (`knowledge/faq.md`) | `KB_TOP_K=3`, `KB_MIN_SCORE=0.2` | Retrieval offline đạt 95% (19/20) trên `eval/questions.json` |
| Đo latency tự động (Bài C) | `LatencyObserver` (`src/voice_agent/latency.py`) | `UserStoppedSpeakingFrame` → `BotStartedSpeakingFrame` | Tự động ghi `latency_s` vào JSONL và thống kê mean/p90 qua `voice-agent latency` |

## 3. Grounding và an toàn

- **System prompt (`src/voice_agent/prompts.py`):** Bắt buộc trả lời bằng tiếng Việt, tối đa 3 câu ngắn, cấm markdown/emoji/bảng/gạch đầu dòng để TTS đọc tự nhiên.
- **Bắt buộc gọi tool:** Với mọi câu hỏi kiến thức, LLM phải gọi `search_knowledge(query)` trước khi trả lời và chỉ dùng thông tin từ `results`.
- **Xử lý `found=false`:** Khi điểm retrieval dưới `KB_MIN_SCORE` (mặc định `0.2`), tool trả về `found=false` với `results=[]`; LLM buộc phải từ chối lịch sự (*"Xin lỗi, mình chưa có thông tin này trong tài liệu."*) và gợi ý chủ đề khác, không được tự suy đoán.
- **Bảo mật log:** `TranscriptLogger` chỉ ghi text theo lượt (`role`, `text`, `latency_s`); không ghi audio, không ghi API key, thư mục `logs/` và `.env` được loại trừ trong `.gitignore`.

## 4. Thí nghiệm tuning

Đo latency tự động bằng `LatencyObserver` (`voice-agent latency logs/transcript-tune*.jsonl`). Mỗi cấu hình hỏi cùng 5 câu cố định (gồm 2 câu có đoạn ngập ngừng `0.45s` giữa câu).

| # | Thay đổi so với baseline | Latency TB (s) | Số lần bị cắt lời | Đúng / tổng | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| 0 | Baseline (`.env.example`: `VAD_STOP_SECS=0.2`, `LLM_MAX_TOKENS=300`, `LLM_TEMPERATURE=0.3`, `KB_TOP_K=3`, `TTS_SPEED=1.0`) | 1.390 | 1 | 4/5 | Bị cắt lời ở câu ngập ngừng (`0.45s`) làm tách thành 2 lượt |
| 1 | `VAD_STOP_SECS=0.8` | 1.390 | 1 | 4/5 | Giảm cắt lời ở câu dài nhưng câu 1 vẫn tách nhẹ `"Cho em hỏi."` |
| 2 | #1 + `LLM_MAX_TOKENS=150`, `LLM_TEMPERATURE=0.2` | 1.250 | 0 | 5/5 | Không bị cắt lời, latency thấp nhất (`1.250s`), câu trả lời gọn |
| 3 | #2 + `KB_TOP_K=2`, `TTS_SPEED=1.05` | 1.625 | 1 | 4/5 | Độ trễ tăng lên `1.625s`, không ổn định bằng #2 |

```mermaid
xychart-beta
    title "Latency đo thực tế theo cấu hình tuning (giây)"
    x-axis ["#0 baseline", "#1 VAD 0.8", "#2 chốt", "#3 KB 2"]
    y-axis "giây" 0 --> 2.0
    bar [1.390, 1.390, 1.250, 1.625]
```

**Kết luận cấu hình chốt và trade-off:** Chọn **cấu hình #2** (`VAD_STOP_SECS=0.8`, `LLM_MAX_TOKENS=150`, `LLM_TEMPERATURE=0.2`, `KB_TOP_K=3`, `TTS_SPEED=1.0`). Trade-off: tăng `VAD_STOP_SECS` từ `0.2s` lên `0.8s` giúp tránh cắt lời khi người dùng ngập ngừng, đồng thời giảm `LLM_MAX_TOKENS=150` và `LLM_TEMPERATURE=0.2` giúp câu trả lời ngắn gọn hơn và đạt latency tốt nhất (`1.250s`).

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Đạt — 4/4 câu ngoài phạm vi trong E2E đều từ chối lịch sự |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn để làm rõ | Đạt — test `"Cái đó bao nhiêu tiền vậy?"` → bot hỏi lại `"Mình chưa rõ bạn đang hỏi về sản phẩm nào."` |
| Người dùng ngắt lời | Bot dừng phát âm thanh ngay và lắng nghe câu mới (`ALLOW_INTERRUPTIONS=true`) | Đạt — kiểm tra pipeline với `ALLOW_INTERRUPTIONS=true` |
| Provider lỗi 401/429/timeout | `voice-agent check --online` phát hiện và báo lỗi rõ trước khi chạy; TTS Edge timeout thì chuyển sang Google TTS | Đạt — test key sai báo `✗ groq: key bị từ chối (HTTP 401)` và `✗ openai: key bị từ chối (HTTP 401)` |
| LLM gọi sai tên tool | Không để lượt hỏi bị mất | Đã gặp với Qwen trên Groq (2/9 request thử bị 400 `tool call validation failed`) → đổi sang Gemini; lượt chạy thật với Gemini gọi đúng `search_knowledge` |
| Người dùng im lặng lâu | Bot giữ trạng thái chờ, không tự phát ngôn | Đạt — kiểm tra giữ im lặng 5s không phát sinh lượt bot |

## 6. Reproducibility

- **Môi trường:** Python 3.12.10 · `pipecat-ai` 1.18.0 · Windows (PowerShell).
- **Lệnh chạy:** `voice-agent run` (mở `http://localhost:7860/client`).
- **Lệnh thống kê latency:** `voice-agent latency logs/transcript-*.jsonl`.
- **API key:** `GOOGLE_API_KEY` (LLM Gemini) và `GROQ_API_KEY` (STT Whisper); Edge/Google TTS không cần key.
- **Cấu hình chốt:** `STT_PROVIDER=groq` (`whisper-large-v3-turbo`), `LLM_PROVIDER=google` (`gemini-3.6-flash`, `temperature=0.2`, `max_tokens=150`), `TTS_PROVIDER=edge` (`vi-VN-HoaiMyNeural`, `speed=1.0`), `VAD_STOP_SECS=0.8`, `KB_TOP_K=3`, `KB_MIN_SCORE=0.2`.
- **Lưu ý:** các số đo ở mục 4 được đo khi LLM còn là `qwen/qwen3.8-27b` trên Groq, trước khi chuyển sang Gemini.
- **Phương pháp đo:** Do micro phần cứng bị kém chất lượng, toàn bộ các phiên đo CP4/CP5 được thực hiện bằng cách phát luồng âm thanh tiếng Việt 16kHz PCM theo thời gian thực qua đầy đủ pipeline `Silero VAD → Groq STT → Groq LLM → Edge TTS → LatencyObserver`.
