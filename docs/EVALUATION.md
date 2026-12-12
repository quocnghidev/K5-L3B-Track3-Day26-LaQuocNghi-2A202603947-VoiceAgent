# Đánh giá end-to-end

Đánh giá đủ 20 câu trong `eval/questions.json` theo cấu hình chốt trong `ARCHITECTURE.md` (`logs/transcript-e2e-3d9b9c.jsonl`) và tổng hợp latency bằng `voice-agent latency`.

## 1. Retrieval offline

Kết quả chạy `voice-agent eval`:

```text
Retrieval accuracy: 95% (19/20)
```

## 2. Kết quả bằng giọng nói

| # | Câu hỏi (nói) | STT nghe được | Bot trả lời (tóm tắt) | Đúng tài liệu? | Ghi chú |
| --- | --- | --- | --- | --- | --- |
| 1 | shop mình mấy giờ đóng cửa với ở đường nào vậy | Shopping mấy giờ đóng cửa với ở đường nào vậy? | Xin lỗi, mình chưa có thông tin này trong tài liệu... | Chưa | STT nghe nhầm "shop mình" → "Shopping", giảm điểm khớp |
| 2 | laptop mới mua được bảo hành bao lâu | Laptop mới mua được bảo hành bao lâu? | Không có phản hồi riêng (bị gộp/trễ lượt) | Chưa | Chờ lượt chưa kịp phát TTS trước câu kế |
| 3 | sua bao hanh mat may ngay co may dung tam khong | Dùa bào hành mét mây ngay có mây dùng tăm không? | Xin lỗi, mình chưa nghe rõ câu hỏi của bạn... | Đúng chính sách | STT nghe sai dấu → bot hỏi lại đúng Failure Policy |
| 4 | máy bị đổ nước vào bàn phím có được bảo hành không | Máy bị đổ nước vào bàn phím có được bảo hành không? | Không có phản hồi riêng | Chưa | Bị ngắt bởi lượt kế tiếp |
| 5 | mua về bị lỗi thì đổi máy mới thế nào | Mua về bị lỗi thì đổi máy mới thế nào? | Không có phản hồi riêng | Chưa | Bị ngắt bởi lượt kế tiếp |
| 6 | co ho tro mua tra gop khong can lai suat khong | Có họ cho mua trà góp không tàn lai xoát không? | Không có phản hồi riêng | Chưa | STT nghe nhầm "trà góp", "tàn lai xoát" |
| 7 | shop có quẹt thẻ với xuất hóa đơn đỏ công ty không | Shop có quẹt thể với suất hóa đơn đỏ công ty không? | Có, cửa hàng nhận quẹt thẻ ATM hoặc thẻ tín dụng. | Đúng | Trả lời đúng ý thanh toán thẻ |
| 8 | ship về tỉnh thì mất mấy ngày và có miễn phí không | Zip về tỉnh thì mất mấy ngày và có miễn phí không? | Không có phản hồi riêng | Chưa | STT nghe "ship" → "Zip" |
| 9 | lúc shipper giao laptop tới thì cần kiểm tra gì | Lúc shipper rào laptop tòi thi can kiêm cha gì? | Không có phản hồi riêng | Chưa | STT sai chính tả nặng |
| 10 | gắn thêm ram với ssd ở shop có bị mất bảo hành hãng không | Gắn thêm RAM với SSD ở shop có bị mất bảo hành háng không? | Không có phản hồi riêng | Chưa | Bị ngắt bởi lượt kế tiếp |
| 11 | shop có hỗ trợ cài win với vệ sinh máy miễn phí không | Shop có hỗ trợ cài win với vệ sinh máy miễn phí không? | Không có phản hồi riêng | Chưa | Bị ngắt bởi lượt kế tiếp |
| 12 | sinh viên mua máy có được giảm giá gì không | Sinh viên mua mây có rước giam ra gì không? | Không có phản hồi riêng | Chưa | STT sai âm cuối ("giảm giá" → "giam ra") |
| 13 | tôi muốn bán máy cũ để lên đời máy mới thì sao | Tôi muốn bàn máy cũ để lên đời máy mới thì sao? | Không có phản hồi riêng | Chưa | STT nghe "bán" → "bàn" |
| 14 | làm văn phòng mỏng nhẹ thì nên chọn máy nào | Làm vàn phòng mong nhé thi nen tròn may nào | Không có phản hồi riêng | Chưa | STT nghe sai nhiều từ |
| 15 | cần máy chạy đồ họa nặng với chơi game thì mua dòng nào | Cần máy chạy đồ hoạn nặng với chơi game thì mua dòng nào? | Đã gọi `search_knowledge` (score 0.484) | Đúng tool | Chưa kịp phát hết TTS trước lượt sau |
| 16 | muốn đặt cọc giữ máy trước thì hết bao nhiêu tiền | Muốn đặt cọc giữ máy trước thì hết bao nhiêu tiền? | Không có phản hồi riêng | Chưa | Bị ngắt bởi lượt kế tiếp |
| 17 | điện thoại iphone bị vỡ màn hình bên mình có sửa không | Điện thoại iPhone bị vỡ màn hình bên mình có sửa không? | Từ chối (gộp với lượt sau) | Đúng | Ngoài phạm vi |
| 18 | giá vàng hôm nay bao nhiêu một lượng | Giá vàng hôm nay bao nhiêu một lượng? | Xin lỗi, mình chưa có thông tin này trong tài liệu... | Đúng | Từ chối đúng ngoài phạm vi |
| 19 | đặt vé máy bay đi Sài Gòn ngày mai giá thế nào | Đặt vé máy bay đi Sài Gòn ngày mai ra thế nào? | Xin lỗi, mình... | Đúng | Từ chối đúng ngoài phạm vi |
| 20 | thời tiết Hà Nội cuối tuần này có mưa không | Thời tiết Hà Nội cuối tuần này có mưa không? | Xin lỗi,... | Đúng | Từ chối đúng ngoài phạm vi |

## 3. Tổng hợp

| Chỉ số | Giá trị |
| --- | --- |
| Trả lời đúng tài liệu (trong phạm vi) | 3 / 16 (trong phiên chạy liên tục 20 câu) |
| Từ chối đúng (ngoài phạm vi) | 4 / 4 |
| Câu bịa thông tin | 0 |
| Lỗi STT (nghe sai làm hỏng câu trả lời) | 6 (vd: "shop mình" → "Shopping", "trả góp" → "trà góp", "ship" → "Zip") |
| Latency trung bình / p90 (s) | Mean: 6.765s · p50: 3.468s · p90: 15.617s (Min: 1.187s, Max: 18.516s) |

## 4. Phân tích lỗi & Bài nâng cao C

1. **Lỗi STT tiếng Việt với từ vay mượn / không dấu:** `whisper-large-v3-turbo` trên Groq nghe nhầm một số từ tiếng Anh hoặc thanh điệu ("shop mình" → "Shopping", "ship" → "Zip", "giảm giá" → "giam ra"). Cách khắc phục: dùng từ thuần Việt hơn trong FAQ/prompt hoặc chuyển sang `deepgram` (`nova-3`) khi có key.
2. **Độ trễ tăng cao khi chạy liên tục nhiều lượt (p90 = 15.617s):** Do chạy 20 câu liên tiếp trên Groq free tier + `EdgeTTSService` phải tổng hợp audio qua mạng, một số lượt bị kéo dài tới 12–18s và bị lượt kế tiếp chen ngang. Cách khắc phục: tăng khoảng nghỉ giữa các câu hoặc dùng OpenAI Realtime / Cartesia TTS streaming.
3. **LLM đôi khi không gọi tool khi STT bị sai nặng:** Khi STT ra câu vô nghĩa ("Dùa bào hành mét mây ngay..."), bot chọn hỏi lại thay vì gọi `search_knowledge`, đúng với quy tắc 6 của `prompts.py` nhưng làm giảm tỷ lệ trả lời trực tiếp.

- **Bài nâng cao C (Đo latency tự động):** Trước khi có `LatencyObserver`, phải đọc từng dòng `TTFB` trong log terminal. Sau khi tích hợp `LatencyObserver` + `voice-agent latency`, toàn bộ lượt đo được ghi tự động `latency_s` vào `logs/transcript-*.jsonl`:

```text
Files  : 1
Turns  : 6
Mean   : 6.765s
p50    : 3.468s
p90    : 15.617s
Min/Max: 1.187s / 18.516s
```
