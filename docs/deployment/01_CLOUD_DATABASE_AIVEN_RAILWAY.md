# Hướng Dẫn Triển Khai Cloud Database (Aiven / Railway)
**Người phụ trách:** Thành viên 6 (DevOps, Cloud & Extra APIs)

---

## 1. Mục tiêu
Thiết lập cơ sở dữ liệu MySQL trên môi trường đám mây (Cloud Database) có độ sẵn sàng cao, hỗ trợ kết nối từ xa qua SSL, phục vụ triển khai Back-end trên Render và đảm bảo hệ thống không bị gián đoạn.

---

## 2. Phương án 1: Triển khai trên Aiven for MySQL (Khuyên dùng)
1. Đăng ký tài khoản tại [aiven.io](https://aiven.io) (Được cấp \$300 credit miễn phí).
2. Tạo Service mới:
   - **Service type:** `MySQL` (Phiên bản 8.0 trở lên).
   - **Cloud provider:** `Google Cloud Platform` hoặc `AWS` (Chọn khu vực Singapore `asia-southeast1` để độ trễ thấp nhất về Việt Nam).
   - **Plan:** `Free Tier` hoặc `Startup`.
3. Lấy thông tin kết nối từ Service Overview:
   - **Host:** `mysql-xxxx.aivencloud.com`
   - **Port:** `12345` (Cổng động của Aiven)
   - **User:** `avnadmin`
   - **Password:** Mật khẩu ngẫu nhiên được sinh ra
   - **Database:** `defaultdb` (hoặc tạo mới database `secondhand_marketplace_db`).
4. Tải chứng chỉ SSL `ca.pem` nếu client yêu cầu xác thực chứng chỉ.
5. Import cơ sở dữ liệu:
   ```bash
   mysql -h mysql-xxxx.aivencloud.com -P 12345 -u avnadmin -p secondhand_marketplace_db < database/secondhand_marketplace_db.sql
   mysql -h mysql-xxxx.aivencloud.com -P 12345 -u avnadmin -p secondhand_marketplace_db < database/optimize_and_extra_features.sql
   ```

---

## 3. Phương án 2: Triển khai trên Railway.app
1. Truy cập [railway.app](https://railway.app) và đăng nhập bằng GitHub.
2. Nhấn **New Project** ➔ Chọn **Provision MySQL**.
3. Trong tab **Variables**, sao chép các biến kết nối:
   - `MYSQLHOST`
   - `MYSQLPORT`
   - `MYSQLUSER`
   - `MYSQLPASSWORD`
   - `MYSQLDATABASE`
4. Cập nhật các giá trị tương ứng vào file `.env` của Back-end.

---

## 4. Kiểm tra độ trễ (Latency Test) & Xác thực kết nối
Từ máy cục bộ hoặc máy chủ Render, chạy script kiểm tra:
```bash
python database/backup_db.py
```
Nếu log hiển thị `[+] Kết quả: Hệ thống cơ sở dữ liệu SẴN SÀNG cho Demo!` nghĩa là kết nối Cloud DB đã hoạt động thông suốt.
