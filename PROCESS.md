# PROCESS: Verba

- **Giai đoạn hiện tại:** 5. Nền móng
- **Việc kế tiếp:** chủ dự án xoá nhánh cũ còn chứa file cấu hình, rồi xác nhận lại điều kiện bí mật của cổng 5
- **Công cụ đi kèm:** Superpowers có, ECC có (31/12/2026)
- **Cập nhật lần cuối:** 01/01/2027

## Các giai đoạn

Trạng thái: `chưa bắt đầu`, `đang làm`, `GO`, `NO-GO`, `WAIVED`. GO cần bằng chứng. WAIVED cần người quyết định và rủi ro đã chấp nhận.

| # | Giai đoạn | Trạng thái | Bằng chứng hoặc rủi ro chấp nhận | Ngày |
|---|---|---|---|---|
| 1 | Khám phá (điểm dừng) | WAIVED | Chủ dự án quyết định. Rủi ro: không kiểm chứng nhu cầu thị trường | 31/12/2026 |
| 2 | Yêu cầu | chưa bắt đầu | | |
| 3 | Giao diện (điểm dừng) | WAIVED | Cùng lý do với giai đoạn 1, chủ dự án có thể rút lại | 31/12/2026 |
| 4 | Kiến trúc | chưa bắt đầu | | |
| 5 | Nền móng | NO-GO | Xem bảng cổng 5 bên dưới; Pha 1 đã merge | 01/01/2027 |
| 6 | Xây dựng | chưa bắt đầu | | |
| 7 | Kiểm thử (điểm dừng) | chưa bắt đầu | | |
| 8 | Sẵn sàng vận hành (điểm dừng) | chưa bắt đầu | | |
| 9 | Phát hành | chưa bắt đầu | | |
| 10 | Theo dõi, sự cố | chưa bắt đầu | | |
| 11 | Bảo trì, ngừng dịch vụ | chưa bắt đầu | | |

## Ghi chú cho giai đoạn hiện tại

Cổng 5 (nền móng): **NO-GO**

| Điều kiện | Bằng chứng | Trạng thái |
|---|---|---|
| CI chặn được thay đổi hỏng | 01/01/2027: đẩy một test cố ý sai lên nhánh tạm, job `backend` báo đỏ, các job khác xanh (lint và test, Postgres thật, frontend, `docker compose up`, quét bí mật) | OK |
| Không có bí mật trong Git | CI quét cây mã hiện tại; chưa xác nhận cho toàn bộ lịch sử và mọi nhánh | THIẾU |
| Người lạ clone về chạy được bằng một lệnh | Đã có `docker-compose.yml`, chưa chạy thử trên máy sạch | THIẾU |

- **Sẽ làm:** cài đặt được, schema, Docker, test và CI.
- **Không làm ở giai đoạn này:** tính năng mới.

## Quyết định và rủi ro đã chấp nhận

| Ngày | Quyết định | Ai | Rủi ro |
|---|---|---|---|
| 31/12/2026 | Miễn cổng 1 và cổng 3: đồ án môn học, nay là dự án trưng bày năng lực | Chủ dự án | Không kiểm chứng nhu cầu thị trường |
