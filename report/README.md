# Báo cáo nộp bài

## Người nộp

- Họ tên và MSSV (hoặc tên nhóm): Lã Quốc Nghị - 2A202603947
- Lớp (L3A / L3B): L3B
- Domain đã chọn: Cửa hàng Công nghệ / Laptop Sao Việt

## Video demo

Dài 1–2 phút, có đủ: một câu trả lời đúng, một câu ngoài phạm vi bị từ chối, một lần ngắt lời bot.
Đặt quyền *Bất kỳ ai có đường liên kết đều xem được*.

Link video: https://drive.google.com/file/d/1vCexjBkRROa1_ZU3Az21CAjUxLJja0rM/view?usp=sharing

## Khai báo sử dụng AI

| Công cụ | Dùng cho phần nào |
| --- | --- |
| Antigravity (AI Coding Assistant) | Hỗ trợ thiết kế bộ FAQ 18 mục, bộ eval 20 câu, cài đặt Bài nâng cao C (`LatencyObserver` + CLI `latency` + unit test), tích hợp Groq STT & Edge TTS, và chạy harness phát âm thanh 16kHz PCM để đo đạc tự động. |
| Claude Code (Claude Opus 5.5) | Chẩn đoán độ trễ và lỗi khi chạy (Qwen gọi sai tên tool, giới hạn token của Groq, Edge TTS timeout), thêm provider LLM `google` (Gemini) cùng test, thêm circuit breaker cho Edge TTS, sửa câu chào bị lặp trong context, cập nhật `ARCHITECTURE.md` cho khớp với code. |
