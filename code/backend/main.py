import os

# BẮT BUỘC đặt trước mọi import khác (flask, pymysql, app.database...)
ASYNC_MODE = os.getenv('SOCKETIO_ASYNC_MODE', 'gevent').strip().lower()
if ASYNC_MODE == 'gevent':
    try:
        from gevent import monkey
        monkey.patch_all()
    except ImportError:
        ASYNC_MODE = 'threading'

import datetime
import bcrypt
import jwt
from flask import Flask, jsonify, request
from flask_cors import CORS
from dotenv import load_dotenv
from functools import wraps
from flask_socketio import SocketIO

# 1. Tải các biến môi trường từ tệp .env
load_dotenv()

# 2. Khởi tạo ứng dụng Flask, SocketIO và Connection Pooling (TV6)
from app.database import get_db_connection, get_db_pool, get_db_cursor
from app.config import get_jwt_secret
from app.routes.payment import payment_bp
from app.routes.chat import chat_bp, register_socket_events
from app.services.cloudinary_service import upload_image, delete_image_by_public_id, cleanup_orphan_images

app = Flask(__name__)
CORS(app)

# Cấu hình WebSockets SocketIO cho tính năng Chat thời gian thực
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode=ASYNC_MODE,
    ping_timeout=60,
    ping_interval=25
)
register_socket_events(socketio)

# Đăng ký các Blueprint tính năng phụ (Thanh toán VietQR/VNPAY và Chat Realtime)
app.register_blueprint(payment_bp)
app.register_blueprint(chat_bp)

# Middleware bảo vệ các API yêu cầu đăng nhập
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get('Authorization')

        # Kiểm tra header có tồn tại và đúng chuẩn "Bearer <token>" không
        if not auth_header or not auth_header.startswith('Bearer '):
            return jsonify({"message": "Thiếu token xác thực hoặc sai định dạng Bearer!"}), 401

        token = auth_header.split(" ")[1]
        jwt_secret = get_jwt_secret()
        if not jwt_secret:
            return jsonify({"message": "Thiếu cấu hình JWT_SECRET trên máy chủ!"}), 500

        try:
            # Giải mã token bằng JWT_SECRET
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            current_user = {
                'user_id': payload['user_id'],
                'role': payload['role']
            }
        except jwt.ExpiredSignatureError:
            return jsonify({"message": "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại!"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"message": "Token không hợp lệ!"}), 401

        # Truyền thông tin current_user vào hàm route được bảo vệ
        return f(current_user, *args, **kwargs)

    return decorated


@app.route('/', methods=['GET'])
def home():
    return jsonify({"message": "Secondhand Marketplace API đang hoạt động!"}), 200


@app.route('/api/test-db', methods=['GET'])
def test_db():
    try:
        conn = get_db_connection()
        conn.close()
        return jsonify({
            "status": "success",
            "message": "Kết nối đến secondhand_marketplace_db thành công!"
        }), 200
    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Lỗi kết nối cơ sở dữ liệu: {str(e)}"
        }), 500


# 4. API Đăng ký tài khoản
@app.route('/api/register', methods=['POST'])
def register():
    data = request.get_json()

    # Kiểm tra các trường bắt buộc
    if not data or not data.get('email') or not data.get('password') or not data.get('full_name'):
        return jsonify({"message": "Vui lòng nhập đầy đủ email, mật khẩu và họ tên!"}), 400

    email = data['email'].strip().lower()
    full_name = data['full_name'].strip()
    phone = data.get('phone', '').strip() or None
    password = data['password']

    if len(password) < 6:
        return jsonify({"message": "Mật khẩu phải có ít nhất 6 ký tự!"}), 400

    # Băm mật khẩu bằng bcrypt
    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # Kiểm tra email đã tồn tại chưa
            cursor.execute("SELECT id FROM USERS WHERE email = %s", (email,))
            if cursor.fetchone():
                return jsonify({"message": "Email này đã được đăng ký!"}), 409

            # Thêm người dùng mới vào bảng USERS
            sql = """
                INSERT INTO USERS (email, password_hash, full_name, phone)
                VALUES (%s, %s, %s, %s)
            """
            cursor.execute(sql, (email, hashed_pw, full_name, phone))
            conn.commit()

        return jsonify({"message": "Đăng ký tài khoản thành công!"}), 201

    except Exception as e:
        conn.rollback()
        return jsonify({"message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 5. API Đăng nhập
@app.route('/api/login', methods=['POST'])
def login():
    data = request.get_json()

    if not data or not data.get('email') or not data.get('password'):
        return jsonify({"message": "Vui lòng nhập email và mật khẩu!"}), 400

    email = data['email'].strip().lower()
    password = data['password']
    jwt_secret = get_jwt_secret()

    if not jwt_secret:
        return jsonify({"message": "Thiếu cấu hình JWT_SECRET (hoặc JWT_SECRET_KEY) trên máy chủ!"}), 500

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, email, password_hash, full_name, role, is_active FROM USERS WHERE email = %s",
                (email,)
            )
            user = cursor.fetchone()

            # Xác minh tài khoản và mật khẩu
            if not user or not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
                return jsonify({"message": "Email hoặc mật khẩu không chính xác!"}), 401

            # Kiểm tra tài khoản có bị khóa không
            if not user['is_active']:
                return jsonify({"message": "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ quản trị viên!"}), 403

            # Tạo JWT Token có hiệu lực trong 24 giờ
            payload = {
                'user_id': user['id'],
                'role': user['role'],
                'exp': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24)
            }
            token = jwt.encode(payload, get_jwt_secret(), algorithm="HS256")

            return jsonify({
                "message": "Đăng nhập thành công!",
                "token": token,
                "user": {
                    "id": user['id'],
                    "email": user['email'],
                    "full_name": user['full_name'],
                    "role": user['role']
                }
            }), 200

    except Exception as e:
        return jsonify({"message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 6. API Lấy danh sách toàn bộ danh mục (Công khai)
@app.route('/api/categories', methods=['GET'])
def get_categories():
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, name, slug FROM CATEGORIES ORDER BY id ASC")
            categories = cursor.fetchall()

        return jsonify({
            "status": "success",
            "categories": categories
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Lỗi khi lấy danh sách danh mục: {str(e)}"
        }), 500
    finally:
        conn.close()


# 7. API kiểm tra thông tin người dùng từ Token (Dùng để test @token_required)
@app.route('/api/me', methods=['GET'])
@token_required
def get_current_user(current_user):
    return jsonify({
        "status": "success",
        "message": "Xác thực token thành công!",
        "current_user": current_user
    }), 200


# 8. API Đăng bán sản phẩm mới (Yêu cầu đăng nhập)
@app.route('/api/products', methods=['POST'])
@token_required
def create_product(current_user):
    data = request.get_json()

    if not data:
        return jsonify({"message": "Dữ liệu gửi lên không hợp lệ!"}), 400

    # Lấy dữ liệu từ request
    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    price = data.get('price')
    condition_status = data.get('condition_status', '').strip()
    category_id = data.get('category_id')
    images = data.get('images', [])  # Danh sách URL/object ảnh (tối đa 3)

    # 1. Kiểm tra các trường bắt buộc
    if not title or price is None or not condition_status or not category_id:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: title, price, condition_status và category_id!"
        }), 400

    # 2. Kiểm tra giá bán hợp lệ
    try:
        price_val = float(price)
        if price_val <= 0:
            return jsonify({"message": "Giá sản phẩm phải lớn hơn 0!"}), 400
    except (ValueError, TypeError):
        return jsonify({"message": "Giá sản phẩm phải là một số hợp lệ!"}), 400

    # 3. Kiểm tra tình trạng sản phẩm theo ENUM trong database
    valid_conditions = ['like_new', 'good', 'fair', 'poor']
    if condition_status not in valid_conditions:
        return jsonify({
            "message": f"Tình trạng sản phẩm không hợp lệ! Chỉ chấp nhận: {', '.join(valid_conditions)}"
        }), 400

    # 4. Kiểm tra danh sách hình ảnh (Tối đa 3 ảnh)
    if not isinstance(images, list) or len(images) == 0:
        return jsonify({"message": "Vui lòng cung cấp ít nhất 1 hình ảnh sản phẩm!"}), 400
    if len(images) > 3:
        return jsonify({"message": "Mỗi sản phẩm chỉ được đăng tối đa 3 hình ảnh!"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # Kiểm tra category_id có tồn tại không
            cursor.execute("SELECT id FROM CATEGORIES WHERE id = %s", (category_id,))
            if not cursor.fetchone():
                return jsonify({"message": "Danh mục sản phẩm không tồn tại!"}), 404

            # Thêm bản ghi vào bảng PRODUCTS (tùy chọn tự duyệt trong demo/test)
            default_status = 'active' if os.getenv('AUTO_APPROVE_PRODUCTS', 'true').lower() == 'true' else 'pending'
            sql_product = """
                INSERT INTO PRODUCTS (seller_id, category_id, title, description, price, condition_status, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
            """
            cursor.execute(sql_product, (
                current_user['user_id'],
                category_id,
                title,
                description,
                price_val,
                condition_status,
                default_status
            ))

            # Lấy ID của sản phẩm vừa được tạo
            product_id = cursor.lastrowid

            # Thêm danh sách ảnh vào bảng PRODUCT_IMAGES (kèm public_id để dọn dẹp Cloudinary)
            sql_image = """
                INSERT INTO PRODUCT_IMAGES (product_id, image_url, public_id, sort_order)
                VALUES (%s, %s, %s, %s)
            """
            for index, img in enumerate(images):
                if isinstance(img, dict):
                    image_url = (img.get('url') or img.get('image_url') or '').strip()
                    public_id = img.get('public_id')
                elif isinstance(img, str):
                    image_url = img.strip()
                    public_id = None
                else:
                    continue

                if image_url:
                    cursor.execute(sql_image, (product_id, image_url, public_id, index))

            conn.commit()

        success_msg = (
            "Đăng bán sản phẩm thành công!"
            if default_status == 'active'
            else "Đăng bán sản phẩm thành công! Sản phẩm đang ở trạng thái chờ duyệt (pending)."
        )
        return jsonify({
            "status": "success",
            "message": success_msg,
            "product_id": product_id
        }), 201

    except Exception as e:
        conn.rollback()
        return jsonify({
            "status": "error",
            "message": f"Lỗi hệ thống khi đăng sản phẩm: {str(e)}"
        }), 500
    finally:
        conn.close()


# 9. API Lấy danh sách và tìm kiếm sản phẩm (Công khai)
@app.route('/api/products', methods=['GET'])
def get_products():
    # Lấy các tham số lọc từ URL (Query Parameters)
    search_query = request.args.get('q', '').strip()
    category_id = request.args.get('category_id', type=int)
    condition = request.args.get('condition', '').strip()
    sort_by = request.args.get('sort', 'newest').strip()
    page = request.args.get('page', default=1, type=int)
    limit = request.args.get('limit', default=12, type=int)

    if page < 1:
        page = 1
    if limit < 1 or limit > 50:
        limit = 12
    offset = (page - 1) * limit

    # Xây dựng câu điều kiện WHERE động
    conditions = ["p.status = 'active'"]
    params = []

    if search_query:
        conditions.append("p.title LIKE %s")
        params.append(f"%{search_query}%")

    if category_id:
        conditions.append("p.category_id = %s")
        params.append(category_id)

    if condition in ['like_new', 'good', 'fair', 'poor']:
        conditions.append("p.condition_status = %s")
        params.append(condition)

    where_clause = " WHERE " + " AND ".join(conditions)

    # Xử lý sắp xếp (p.id làm tiêu chí phụ để thứ tự ổn định khi phân trang)
    order_map = {
        'newest': 'p.created_at DESC, p.id DESC',
        'price_asc': 'p.price ASC, p.id DESC',
        'price_desc': 'p.price DESC, p.id DESC'
    }
    order_clause = f" ORDER BY {order_map.get(sort_by, order_map['newest'])}"

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 1. Đếm tổng số sản phẩm thỏa điều kiện (để Frontend làm phân trang)
            count_sql = f"SELECT COUNT(*) AS total FROM PRODUCTS p {where_clause}"
            cursor.execute(count_sql, tuple(params))
            total_items = cursor.fetchone()['total']

            # 2. Truy vấn danh sách sản phẩm kèm ảnh bìa, danh mục và tên người bán
            sql = f"""
                SELECT 
                    p.id,
                    p.title,
                    p.price,
                    p.condition_status,
                    p.created_at,
                    c.id AS category_id,
                    c.name AS category_name,
                    u.id AS seller_id,
                    u.full_name AS seller_name,
                    pi.image_url AS thumbnail
                FROM PRODUCTS p
                LEFT JOIN CATEGORIES c ON p.category_id = c.id
                JOIN USERS u ON p.seller_id = u.id
                LEFT JOIN PRODUCT_IMAGES pi ON p.id = pi.product_id AND pi.sort_order = 0
                {where_clause}
                {order_clause}
                LIMIT %s OFFSET %s
            """
            query_params = params + [limit, offset]
            cursor.execute(sql, tuple(query_params))
            products = cursor.fetchall()

            # Chuyển đổi kiểu Decimal và datetime sang định dạng chuẩn JSON
            for item in products:
                item['price'] = float(item['price'])
                if item['created_at']:
                    item['created_at'] = item['created_at'].isoformat()

        total_pages = (total_items + limit - 1) // limit

        return jsonify({
            "status": "success",
            "pagination": {
                "page": page,
                "limit": limit,
                "total_items": total_items,
                "total_pages": total_pages
            },
            "products": products
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Lỗi khi lấy danh sách sản phẩm: {str(e)}"
        }), 500
    finally:
        conn.close()


# 10. API Lấy thông tin chi tiết một sản phẩm (Công khai)
@app.route('/api/products/<int:product_id>', methods=['GET'])
def get_product_detail(product_id):
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 1. Truy vấn thông tin sản phẩm, danh mục và người bán
            sql = """
                SELECT 
                    p.id,
                    p.title,
                    p.description,
                    p.price,
                    p.condition_status,
                    p.status,
                    p.created_at,
                    c.id AS category_id,
                    c.name AS category_name,
                    c.slug AS category_slug,
                    u.id AS seller_id,
                    u.full_name AS seller_name,
                    u.phone AS seller_phone,
                    u.created_at AS seller_joined_at
                FROM PRODUCTS p
                LEFT JOIN CATEGORIES c ON p.category_id = c.id
                JOIN USERS u ON p.seller_id = u.id
                WHERE p.id = %s AND p.status IN ('active', 'reserved', 'sold')
            """
            cursor.execute(sql, (product_id,))
            row = cursor.fetchone()

            if not row:
                return jsonify({
                    "status": "error",
                    "message": "Không tìm thấy sản phẩm hoặc sản phẩm chưa được hiển thị!"
                }), 404

            # 2. Truy vấn toàn bộ danh sách ảnh của sản phẩm
            cursor.execute(
                """
                SELECT id, image_url, sort_order 
                FROM PRODUCT_IMAGES 
                WHERE product_id = %s 
                ORDER BY sort_order ASC
                """,
                (product_id,)
            )
            images = cursor.fetchall()

            # 3. Tổ chức lại cấu trúc JSON trả về
            product_detail = {
                "id": row['id'],
                "title": row['title'],
                "description": row['description'],
                "price": float(row['price']),
                "condition_status": row['condition_status'],
                "status": row['status'],
                "created_at": row['created_at'].isoformat() if row['created_at'] else None,
                "category": {
                    "id": row['category_id'],
                    "name": row['category_name'],
                    "slug": row['category_slug']
                },
                "seller": {
                    "id": row['seller_id'],
                    "full_name": row['seller_name'],
                    "phone": row['seller_phone'],
                    "joined_at": row['seller_joined_at'].isoformat() if row['seller_joined_at'] else None
                },
                "images": images
            }

        return jsonify({
            "status": "success",
            "product": product_detail
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Lỗi khi lấy chi tiết sản phẩm: {str(e)}"
        }), 500
    finally:
        conn.close()


# 11. API Thêm sản phẩm vào giỏ hàng
@app.route('/api/cart', methods=['POST'])
@token_required
def add_to_cart(current_user):
    data = request.get_json()
    product_id = data.get('product_id') if data else None

    if not product_id:
        return jsonify({"message": "Vui lòng cung cấp product_id!"}), 400

    user_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 1. Kiểm tra sản phẩm tồn tại và trạng thái 'active'
            cursor.execute(
                "SELECT id, seller_id, status FROM PRODUCTS WHERE id = %s",
                (product_id,)
            )
            product = cursor.fetchone()

            if not product:
                return jsonify({"message": "Sản phẩm không tồn tại!"}), 404

            if product['status'] != 'active':
                return jsonify({"message": "Sản phẩm này hiện không khả dụng để mua!"}), 400

            # 2. Chặn người bán tự mua sản phẩm của mình
            if product['seller_id'] == user_id:
                return jsonify({"message": "Bạn không thể tự thêm sản phẩm của chính mình vào giỏ hàng!"}), 400

            # 3. Kiểm tra trùng lặp trong giỏ hàng
            cursor.execute(
                "SELECT id FROM CART_ITEMS WHERE user_id = %s AND product_id = %s",
                (user_id, product_id)
            )
            if cursor.fetchone():
                return jsonify({"message": "Sản phẩm này đã có trong giỏ hàng của bạn!"}), 409

            # 4. Thêm vào giỏ hàng
            cursor.execute(
                "INSERT INTO CART_ITEMS (user_id, product_id) VALUES (%s, %s)",
                (user_id, product_id)
            )
            conn.commit()

        return jsonify({
            "status": "success",
            "message": "Đã thêm sản phẩm vào giỏ hàng!"
        }), 201

    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 12. API Xem giỏ hàng hiện tại
@app.route('/api/cart', methods=['GET'])
@token_required
def get_cart(current_user):
    user_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            sql = """
                SELECT 
                    ci.id AS cart_item_id,
                    ci.added_at,
                    p.id AS product_id,
                    p.title,
                    p.price,
                    p.condition_status,
                    p.status AS product_status,
                    u.id AS seller_id,
                    u.full_name AS seller_name,
                    pi.image_url AS thumbnail
                FROM CART_ITEMS ci
                JOIN PRODUCTS p ON ci.product_id = p.id
                JOIN USERS u ON p.seller_id = u.id
                LEFT JOIN PRODUCT_IMAGES pi ON p.id = pi.product_id AND pi.sort_order = 0
                WHERE ci.user_id = %s
                ORDER BY ci.added_at DESC
            """
            cursor.execute(sql, (user_id,))
            items = cursor.fetchall()

            total_amount = 0.0
            for item in items:
                item['price'] = float(item['price'])
                if item['added_at']:
                    item['added_at'] = item['added_at'].isoformat()
                if item['product_status'] == 'active':
                    total_amount += item['price']

        return jsonify({
            "status": "success",
            "total_items": len(items),
            "total_amount": total_amount,
            "items": items
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi khi lấy giỏ hàng: {str(e)}"}), 500
    finally:
        conn.close()


# 13. API Xóa một sản phẩm khỏi giỏ hàng
@app.route('/api/cart/<int:product_id>', methods=['DELETE'])
@token_required
def remove_from_cart(current_user, product_id):
    user_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "DELETE FROM CART_ITEMS WHERE user_id = %s AND product_id = %s",
                (user_id, product_id)
            )
            conn.commit()

            if cursor.rowcount == 0:
                return jsonify({"message": "Sản phẩm không có trong giỏ hàng!"}), 404

        return jsonify({
            "status": "success",
            "message": "Đã xóa sản phẩm khỏi giỏ hàng!"
        }), 200

    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 14. API Tạo đơn hàng từ giỏ hàng (Tự động tách đơn theo từng seller_id)
@app.route('/api/orders', methods=['POST'])
@token_required
def create_order(current_user):
    data = request.get_json() or {}
    shipping_name = data.get('shipping_name', '').strip()
    shipping_phone = data.get('shipping_phone', '').strip()
    shipping_address = data.get('shipping_address', '').strip()

    if not shipping_name or not shipping_phone or not shipping_address:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: shipping_name, shipping_phone và shipping_address!"
        }), 400

    buyer_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 1. Lấy sản phẩm trong giỏ và khóa dòng dữ liệu (FOR UPDATE) chống tranh chấp
            sql_cart = """
                SELECT p.id, p.title, p.price, p.status, p.seller_id
                FROM CART_ITEMS ci
                JOIN PRODUCTS p ON ci.product_id = p.id
                WHERE ci.user_id = %s
                FOR UPDATE
            """
            cursor.execute(sql_cart, (buyer_id,))
            cart_products = cursor.fetchall()

            if not cart_products:
                return jsonify({"message": "Giỏ hàng của bạn đang trống!"}), 400

            # 2. Kiểm tra tính khả dụng và gom nhóm sản phẩm theo từng seller_id
            orders_by_seller = {}
            for prod in cart_products:
                if prod['status'] != 'active':
                    conn.rollback()
                    return jsonify({
                        "message": f"Sản phẩm '{prod['title']}' vừa có người khác đặt mua. Vui lòng xóa khỏi giỏ hàng!"
                    }), 409
                if prod['seller_id'] == buyer_id:
                    conn.rollback()
                    return jsonify({
                        "message": f"Bạn không thể mua sản phẩm '{prod['title']}' của chính mình!"
                    }), 400

                sid = prod['seller_id']
                if sid not in orders_by_seller:
                    orders_by_seller[sid] = []
                orders_by_seller[sid].append(prod)

            # 3. Tạo đơn hàng riêng cho từng người bán
            sql_order = """
                INSERT INTO ORDERS (
                    buyer_id, seller_id, total_amount, status,
                    shipping_name, shipping_phone, shipping_address
                )
                VALUES (%s, %s, %s, 'pending', %s, %s, %s)
            """
            sql_order_item = """
                INSERT INTO ORDER_ITEMS (order_id, product_id, title_snapshot, price_snapshot)
                VALUES (%s, %s, %s, %s)
            """
            sql_update_product = "UPDATE PRODUCTS SET status = 'sold' WHERE id = %s"

            created_orders = []
            for seller_id, seller_items in orders_by_seller.items():
                seller_total = sum(float(item['price']) for item in seller_items)

                cursor.execute(sql_order, (
                    buyer_id,
                    seller_id,
                    seller_total,
                    shipping_name,
                    shipping_phone,
                    shipping_address
                ))
                order_id = cursor.lastrowid

                for prod in seller_items:
                    cursor.execute(sql_order_item, (
                        order_id,
                        prod['id'],
                        prod['title'],
                        prod['price']
                    ))
                    cursor.execute(sql_update_product, (prod['id'],))

                created_orders.append({
                    "order_id": order_id,
                    "seller_id": seller_id,
                    "total_amount": seller_total,
                    "status": "pending"
                })

            # 4. Làm trống giỏ hàng của người mua
            cursor.execute("DELETE FROM CART_ITEMS WHERE user_id = %s", (buyer_id,))

            conn.commit()

        return jsonify({
            "status": "success",
            "message": f"Đặt hàng thành công ({len(created_orders)} đơn hàng)!",
            "orders": created_orders
        }), 201

    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi khi tạo đơn hàng: {str(e)}"}), 500
    finally:
        conn.close()


# 15. API Xem lịch sử đơn hàng của người mua
@app.route('/api/orders', methods=['GET'])
@token_required
def get_my_orders(current_user):
    buyer_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            # 1. Lấy danh sách đơn hàng kèm tên người bán
            cursor.execute(
                """
                SELECT 
                    o.id,
                    o.seller_id,
                    u.full_name AS seller_name,
                    o.total_amount,
                    o.status,
                    o.shipping_name,
                    o.shipping_phone,
                    o.shipping_address,
                    o.created_at
                FROM ORDERS o
                JOIN USERS u ON o.seller_id = u.id
                WHERE o.buyer_id = %s
                ORDER BY o.created_at DESC
                """,
                (buyer_id,)
            )
            orders = cursor.fetchall()

            # 2. Lấy chi tiết sản phẩm (snapshot) thuộc từng đơn hàng
            for order in orders:
                order['total_amount'] = float(order['total_amount'])
                if order['created_at']:
                    order['created_at'] = order['created_at'].isoformat()

                cursor.execute(
                    """
                    SELECT 
                        oi.id,
                        oi.product_id,
                        oi.title_snapshot,
                        oi.price_snapshot,
                        pi.image_url AS thumbnail
                    FROM ORDER_ITEMS oi
                    LEFT JOIN PRODUCT_IMAGES pi ON oi.product_id = pi.product_id AND pi.sort_order = 0
                    WHERE oi.order_id = %s
                    """,
                    (order['id'],)
                )
                items = cursor.fetchall()
                for item in items:
                    item['price_snapshot'] = float(item['price_snapshot'])
                order['items'] = items

        return jsonify({
            "status": "success",
            "orders": orders
        }), 200

    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi khi lấy lịch sử đơn hàng: {str(e)}"}), 500
    finally:
        conn.close()


# 16. API Lấy danh sách sản phẩm do chính người dùng đăng bán (Seller)
@app.route('/api/seller/products', methods=['GET'])
@token_required
def get_seller_products(current_user):
    seller_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            sql = """
                SELECT 
                    p.id,
                    p.title,
                    p.price,
                    p.condition_status,
                    p.status,
                    p.created_at,
                    c.name AS category_name,
                    pi.image_url AS thumbnail
                FROM PRODUCTS p
                LEFT JOIN CATEGORIES c ON p.category_id = c.id
                LEFT JOIN PRODUCT_IMAGES pi ON p.id = pi.product_id AND pi.sort_order = 0
                WHERE p.seller_id = %s
                ORDER BY p.created_at DESC
            """
            cursor.execute(sql, (seller_id,))
            products = cursor.fetchall()

            for item in products:
                item['price'] = float(item['price'])
                if item['created_at']:
                    item['created_at'] = item['created_at'].isoformat()

        return jsonify({
            "status": "success",
            "products": products
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi khi tải tin đăng: {str(e)}"}), 500
    finally:
        conn.close()


# 17. API Ẩn / Hiện lại tin đăng của người bán
@app.route('/api/seller/products/<int:product_id>/visibility', methods=['PATCH'])
@token_required
def toggle_product_visibility(current_user, product_id):
    seller_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, status FROM PRODUCTS WHERE id = %s AND seller_id = %s",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                return jsonify({"message": "Không tìm thấy tin đăng của bạn!"}), 404

            if product['status'] not in ['active', 'hidden']:
                return jsonify({
                    "message": "Chỉ có thể ẩn hoặc hiện lại các tin đang bán (active) hoặc đang ẩn (hidden)!"
                }), 400

            new_status = 'hidden' if product['status'] == 'active' else 'active'
            cursor.execute(
                "UPDATE PRODUCTS SET status = %s WHERE id = %s",
                (new_status, product_id)
            )
            conn.commit()

        msg = "Đã ẩn tin đăng khỏi chợ!" if new_status == 'hidden' else "Đã hiển thị lại tin đăng!"
        return jsonify({
            "status": "success",
            "message": msg,
            "new_status": new_status
        }), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 18. API Lấy danh sách đơn hàng khách đặt của người bán (Seller)
@app.route('/api/seller/orders', methods=['GET'])
@token_required
def get_seller_orders(current_user):
    seller_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT 
                    o.id,
                    o.buyer_id,
                    u.full_name AS buyer_name,
                    u.email AS buyer_email,
                    o.total_amount,
                    o.status,
                    o.shipping_name,
                    o.shipping_phone,
                    o.shipping_address,
                    o.created_at
                FROM ORDERS o
                JOIN USERS u ON o.buyer_id = u.id
                WHERE o.seller_id = %s
                ORDER BY o.created_at DESC
                """,
                (seller_id,)
            )
            orders = cursor.fetchall()

            for order in orders:
                order['total_amount'] = float(order['total_amount'])
                if order['created_at']:
                    order['created_at'] = order['created_at'].isoformat()

                cursor.execute(
                    """
                    SELECT 
                        oi.id,
                        oi.product_id,
                        oi.title_snapshot,
                        oi.price_snapshot,
                        pi.image_url AS thumbnail
                    FROM ORDER_ITEMS oi
                    LEFT JOIN PRODUCT_IMAGES pi ON oi.product_id = pi.product_id AND pi.sort_order = 0
                    WHERE oi.order_id = %s
                    """,
                    (order['id'],)
                )
                items = cursor.fetchall()
                for item in items:
                    item['price_snapshot'] = float(item['price_snapshot'])
                order['items'] = items

        return jsonify({
            "status": "success",
            "orders": orders
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi khi tải đơn bán: {str(e)}"}), 500
    finally:
        conn.close()


# 19. API Cập nhật trạng thái đơn hàng (Xác nhận / Hoàn thành / Hủy đơn)
@app.route('/api/orders/<int:order_id>/status', methods=['PATCH'])
@token_required
def update_order_status(current_user, order_id):
    data = request.get_json() or {}
    new_status = data.get('status', '').strip()
    user_id = current_user['user_id']

    if new_status not in ['confirmed', 'completed', 'cancelled']:
        return jsonify({"message": "Trạng thái cập nhật không hợp lệ!"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, buyer_id, seller_id, status FROM ORDERS WHERE id = %s FOR UPDATE",
                (order_id,)
            )
            order = cursor.fetchone()

            if not order:
                return jsonify({"message": "Không tìm thấy đơn hàng!"}), 404

            is_seller = (order['seller_id'] == user_id)
            is_buyer = (order['buyer_id'] == user_id)

            if not is_seller and not is_buyer:
                return jsonify({"message": "Bạn không có quyền thao tác trên đơn hàng này!"}), 403

            current_status = order['status']
            if current_status in ['completed', 'cancelled']:
                return jsonify({"message": "Đơn hàng đã kết thúc, không thể thay đổi trạng thái!"}), 400

            # Phân quyền chuyển trạng thái
            if is_buyer and not is_seller:
                if new_status != 'cancelled' or current_status != 'pending':
                    return jsonify({"message": "Người mua chỉ có thể hủy đơn khi đơn đang chờ xác nhận!"}), 403

            if is_seller:
                if new_status == 'confirmed' and current_status != 'pending':
                    return jsonify({"message": "Chỉ có thể xác nhận đơn đang chờ xử lý!"}), 400
                if new_status == 'completed' and current_status not in ['pending', 'confirmed']:
                    return jsonify({"message": "Không thể hoàn tất đơn hàng ở trạng thái hiện tại!"}), 400

            # Cập nhật trạng thái đơn hàng
            cursor.execute(
                "UPDATE ORDERS SET status = %s WHERE id = %s",
                (new_status, order_id)
            )

            # Nếu hủy đơn -> khôi phục trạng thái 'active' cho các sản phẩm trong đơn
            if new_status == 'cancelled':
                cursor.execute("SELECT product_id FROM ORDER_ITEMS WHERE order_id = %s", (order_id,))
                order_items = cursor.fetchall()
                for item in order_items:
                    cursor.execute(
                        "UPDATE PRODUCTS SET status = 'active' WHERE id = %s",
                        (item['product_id'],)
                    )

            conn.commit()

        status_labels = {
            'confirmed': 'Đã xác nhận đơn hàng!',
            'completed': 'Đơn hàng đã hoàn thành!',
            'cancelled': 'Đã hủy đơn hàng và mở bán lại sản phẩm!'
        }
        return jsonify({
            "status": "success",
            "message": status_labels[new_status]
        }), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi cập nhật đơn hàng: {str(e)}"}), 500
    finally:
        conn.close()


# 20. API Lấy danh sách tin đăng chờ duyệt dành cho Quản trị viên (Admin)
@app.route('/api/admin/products', methods=['GET'])
@token_required
def get_admin_products(current_user):
    if current_user.get('role') != 'admin':
        return jsonify({"message": "Chức năng này chỉ dành cho Quản trị viên (Admin)!"}), 403

    status_filter = request.args.get('status', 'pending').strip()
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            where_clause = ""
            params = []
            if status_filter and status_filter != 'all':
                where_clause = "WHERE p.status = %s"
                params.append(status_filter)

            sql = f"""
                SELECT 
                    p.id,
                    p.title,
                    p.description,
                    p.price,
                    p.condition_status,
                    p.status,
                    p.created_at,
                    c.name AS category_name,
                    u.full_name AS seller_name,
                    u.email AS seller_email,
                    pi.image_url AS thumbnail
                FROM PRODUCTS p
                LEFT JOIN CATEGORIES c ON p.category_id = c.id
                JOIN USERS u ON p.seller_id = u.id
                LEFT JOIN PRODUCT_IMAGES pi ON p.id = pi.product_id AND pi.sort_order = 0
                {where_clause}
                ORDER BY p.created_at ASC
            """
            cursor.execute(sql, tuple(params))
            products = cursor.fetchall()

            for item in products:
                item['price'] = float(item['price'])
                if item['created_at']:
                    item['created_at'] = item['created_at'].isoformat()

        return jsonify({
            "status": "success",
            "products": products
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi tải danh sách duyệt tin: {str(e)}"}), 500
    finally:
        conn.close()


# 21. API Duyệt hoặc Từ chối tin đăng (Admin)
@app.route('/api/admin/products/<int:product_id>/status', methods=['PATCH'])
@token_required
def moderate_product(current_user, product_id):
    if current_user.get('role') != 'admin':
        return jsonify({"message": "Chức năng này chỉ dành cho Quản trị viên (Admin)!"}), 403

    data = request.get_json() or {}
    new_status = data.get('status', '').strip()

    if new_status not in ['active', 'rejected']:
        return jsonify({"message": "Trạng thái duyệt chỉ chấp nhận 'active' hoặc 'rejected'!"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT id, title FROM PRODUCTS WHERE id = %s", (product_id,))
            product = cursor.fetchone()
            if not product:
                return jsonify({"message": "Không tìm thấy sản phẩm!"}), 404

            cursor.execute(
                "UPDATE PRODUCTS SET status = %s WHERE id = %s",
                (new_status, product_id)
            )
            conn.commit()

        msg = f"Đã duyệt hiển thị '{product['title']}'!" if new_status == 'active' else f"Đã từ chối tin '{product['title']}'!"
        return jsonify({
            "status": "success",
            "message": msg
        }), 200
    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi khi duyệt tin: {str(e)}"}), 500
    finally:
        conn.close()


# 22. API Upload hình ảnh sản phẩm lên Cloudinary (Yêu cầu đăng nhập)
@app.route('/api/upload', methods=['POST'])
@token_required
def upload_images(current_user):
    if 'images' not in request.files:
        return jsonify({"message": "Không tìm thấy tệp hình ảnh nào được gửi lên!"}), 400

    files = request.files.getlist('images')
    valid_files = [f for f in files if f and f.filename.strip() != '']

    if len(valid_files) == 0:
        return jsonify({"message": "Vui lòng chọn ít nhất 1 hình ảnh!"}), 400

    if len(valid_files) > 3:
        return jsonify({"message": "Chỉ được phép tải lên tối đa 3 hình ảnh cho mỗi sản phẩm!"}), 400

    allowed_extensions = {'jpg', 'jpeg', 'png', 'webp'}
    max_file_size = 5 * 1024 * 1024  # 5MB

    for file in valid_files:
        ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        if ext not in allowed_extensions:
            return jsonify({
                "message": f"Định dạng tệp '{file.filename}' không hợp lệ! Chỉ chấp nhận JPG, PNG, WEBP."
            }), 400

        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)
        if file_size > max_file_size:
            return jsonify({
                "message": f"Tệp '{file.filename}' vượt quá dung lượng tối đa 5MB!"
            }), 400

    uploaded_images = []
    try:
        for file in valid_files:
            result = upload_image(file)
            if result and result.get('url'):
                uploaded_images.append({
                    "url": result['url'],
                    "public_id": result.get('public_id')
                })

        return jsonify({
            "status": "success",
            "message": f"Đã tải lên thành công {len(uploaded_images)} hình ảnh!",
            "images": uploaded_images,
            "urls": [img['url'] for img in uploaded_images]
        }), 200

    except Exception as e:
        return jsonify({
            "status": "error",
            "message": f"Lỗi khi tải ảnh lên Cloudinary: {str(e)}"
        }), 500


# 23. API Lấy chi tiết một tin đăng của chính người bán (phục vụ form Chỉnh sửa)
@app.route('/api/seller/products/<int:product_id>', methods=['GET'])
@token_required
def get_seller_product_detail(current_user, product_id):
    seller_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                """
                SELECT id, category_id, title, description, price, condition_status, status
                FROM PRODUCTS
                WHERE id = %s AND seller_id = %s
                """,
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                return jsonify({"message": "Không tìm thấy tin đăng của bạn!"}), 404

            cursor.execute(
                """
                SELECT id, image_url, public_id, sort_order
                FROM PRODUCT_IMAGES
                WHERE product_id = %s
                ORDER BY sort_order ASC
                """,
                (product_id,)
            )
            images = cursor.fetchall()
            product['price'] = float(product['price'])
            product['images'] = images

        return jsonify({
            "status": "success",
            "product": product
        }), 200
    except Exception as e:
        return jsonify({"status": "error", "message": f"Lỗi hệ thống: {str(e)}"}), 500
    finally:
        conn.close()


# 24. API Chỉnh sửa thông tin & hình ảnh tin đăng (Seller)
@app.route('/api/products/<int:product_id>', methods=['PUT'])
@token_required
def update_product(current_user, product_id):
    data = request.get_json() or {}
    seller_id = current_user['user_id']

    title = data.get('title', '').strip()
    description = data.get('description', '').strip()
    price = data.get('price')
    condition_status = data.get('condition_status', '').strip()
    category_id = data.get('category_id')
    images = data.get('images')

    if not title or price is None or not condition_status or not category_id:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: title, price, condition_status và category_id!"
        }), 400

    try:
        price_val = float(price)
        if price_val <= 0:
            return jsonify({"message": "Giá sản phẩm phải lớn hơn 0!"}), 400
    except (ValueError, TypeError):
        return jsonify({"message": "Giá sản phẩm không hợp lệ!"}), 400

    valid_conditions = ['like_new', 'good', 'fair', 'poor']
    if condition_status not in valid_conditions:
        return jsonify({"message": "Tình trạng sản phẩm không hợp lệ!"}), 400

    if not isinstance(images, list) or len(images) == 0 or len(images) > 3:
        return jsonify({"message": "Sản phẩm phải có từ 1 đến 3 hình ảnh!"}), 400

    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, status FROM PRODUCTS WHERE id = %s AND seller_id = %s FOR UPDATE",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                return jsonify({"message": "Không tìm thấy sản phẩm hoặc bạn không có quyền chỉnh sửa!"}), 404

            if product['status'] in ['sold', 'reserved']:
                return jsonify({"message": "Không thể chỉnh sửa sản phẩm đã bán hoặc đang được đặt mua!"}), 400

            cursor.execute("SELECT id FROM CATEGORIES WHERE id = %s", (category_id,))
            if not cursor.fetchone():
                return jsonify({"message": "Danh mục không tồn tại!"}), 404

            new_status = 'pending' if product['status'] == 'rejected' else product['status']

            cursor.execute(
                """
                UPDATE PRODUCTS
                SET category_id = %s, title = %s, description = %s,
                    price = %s, condition_status = %s, status = %s
                WHERE id = %s
                """,
                (category_id, title, description, price_val, condition_status, new_status, product_id)
            )

            cursor.execute(
                "SELECT public_id FROM PRODUCT_IMAGES WHERE product_id = %s AND public_id IS NOT NULL",
                (product_id,)
            )
            old_public_ids = {row['public_id'] for row in cursor.fetchall()}

            new_public_ids = set()
            parsed_images = []
            for idx, img in enumerate(images):
                if isinstance(img, dict):
                    url = (img.get('url') or img.get('image_url') or '').strip()
                    pid = img.get('public_id')
                elif isinstance(img, str):
                    url = img.strip()
                    pid = None
                else:
                    continue

                if url:
                    parsed_images.append((url, pid, idx))
                    if pid:
                        new_public_ids.add(pid)

            removed_public_ids = list(old_public_ids - new_public_ids)

            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE product_id = %s", (product_id,))
            sql_image = """
                INSERT INTO PRODUCT_IMAGES (product_id, image_url, public_id, sort_order)
                VALUES (%s, %s, %s, %s)
            """
            for url, pid, idx in parsed_images:
                cursor.execute(sql_image, (product_id, url, pid, idx))

            conn.commit()

        for pid in removed_public_ids:
            try:
                delete_image_by_public_id(pid)
            except Exception as e:
                print(f"Cảnh báo: Không thể xóa ảnh Cloudinary ({pid}): {e}")

        msg = "Cập nhật tin đăng thành công!"
        if product['status'] == 'rejected':
            msg += " Tin đã được gửi lại để chờ duyệt."

        return jsonify({
            "status": "success",
            "message": msg
        }), 200

    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi khi cập nhật sản phẩm: {str(e)}"}), 500
    finally:
        conn.close()


# 25. API Xóa tin đăng của người bán (Seller)
@app.route('/api/products/<int:product_id>', methods=['DELETE'])
@token_required
def delete_product(current_user, product_id):
    seller_id = current_user['user_id']
    conn = get_db_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                "SELECT id, title, status FROM PRODUCTS WHERE id = %s AND seller_id = %s FOR UPDATE",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                return jsonify({"message": "Không tìm thấy sản phẩm hoặc bạn không có quyền xóa!"}), 404

            if product['status'] in ['sold', 'reserved']:
                return jsonify({"message": "Không thể xóa sản phẩm đã bán hoặc đang có đơn đặt!"}), 400

            # Kiểm tra sản phẩm đã từng nằm trong đơn hàng nào chưa (kể cả đơn đã hủy)
            cursor.execute("SELECT id FROM ORDER_ITEMS WHERE product_id = %s LIMIT 1", (product_id,))
            if cursor.fetchone():
                return jsonify({
                    "message": "Sản phẩm này đã từng phát sinh giao dịch nên không thể xóa vĩnh viễn. Hãy dùng tính năng 'Ẩn tin'!"
                }), 400

            # Lấy danh sách public_id trước khi xóa khỏi DB
            cursor.execute(
                "SELECT public_id FROM PRODUCT_IMAGES WHERE product_id = %s AND public_id IS NOT NULL",
                (product_id,)
            )
            public_ids = [row['public_id'] for row in cursor.fetchall()]

            # Xóa khỏi giỏ hàng (nếu có người dùng đang lưu) và xóa ảnh liên quan
            cursor.execute("DELETE FROM CART_ITEMS WHERE product_id = %s", (product_id,))
            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE product_id = %s", (product_id,))
            cursor.execute("DELETE FROM PRODUCTS WHERE id = %s", (product_id,))
            conn.commit()

        # Xóa ảnh rác trên Cloudinary sau khi DB đã commit thành công
        for pid in public_ids:
            try:
                delete_image_by_public_id(pid)
            except Exception as e:
                print(f"Cảnh báo: Không thể xóa ảnh Cloudinary ({pid}): {e}")

        return jsonify({
            "status": "success",
            "message": f"Đã xóa tin đăng '{product['title']}'!"
        }), 200

    except Exception as e:
        conn.rollback()
        return jsonify({"status": "error", "message": f"Lỗi khi xóa sản phẩm: {str(e)}"}), 500
    finally:
        conn.close()


if __name__ == '__main__':
    port = int(os.getenv('PORT', 5000))
    is_debug = os.getenv('FLASK_DEBUG', 'false').lower() == 'true'
    socketio.run(
        app,
        host='0.0.0.0',
        port=port,
        debug=is_debug,
        allow_unsafe_werkzeug=(ASYNC_MODE == 'threading' and is_debug)
    )