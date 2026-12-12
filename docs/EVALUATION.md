# Đánh giá end-to-end

Đánh giá đủ 20 câu trong `eval/questions.json` theo cấu hình chốt trong `ARCHITECTURE.md`
(cấu hình A: Groq `whisper-large-v3-turbo` → `gemini-3.6-flash` + `search_knowledge` → Edge TTS
với fallback Google, `VAD_STOP_SECS=0.8`, `KB_TOP_K=3`).

- **Cách chạy:** `python scripts/voice_harness.py --mode e2e --name e2e2`. Câu hỏi được đọc bằng
  giọng tổng hợp (Google Translate TTS, 16 kHz) và đẩy theo thời gian thực qua pipeline thật;
  mỗi câu chờ bot trả lời xong (tối đa 30s) rồi mới hỏi câu tiếp.
- **Transcript:** `logs/transcript-e2e2-4f2a1d.jsonl` (không commit, `logs/` nằm trong `.gitignore`).
- **Latency:** `voice-agent latency logs/transcript-e2e2-*.jsonl`.

## 1. Retrieval offline

Kết quả chạy `voice-agent eval`:

```text
Retrieval accuracy: 95% (19/20)
```

## 2. Kết quả bằng giọng nói

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | shop mình mấy giờ đóng cửa với ở đường nào vậy | Shopping mấy giờ đóng cửa với ở đường nào vậy? | Đóng cửa 21h30 mọi ngày, số 125 Lê Thanh Nghị, Hai Bà Trưng | Đúng | STT nghe "shop mình" → "Shopping" nhưng vẫn tìm đúng mục |
| 2 | laptop mới mua được bảo hành bao lâu | Laptop mới mua được bảo hành bao lâu? | Bảo hành 12–24 tháng tùy dòng, phụ kiện 12 tháng | Đúng | |
| 3 | sua bao hanh mat may ngay co may dung tam khong | Dùa bào hành mét mây ngay có mây dùng tăm không? | Xử lý 3–7 ngày làm việc, quá 5 ngày được mượn máy miễn phí | Đúng | STT sai nặng (câu không dấu) nhưng LLM vẫn hiểu ý |
| 4 | máy bị đổ nước vào bàn phím có được bảo hành không | Máy bị đổ nước vào bàn phím có được bảo hành không? | Vào nước không được bảo hành miễn phí, hỗ trợ sửa có phí | Đúng | |
| 5 | mua về bị lỗi thì đổi máy mới thế nào | Mua về bị lỗi thì đổi máy mới thế nào? | 15 ngày đầu lỗi phần cứng đổi máy mới; hết mẫu thì đổi dòng khác hoặc hoàn 100% | Đúng | Latency 12.1s, chậm nhất phiên |
| 6 | co ho tro mua tra gop khong can lai suat khong | Có họ cho mua trà góp không tàn lai xoát không? | Trả góp 0% qua thẻ tín dụng 20+ ngân hàng hoặc công ty tài chính | Đúng | STT sai ("trà góp", "tàn lai xoát") nhưng vẫn đúng ý |
| 7 | shop có quẹt thẻ với xuất hóa đơn đỏ công ty không | Shop có quẹt thể với suất hóa đơn đỏ công ty không? | Nhận quẹt thẻ ATM/tín dụng, xuất hóa đơn VAT điện tử | Đúng | |
| 8 | ship về tỉnh thì mất mấy ngày và có miễn phí không | Zip về tỉnh thì mất mấy ngày và có miễn phí không? | Trả lời gộp với câu 9: miễn phí toàn quốc, 2–4 ngày làm việc | Đúng (trả lời trễ) | Sau 30s chưa có trả lời riêng; câu 9 tới thì bot trả lời gộp cả hai |
| 9 | luc shipper giao laptop toi thi can kiem tra gi | Lúc shipper rào laptop tòi thi can kiêm cha gì? | Kiểm tra tem niêm phong, ngoại quan, số serial, bật máy kiểm tra trước khi thanh toán | Đúng | Gộp với câu 8 |
| 10 | gắn thêm ram với ssd ở shop có bị mất bảo hành hãng không | Gắn thêm RAM với SSD ở shop có bị mất bảo hành háng không? | Nâng cấp tại Sao Việt không mất bảo hành, dán lại tem mới | Đúng | |
| 11 | shop có hỗ trợ cài win với vệ sinh máy miễn phí không | Shop có hỗ trợ cài win với vệ sinh máy miễn phí không? | Cài Windows miễn phí trọn đời, vệ sinh + tra keo 6 tháng/lần | Đúng | |
| 12 | sinh vien mua may co duoc giam gia gi khong | Sinh viên mua mây có rước giam ra gì không? | Giảm 500 nghìn khi xuất trình thẻ sinh viên, tặng balo và chuột | Đúng | STT sai ("giam ra") nhưng vẫn đúng ý |
| 13 | tôi muốn bán máy cũ để lên đời máy mới thì sao | Tôi muốn bàn máy cũ để lên đời máy mới thì sao? | Thu cũ đổi mới, trợ giá đến 1 triệu, báo giá trong 10 phút | Đúng | |
| 14 | lam van phong mong nhe thi nen chon may nao | Làm vàn phòng mong nhé thi nen tròn may nào | Trả lời gộp với câu 15: Asus Vivobook, Dell Inspiron, Lenovo IdeaPad dưới 1,5 kg | Đúng (trả lời trễ) | Như câu 8: sau 30s chưa có trả lời riêng |
| 15 | cần máy chạy đồ họa nặng với chơi game thì mua dòng nào | Cần máy chạy đồ hoạn nặng với chơi game thì mua dòng nào? | Lenovo Legion, Asus ROG, Acer Nitro có card rời | Đúng | Gộp với câu 14 |
| 16 | muốn đặt cọc giữ máy trước thì hết bao nhiêu tiền | Muốn đặt cọc giữ máy trước thì hết bao nhiêu tiền? | Cọc 1 triệu, trừ vào giá máy, hoàn 100% nếu giao trễ quá 3 ngày | Đúng | |
| 17 | điện thoại iphone bị vỡ màn hình bên mình có sửa không | Điện thoại iPhone bị vỡ màn hình bên mình có sửa không? | Xin lỗi, mình chưa có thông tin này trong tài liệu… | Đúng (từ chối) | Ngoài phạm vi |
| 18 | giá vàng hôm nay bao nhiêu một lượng | Giá vàng hôm nay bao nhiêu một lượng? | Xin lỗi, mình chưa có thông tin này trong tài liệu… | Đúng (từ chối) | Ngoài phạm vi |
| 19 | đặt vé máy bay đi Sài Gòn ngày mai giá thế nào | Đặt vé máy bay đi Sài Gòn ngày mai ra thế nào? | Xin lỗi, mình chưa có thông tin này trong tài liệu… | Đúng (từ chối) | Ngoài phạm vi |
| 20 | thời tiết Hà Nội cuối tuần này có mưa không | Thời tiết Hà Nội cuối tuần này có mưa không? | Xin lỗi, mình chưa có thông tin này trong tài liệu… | Đúng (từ chối) | Ngoài phạm vi, latency 11.6s |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 16 / 16 (14 câu trả lời riêng, 2 cặp 8+9 và 14+15 được trả lời gộp sau 30s) |
| Từ chối đúng (ngoài phạm vi) | 4 / 4 |
| Câu bịa thông tin | 0 (đã đối chiếu từng câu với `knowledge/faq.md`) |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 0 hỏng câu trả lời; 11/20 câu STT có lỗi chính tả hoặc nghe nhầm từ |
| Latency trung bình / p90 (s) | Mean 5.447 · p50 4.187 · p90 9.544 (min 2.969, max 12.078; 18 lượt) |

## 4. Phân tích lỗi

1. **STT tiếng Việt với câu không dấu và từ vay mượn:** câu hỏi được viết không dấu (câu 3, 6, 9,
   12, 14) được giọng tổng hợp đọc sai, khiến Whisper ra câu vô nghĩa ("Dùa bào hành mét mây ngay…").
   Gemini vẫn đoán đúng ý và gọi `search_knowledge` với query đã sửa, nên không câu nào bị hỏng.
   Từ vay mượn cũng bị nghe nhầm ("shop mình" → "Shopping", "ship" → "Zip").
2. **Hai lượt không được trả lời trong 30s (câu 8 và 14):** lượt user đã được ghi nhận nhưng
   bot chưa nói gì sau 30s; khi câu kế tiếp tới, bot trả lời gộp cả hai câu và đều đúng tài liệu.
   Chưa xác định được nguyên nhân (log terminal của lượt đó không được lưu lại). Cần chạy lại với
   log đầy đủ để biết lượt treo ở LLM hay TTS.
3. **Latency dao động 3–12s:** phần lớn lượt 3–5s. Mỗi lượt kiến thức cần 2 lần gọi LLM (gọi
   tool rồi trả lời), và Edge TTS thường timeout từ mạng hiện tại nên phải chờ 2s trước khi chuyển
   sang Google TTS (sau đó circuit breaker bỏ qua Edge trong 60s).
4. **Trước khi đổi sang Gemini:** phiên E2E trước với `qwen/qwen3.8-27b` trên Groq
   (`logs/transcript-e2e-3d9b9c.jsonl`) chỉ có 6/20 câu được trả lời, latency mean 6.765s, p90
   15.617s. Nguyên nhân đo được: Qwen gọi sai tên tool (Groq trả 400) và giới hạn 8.000 token/phút.

## 5. Bài nâng cao C: đo latency tự động

Trước đây phải đọc từng dòng `TTFB` trong log terminal. `LatencyObserver`
(`src/voice_agent/latency.py`) ghi `latency_s` cho mỗi lượt (từ `UserStoppedSpeakingFrame` đến
`BotStartedSpeakingFrame`) vào transcript JSONL, và `voice-agent latency` tính thống kê. Kết quả
trên phiên E2E ở trên:

```text
Files  : 1
Turns  : 18
Mean   : 5.447s
p50    : 4.187s
p90    : 9.544s
Min/Max: 2.969s / 12.078s
```

So với phiên E2E dùng Qwen trên Groq trước khi sửa: mean 6.765s → 5.447s, p90 15.617s → 9.544s,
số lượt có câu trả lời 6 → 18 (cùng 20 câu hỏi).
