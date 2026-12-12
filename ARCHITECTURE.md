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

Cả 4 cấu hình dùng LLM `gemini-3.6-flash`, STT Groq `whisper-large-v3-turbo`, TTS Edge với
fallback Google. Mỗi cấu hình hỏi cùng 5 câu qua pipeline thật bằng `scripts/voice_harness.py --mode tuning`;
2 câu đầu có khoảng ngập ngừng `0.45s` giữa câu để thử việc bị cắt lời. Mỗi câu chờ bot trả lời
xong rồi mới hỏi câu tiếp. Latency = từ `UserStoppedSpeakingFrame` đến `BotStartedSpeakingFrame`
(`LatencyObserver`), thống kê bằng `voice-agent latency logs/transcript-tune<X>-*.jsonl`.

| # | Thay đổi so với #A | Latency TB (s) | p90 (s) | Số lần bị cắt lời | Đúng / tổng | Transcript |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| A | Cấu hình hiện tại: `VAD_STOP_SECS=0.8`, `KB_TOP_K=3`, `LLM_MAX_TOKENS=150`, `LLM_TEMPERATURE=0.2` | 3.962 | 4.525 | 0 | 5/5 | `transcript-tuneA-3dad4e.jsonl` |
| B | `VAD_STOP_SECS=0.2` | 5.381 | 8.978 | 1 | 5/5 | `transcript-tuneB-155c4c.jsonl` |
| C | `VAD_STOP_SECS=0.5` | 4.869 | 7.700 | 1 | 5/5 | `transcript-tuneC-2cbea2.jsonl` |
| D | `KB_TOP_K=2` | 4.144 | 5.387 | 0 | 5/5 | `transcript-tuneD-62ad9b.jsonl` |

"Đúng / tổng": câu trả lời khớp `knowledge/faq.md` (4 câu trong phạm vi) và từ chối câu giá vàng.
"Bị cắt lời": câu nói bị VAD tách thành 2 lượt user. Ở B, câu trả góp bị tách thành
`"Cửa hàng mình Có hỗ trợ mua trà góp."` + `"Phần trăm không?"`; ở C bị tách thành
`"Cửa hàng mình"` + phần còn lại. Bot vẫn trả lời đúng vì hai lượt được gộp lại trước khi gọi LLM.

```mermaid
xychart-beta
    title "Latency trung bình theo cấu hình (giây, 5 lượt mỗi cấu hình)"
    x-axis ["A VAD 0.8", "B VAD 0.2", "C VAD 0.5", "D top_k 2"]
    y-axis "giây" 0 --> 6
    bar [3.962, 5.381, 4.869, 4.144]
```

**Kết luận:** giữ **cấu hình A**. Giảm `VAD_STOP_SECS` xuống 0.2 hoặc 0.5 làm câu có ngập ngừng
bị tách lượt, mà latency đo được không giảm: A có trung bình và p90 thấp nhất. B và C có một lượt
chậm bất thường (11.4s và 9.5s, cùng câu "sinh viên…"), nên với 5 mẫu mỗi cấu hình, chênh lệch
trung bình giữa các cấu hình chủ yếu do dao động mạng của provider, không đủ để kết luận VAD nhỏ
làm chậm hơn. `KB_TOP_K=2` (D) cho kết quả tương đương A, không có lợi rõ ràng nên giữ 3 để
retrieval có thêm ngữ cảnh. Phần lớn latency còn lại đến từ 2 lần gọi LLM mỗi lượt (gọi tool rồi
trả lời) và TTS dự phòng do Edge TTS thường bị timeout từ mạng hiện tại.

Số đo trước đó với LLM `qwen/qwen3.8-27b` trên Groq (`transcript-tune0..3-*.jsonl`) không dùng
nữa: mỗi phiên chỉ có 1/5 câu được bot trả lời do lỗi gọi tool và giới hạn token của Groq.

## 5. Failure policy

| Tình huống | Hành vi mong muốn | Đã kiểm tra? |
| --- | --- | --- |
| Câu hỏi ngoài tài liệu | Từ chối lịch sự, gợi ý chủ đề khác | Đạt — 4/4 câu ngoài phạm vi trong E2E đều từ chối lịch sự |
| STT nghe sai / câu mơ hồ | Hỏi lại một câu ngắn để làm rõ | Đạt — `scripts/voice_harness.py --mode custom --text "cái đó bao nhiêu tiền vậy"` (`logs/transcript-ambig2-db095a.jsonl`): bot hỏi lại `"Dạ, bạn đang muốn hỏi giá của sản phẩm hoặc dịch vụ nào vậy ạ?…"`. Câu STT sai nặng (vd. `"Dùa bào hành mét mây ngay…"`) thì Gemini vẫn đoán đúng ý và gọi tool (xem `docs/EVALUATION.md`) |
| Người dùng ngắt lời | Bot dừng phát âm thanh ngay và lắng nghe câu mới (`ALLOW_INTERRUPTIONS=true`) | Đạt — phiên demo bằng giọng thật (`logs/transcript-0ccac4b2.jsonl`): nói chen "Cửa hàng mở cửa lúc mấy giờ?" khi bot đang trả lời câu chọn laptop, bot dừng và trả lời câu mới |
| Provider lỗi 401/429/timeout | `voice-agent check --online` phát hiện và báo lỗi rõ trước khi chạy; TTS Edge timeout thì chuyển sang Google TTS | Đạt — chạy `voice-agent check --online` với key giả: `✗ google: key bị từ chối (HTTP 400)`, `✗ groq: key bị từ chối (HTTP 401)`. Edge TTS timeout → chuyển Google TTS, thấy trong log mọi phiên đo |
| LLM gọi sai tên tool | Không để lượt hỏi bị mất | Đã gặp với Qwen trên Groq (2/9 request thử bị 400 `tool call validation failed`) → đổi sang Gemini; lượt chạy thật với Gemini gọi đúng `search_knowledge` |
| Người dùng im lặng lâu | Bot giữ trạng thái chờ, không tự phát ngôn | Đạt — `scripts/voice_harness.py --mode custom --silence 8`: đẩy 8s im lặng vào pipeline, transcript có 0 dòng (bot không phát ngôn) |

## 6. Reproducibility

- **Môi trường:** Python 3.12.10 · `pipecat-ai` 1.18.0 · Windows (PowerShell).
- **Lệnh chạy:** `voice-agent run` (mở `http://localhost:7860/client`).
- **Lệnh thống kê latency:** `voice-agent latency logs/transcript-*.jsonl`.
- **API key:** `GOOGLE_API_KEY` (LLM Gemini) và `GROQ_API_KEY` (STT Whisper); Edge/Google TTS không cần key.
- **Cấu hình chốt:** `STT_PROVIDER=groq` (`whisper-large-v3-turbo`), `LLM_PROVIDER=google` (`gemini-3.6-flash`, `temperature=0.2`, `max_tokens=150`), `TTS_PROVIDER=edge` (`vi-VN-HoaiMyNeural`, `speed=1.0`), `VAD_STOP_SECS=0.8`, `KB_TOP_K=3`, `KB_MIN_SCORE=0.2`.
- **Phương pháp đo (CP4/CP5):** `scripts/voice_harness.py` đọc câu hỏi bằng Google Translate TTS (giọng tổng hợp, 16 kHz PCM) và đẩy theo thời gian thực qua đúng pipeline của `bot.py` (`Silero VAD → Groq STT → Gemini → Edge/Google TTS → LatencyObserver`); STT, LLM, TTS đều gọi provider thật. Đầu vào là giọng tổng hợp, không phải giọng người, nên lỗi STT có thể khác khi nói qua micro. Video demo trong `report/README.md` dùng giọng thật.
