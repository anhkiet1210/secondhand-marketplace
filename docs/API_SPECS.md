# API Specifications - Secondhand Marketplace

## 1. Tổng quan

- Dự án: Ứng dụng mua bán đồ cũ.
- Backend: Python Flask.
- Database: MySQL.
- API sử dụng HTTP và dữ liệu JSON.
- Base URL khi phát triển: `http://localhost:5000/api/v1`.
- Encoding: UTF-8.
- Ngày tháng: ISO 8601.
- API yêu cầu xác thực sử dụng JWT trong header `Authorization: Bearer <token>`.

## 2. Quy ước chung

### HTTP Methods

| Method | Ý nghĩa |
|---|---|
| GET | Lấy dữ liệu |
| POST | Tạo dữ liệu mới |
| PUT | Thay thế/cập nhật toàn bộ tài nguyên |
| PATCH | Cập nhật một phần tài nguyên |
| DELETE | Xóa tài nguyên |

### Quy ước endpoint

- Dùng danh từ số nhiều, chữ thường: `/products`, `/categories`.
- ID là số nguyên dương.
- Tham số lọc và phân trang truyền qua query string.
- Giá sản phẩm không được âm.
- Dữ liệu đầu vào phải được kiểm tra trước khi lưu vào database.

## 3. API Sản phẩm (Products)

| Method | Endpoint | Mô tả | Quyền |
|---|---|---|---|
| GET | `/products` | Danh sách sản phẩm, phân trang | Guest/User |
| GET | `/products/{id}` | Chi tiết sản phẩm | Guest/User |
| POST | `/products` | Đăng bán sản phẩm | User |
| PATCH | `/products/{id}` | Cập nhật sản phẩm | Chủ sở hữu/Admin |
| DELETE | `/products/{id}` | Xóa sản phẩm | Chủ sở hữu/Admin |

### GET /products

Query parameters:

- `page`: trang hiện tại, mặc định 1.
- `per_page`: số sản phẩm mỗi trang, mặc định 20, tối đa 100.
- `keyword`: tìm kiếm theo tên sản phẩm.
- `category_id`: lọc theo danh mục.
- `min_price`, `max_price`: khoảng giá.
- `sort`: sắp xếp, ví dụ `newest` hoặc `price_asc`.

Ví dụ: `GET /api/v1/products?page=1&per_page=20&category_id=2&min_price=100000&max_price=500000`

### GET /products/{id}

Trả về thông tin chi tiết của một sản phẩm. Nếu ID không tồn tại, trả về `404 NOT_FOUND`.

### POST /products

Yêu cầu đăng nhập. Dữ liệu gồm:

- `name`: bắt buộc, tên sản phẩm.
- `price`: bắt buộc, số không âm.
- `description`: mô tả sản phẩm.
- `condition`: tình trạng sản phẩm.
- `category_id`: ID danh mục hợp lệ.
- `images`: tối đa 3 ảnh.

Ví dụ request JSON (chưa bao gồm file ảnh):

```json
{
  "name": "Giáo trình Lập trình Web",
  "price": 80000,
  "description": "Sách còn tốt",
  "condition": "good",
  "category_id": 2
}
```

Nếu upload ảnh, sử dụng `multipart/form-data` và thống nhất cách gửi các trường dữ liệu với nhóm backend.

## 4. API Danh mục (Categories)

| Method | Endpoint | Mô tả | Quyền |
|---|---|---|---|
| GET | `/categories` | Danh sách danh mục | Guest/User |
| GET | `/categories/{id}` | Chi tiết danh mục | Guest/User |
| POST | `/categories` | Tạo danh mục | Admin |
| PATCH | `/categories/{id}` | Cập nhật danh mục | Admin |
| DELETE | `/categories/{id}` | Xóa danh mục | Admin |

### POST /categories

Ví dụ request:

```json
{
  "name": "Sách",
  "description": "Sách và giáo trình đã qua sử dụng"
}
```

Tên danh mục là bắt buộc. Không tạo danh mục trùng tên. Khi xóa danh mục đang có sản phẩm, cần kiểm tra ràng buộc dữ liệu và thống nhất với nhóm cách xử lý.

## 5. Format response thành công

Các API trả về JSON theo cấu trúc thống nhất:

```json
{
  "success": true,
  "message": "Lấy dữ liệu thành công",
  "data": {},
  "meta": null
}
```

- `success`: trạng thái xử lý.
- `message`: thông báo dễ hiểu.
- `data`: dữ liệu trả về.
- `meta`: thông tin bổ sung, dùng cho phân trang; nếu không cần thì là null.

Ví dụ response danh sách sản phẩm:

```json
{
  "success": true,
  "message": "Lấy danh sách sản phẩm thành công",
  "data": [
    {
      "id": 1,
      "name": "Giáo trình Lập trình Web",
      "price": 80000,
      "category_id": 2,
      "condition": "good"
    }
  ],
  "meta": {
    "page": 1,
    "per_page": 20,
    "total": 1,
    "total_pages": 1
  }
}
```

## 6. Format response lỗi

Cấu trúc lỗi thống nhất:

```json
{
  "success": false,
  "message": "Dữ liệu không hợp lệ",
  "error": {
    "code": "VALIDATION_ERROR",
    "details": {
      "price": "Giá phải lớn hơn hoặc bằng 0"
    }
  }
}
```

### HTTP status và mã lỗi

| HTTP status | Error code | Ý nghĩa |
|---|---|---|
| 400 | BAD_REQUEST | Request không hợp lệ |
| 401 | UNAUTHORIZED | Chưa đăng nhập hoặc JWT không hợp lệ |
| 403 | FORBIDDEN | Không có quyền thực hiện |
| 404 | NOT_FOUND | Không tìm thấy tài nguyên |
| 409 | CONFLICT | Trùng dữ liệu hoặc xung đột |
| 422 | VALIDATION_ERROR | Dữ liệu không vượt qua kiểm tra |
| 500 | INTERNAL_SERVER_ERROR | Lỗi hệ thống |

Không trả về mật khẩu, JWT bí mật, thông tin nhạy cảm hoặc stack trace trong response lỗi.

## 7. Xác thực và phân quyền

- API công khai: xem danh sách và chi tiết sản phẩm, xem danh mục.
- API User: đăng bán và chỉnh sửa sản phẩm thuộc quyền sở hữu.
- API Admin: quản lý danh mục và xử lý nội dung vi phạm.
- JWT gửi qua header `Authorization: Bearer <token>`.
- Backend phải kiểm tra quyền sở hữu và quyền Admin ở phía server.

## 8. Quy ước phân trang

- `page` mặc định bằng 1.
- `per_page` mặc định bằng 20, tối đa 100.
- Tổng số trang được tính từ tổng số bản ghi và `per_page`.
- Tham số phân trang không hợp lệ phải được kiểm tra và trả lỗi theo quy ước chung.

## 9. CORS và bảo mật

- Chỉ cho phép các origin được cấu hình trong môi trường.
- Không bật CORS cho mọi domain trong môi trường production.
- Kiểm tra dữ liệu đầu vào và sử dụng truy vấn database an toàn.
- Các endpoint ghi, sửa, xóa phải xác thực và phân quyền.

## 10. Quy ước triển khai

- Prefix API: `/api/v1`.
- Response sử dụng JSON, trừ endpoint upload file.
- Tất cả lỗi cần tuân theo format tại mục 6.
- Các endpoint, tên trường và kiểu dữ liệu cần được nhóm Frontend/Backend thống nhất trước khi triển khai.
- Đây là đặc tả ban đầu; cần đối chiếu với ERD và mô hình dữ liệu thực tế trước khi chốt chính thức.
