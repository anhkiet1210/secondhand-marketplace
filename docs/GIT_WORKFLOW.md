# Quy tắc Làm việc với Git & GitHub

## 1. Cấu trúc nhánh
- `main`: Nhánh chạy chính thức (Production). Chỉ merge từ `develop` khi release.
- `develop`: Nhánh gộp code chính hàng ngày.
- Nhánh tính năng: `feature/<ten-tinh-nang>` (Ví dụ: `feature/login-api`, `feature/fe-setup`)
- Nhánh sửa lỗi: `bugfix/<ten-loi>` (Ví dụ: `bugfix/cart-calc-error`)
- Nhánh hạ tầng/tài liệu: `chore/<ten-task>` (Ví dụ: `chore/project-foundation`)

## 2. Quy tắc đặt tên commit
Bắt buộc dùng các tiền tố sau khi gõ `git commit -m "<type>: <mô tả>"`:
- `feat:` Thêm chức năng mới (Ví dụ: `feat: add product search api`)
- `fix:` Sửa lỗi (Ví dụ: `fix: correct jwt expiration logic`)
- `ui:` Cập nhật giao diện (Ví dụ: `ui: update navbar responsive`)
- `docs:` Viết/sửa tài liệu (Ví dụ: `docs: update SRS requirement`)
- `chore:` Cấu hình hệ thống, cài thư viện (Ví dụ: `chore: add flask-cors dependency`)

## 3. Quy trình tạo Pull Request (PR)
1. Luôn kéo code mới nhất về trước khi code: `git checkout develop` -> `git pull origin develop`
2. Tạo nhánh riêng từ `develop`: `git checkout -b feature/ten-feature`
3. Sau khi hoàn tất và test local thành công: `git push origin feature/ten-feature`
4. Lên GitHub tạo Pull Request xin merge vào nhánh **`develop`**.
5. Tag **TV1** hoặc người review tương ứng vào chấp thuận (Approve). Không tự ý Merge.