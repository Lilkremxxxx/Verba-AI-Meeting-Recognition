# PROCESS: Verba

- **Giai đoạn hiện tại:** 5. Nền móng
- **Việc kế tiếp:** chủ dự án đưa nhánh nền móng lên GitHub và xem lần chạy CI đầu tiên
- **Công cụ đi kèm:** Superpowers có, ECC có (31/12/2026)
- **Cập nhật lần cuối:** 31/12/2026

## Các giai đoạn

Trạng thái: `chưa bắt đầu`, `đang làm`, `GO`, `NO-GO`, `WAIVED`. GO cần bằng chứng. WAIVED cần người quyết định và rủi ro đã chấp nhận.

| # | Giai đoạn | Trạng thái | Bằng chứng hoặc rủi ro chấp nhận | Ngày |
|---|---|---|---|---|
| 1 | Khám phá (điểm dừng) | WAIVED | Chủ dự án quyết định. Rủi ro: không kiểm chứng nhu cầu thị trường | 31/12/2026 |
| 2 | Yêu cầu | chưa bắt đầu | | |
| 3 | Giao diện (điểm dừng) | WAIVED | Cùng lý do với giai đoạn 1, chủ dự án có thể rút lại | 31/12/2026 |
| 4 | Kiến trúc | chưa bắt đầu | | |
| 5 | Nền móng | NO-GO | Xem bảng cổng 5 bên dưới | 31/12/2026 |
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
| CI chặn được thay đổi hỏng | Đã có `.github/workflows/ci.yml`, chưa chạy lần nào trên GitHub và chưa thử chặn một thay đổi cố ý làm hỏng | THIẾU |
| Không có bí mật trong Git | CI quét cây mã hiện tại; chưa xác nhận cho toàn bộ lịch sử và mọi nhánh | THIẾU |
| Người lạ clone về chạy được bằng một lệnh | Đã có `docker-compose.yml`, chưa chạy thử trên máy sạch | THIẾU |

- **Sẽ làm:** cài đặt được, schema, Docker, test và CI.
- **Không làm ở giai đoạn này:** tính năng mới.

## Quyết định và rủi ro đã chấp nhận

| Ngày | Quyết định | Ai | Rủi ro |
|---|---|---|---|
| 31/12/2026 | Miễn cổng 1 và cổng 3: đồ án môn học, nay là dự án trưng bày năng lực | Chủ dự án | Không kiểm chứng nhu cầu thị trường |
