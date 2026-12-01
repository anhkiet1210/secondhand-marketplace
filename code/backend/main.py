import os
from dotenv import load_dotenv
from werkzeug.middleware.proxy_fix import ProxyFix

# 1. Tải biến môi trường từ .env TRƯỚC khi đọc SOCKETIO_ASYNC_MODE và monkey.patch_all()
load_dotenv()

ASYNC_MODE = os.getenv('SOCKETIO_ASYNC_MODE', 'gevent').strip().lower()
if ASYNC_MODE == 'gevent':
    try:
        from gevent import monkey
        monkey.patch_all()
    except ImportError:
        ASYNC_MODE = 'threading'

import datetime
from decimal import Decimal, InvalidOperation
import bcrypt
import jwt
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_socketio import SocketIO

from app.database import get_db_cursor, get_db_transaction
from app.config import get_jwt_secret
from app.auth import token_required
from app.routes.payment import payment_bp
from app.routes.chat import chat_bp, register_socket_events
from app.services.cloudinary_service import (
    CloudinaryNotConfiguredError,
    delete_image_by_public_id,
    is_configured as cloudinary_is_configured,
    upload_image,
)

_WEAK_SECRETS = {
    "replace_with_strong_random_secret",
    "replace_with_webhook_hmac_secret",
    "secondhand_marketplace_secret_key_2026",
    "secret",
    "changeme",
}

limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
)
socketio = SocketIO()

def _parse_cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5000,http://127.0.0.1:5000")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5000", "http://127.0.0.1:5000"]


def _validate_secrets(flask_app: Flask) -> None:
    is_strict = not (flask_app.debug or flask_app.testing)
    secret_pairs = [
        ("JWT_SECRET", get_jwt_secret() or ""),
        ("PAYMENT_WEBHOOK_SECRET", (os.getenv("PAYMENT_WEBHOOK_SECRET") or "").strip()),
    ]
    for key, val in secret_pairs:
        if not val or val.lower() in _WEAK_SECRETS or len(val) < 32:
            msg = f"{key} yếu, trống hoặc đang dùng giá trị mẫu (cần >= 32 ký tự ngẫu nhiên)."
            if is_strict:
                raise RuntimeError(msg)
            flask_app.logger.warning("SECURITY WARNING: %s", msg)


def create_app(test_config: dict | None = None) -> Flask:
    flask_app = Flask(__name__)
    flask_app.debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    flask_app.testing = os.getenv("FLASK_TESTING", "false").lower() == "true"
    flask_app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5MB
    flask_app.wsgi_app = ProxyFix(flask_app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    if test_config:
        flask_app.config.update(test_config)

    flask_app.config.setdefault("RATELIMIT_ENABLED", not flask_app.testing)

    _validate_secrets(flask_app)

    allowed_origins = _parse_cors_origins()
    CORS(flask_app, origins=allowed_origins, supports_credentials=True)
    limiter.init_app(flask_app)

    socketio.init_app(
        flask_app,
        cors_allowed_origins=allowed_origins,
        async_mode=ASYNC_MODE,
        ping_timeout=60,
        ping_interval=25,
    )
    register_socket_events(socketio)

    flask_app.register_blueprint(payment_bp)
    flask_app.register_blueprint(chat_bp)

    MAX_SINGLE_IMAGE_SIZE = 5 * 1024 * 1024
    MAX_UPLOAD_IMAGES = 3
    # 16MB cho tổng HTTP request (3 ảnh x 5MB + 1MB multipart overhead)
    flask_app.config["MAX_CONTENT_LENGTH"] = (MAX_SINGLE_IMAGE_SIZE * MAX_UPLOAD_IMAGES) + (1 * 1024 * 1024)

    @flask_app.errorhandler(413)
    def handle_request_entity_too_large(_err):
        return jsonify({
            "error": "Tổng dung lượng tải lên vượt quá giới hạn 16MB (tối đa 3 ảnh, mỗi ảnh không quá 5MB)."
        }), 413

    @flask_app.errorhandler(429)
    def handle_rate_limit_exceeded(_error):
        return jsonify({
            "message": "Bạn gửi yêu cầu quá nhanh. Vui lòng thử lại sau 1 phút!"
        }), 429

    return flask_app


app = create_app()


def server_error_response(context: str, exc: Exception, public_message: str = "Đã xảy ra lỗi hệ thống, vui lòng thử lại sau!"):
    """Ghi log lỗi đầy đủ ở server và tránh lộ chi tiết SQL/nội bộ ở môi trường production."""
    app.logger.exception("%s: %s", context, exc)
    message = f"{public_message} ({exc})" if app.debug else public_message
    return jsonify({"status": "error", "message": message}), 500


def get_json_dict() -> dict:
    """Đảm bảo dữ liệu JSON nhận vào luôn là dict, tránh lỗi AttributeError khi client gửi list/primitive."""
    parsed = request.get_json(silent=True)
    return parsed if isinstance(parsed, dict) else {}

def _is_valid_image_header(file_storage) -> bool:
    """Kiểm tra magic bytes của ảnh JPG, PNG, WEBP và reset con trỏ tệp về đầu."""
    header = file_storage.read(12)
    file_storage.seek(0)
    if len(header) < 12:
        return False

    is_jpeg = header.startswith(b'\xff\xd8\xff')
    is_png = header.startswith(b'\x89PNG\r\n\x1a\n')
    is_webp = header[:4] == b'RIFF' and header[8:12] == b'WEBP'
    return is_jpeg or is_png or is_webp

def parse_positive_int(value):
    """Kiểm tra và chuyển đổi sang số nguyên dương (loại trừ bool, số <= 0, float, chuỗi không hợp lệ)."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        parsed = int(value)
        if str(parsed) != str(value).strip() and not isinstance(value, int):
            return None
        return parsed if parsed > 0 else None
    except (ValueError, TypeError):
        return None


def parse_positive_decimal(value):
    """Chuyển đổi giá trị tiền tệ sang Decimal hợp lệ, hữu hạn (không NaN/Infinity, không bool) và > 0."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError):
        return None

    if not amount.is_finite() or amount <= 0:
        return None
    return amount


def parse_product_images(images):
    """Lọc danh sách ảnh hợp lệ (URL không rỗng) và chuẩn hóa sort_order liên tục."""
    if not isinstance(images, list) or len(images) > 3:
        return None

    parsed = []
    for img in images:
        if isinstance(img, dict):
            url = (img.get('url') or img.get('image_url') or '').strip()
            pid = img.get('public_id')
        elif isinstance(img, str):
            url = img.strip()
            pid = None
        else:
            continue

        if url:
            parsed.append((url, pid, len(parsed)))

    return parsed


def attach_order_items(cursor, orders: list):
    """Gắn danh sách ORDER_ITEMS vào từng đơn hàng bằng 1 truy vấn duy nhất (tránh N+1 query)."""
    if not orders:
        return

    order_ids = [order['id'] for order in orders]
    placeholders = ', '.join(['%s'] * len(order_ids))
    cursor.execute(
        f"""
        SELECT
            oi.id,
            oi.order_id,
            oi.product_id,
            oi.title_snapshot,
            oi.price_snapshot,
            pi.image_url AS thumbnail
        FROM ORDER_ITEMS oi
        LEFT JOIN PRODUCT_IMAGES pi ON oi.product_id = pi.product_id AND pi.sort_order = 0
        WHERE oi.order_id IN ({placeholders})
        ORDER BY oi.id ASC
        """,
        tuple(order_ids)
    )

    items_by_order = {oid: [] for oid in order_ids}
    for item in cursor.fetchall():
        oid = item.pop('order_id')
        item['price_snapshot'] = float(item['price_snapshot'])
        items_by_order.setdefault(oid, []).append(item)

    for order in orders:
        order['items'] = items_by_order.get(order['id'], [])


@app.route('/', methods=['GET'])
def home():
    return jsonify({"message": "Secondhand Marketplace API đang hoạt động!"}), 200


@app.route('/api/test-db', methods=['GET'])
def test_db():
    try:
        with get_db_cursor() as cursor:
            cursor.execute("SELECT 1")
        return jsonify({
            "status": "success",
            "message": "Kết nối đến secondhand_marketplace_db thành công!"
        }), 200
    except Exception as e:
        return server_error_response("test_db", e, "Lỗi kết nối cơ sở dữ liệu!")


# 4. API Đăng ký tài khoản
@app.route('/api/register', methods=['POST'])
@limiter.limit("5 per minute")
def register():
    data = get_json_dict()

    if not data.get('email') or not data.get('password') or not data.get('full_name'):
        return jsonify({"message": "Vui lòng nhập đầy đủ email, mật khẩu và họ tên!"}), 400

    email = str(data['email']).strip().lower()
    full_name = str(data['full_name']).strip()
    phone = (str(data.get('phone') or '')).strip() or None
    password = str(data['password'])

    if len(password) < 6:
        return jsonify({"message": "Mật khẩu phải có ít nhất 6 ký tự!"}), 400

    hashed_pw = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute("SELECT id FROM USERS WHERE email = %s", (email,))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({"message": "Email này đã được đăng ký!"}), 409

            cursor.execute(
                "INSERT INTO USERS (email, password_hash, full_name, phone) VALUES (%s, %s, %s, %s)",
                (email, hashed_pw, full_name, phone)
            )

        return jsonify({"message": "Đăng ký tài khoản thành công!"}), 201
    except Exception as e:
        return server_error_response("register", e, "Lỗi hệ thống khi đăng ký tài khoản!")


# 5. API Đăng nhập
@app.route('/api/login', methods=['POST'])
@limiter.limit("5 per minute")
def login():
    data = get_json_dict()

    if not data.get('email') or not data.get('password'):
        return jsonify({"message": "Vui lòng nhập email và mật khẩu!"}), 400

    email = str(data['email']).strip().lower()
    password = str(data['password'])
    jwt_secret = get_jwt_secret()

    if not jwt_secret:
        return jsonify({"message": "Thiếu cấu hình JWT_SECRET (hoặc JWT_SECRET_KEY) trên máy chủ!"}), 500

    try:
        with get_db_cursor() as cursor:
            cursor.execute(
                "SELECT id, email, password_hash, full_name, role, is_active FROM USERS WHERE email = %s",
                (email,)
            )
            user = cursor.fetchone()

        if not user or not bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8')):
            return jsonify({"message": "Email hoặc mật khẩu không chính xác!"}), 401

        if not user['is_active']:
            return jsonify({"message": "Tài khoản của bạn đã bị khóa. Vui lòng liên hệ quản trị viên!"}), 403

        payload = {
            'user_id': user['id'],
            'role': user['role'],
            'exp': datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=24)
        }
        token = jwt.encode(payload, jwt_secret, algorithm="HS256")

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
        return server_error_response("login", e, "Lỗi hệ thống khi đăng nhập!")


# 6. API Lấy danh sách toàn bộ danh mục (Công khai)
@app.route('/api/categories', methods=['GET'])
def get_categories():
    try:
        with get_db_cursor() as cursor:
            cursor.execute("SELECT id, name, slug FROM CATEGORIES ORDER BY id ASC")
            categories = cursor.fetchall()

        return jsonify({
            "status": "success",
            "categories": categories
        }), 200
    except Exception as e:
        return server_error_response("get_categories", e, "Lỗi khi lấy danh sách danh mục!")


# 7. API kiểm tra thông tin người dùng từ Token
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
    data = get_json_dict()

    if not data:
        return jsonify({"message": "Dữ liệu gửi lên không hợp lệ!"}), 400

    title = (str(data.get('title') or '')).strip()
    description = (str(data.get('description') or '')).strip()
    raw_price = data.get('price')
    condition_status = (str(data.get('condition_status') or '')).strip()
    raw_category_id = data.get('category_id')
    images = data.get('images', [])

    if not title or raw_price is None or not condition_status or raw_category_id is None:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: title, price, condition_status và category_id!"
        }), 400

    price_val = parse_positive_decimal(raw_price)
    if price_val is None:
        return jsonify({"message": "Giá sản phẩm phải là số hợp lệ lớn hơn 0!"}), 400

    category_id = parse_positive_int(raw_category_id)
    if not category_id:
        return jsonify({"message": "category_id phải là số nguyên dương hợp lệ!"}), 400

    valid_conditions = ['like_new', 'good', 'fair', 'poor']
    if condition_status not in valid_conditions:
        return jsonify({
            "message": f"Tình trạng sản phẩm không hợp lệ! Chỉ chấp nhận: {', '.join(valid_conditions)}"
        }), 400

    parsed_images = parse_product_images(images)
    if parsed_images is None:
        return jsonify({"message": "Mỗi sản phẩm chỉ được đăng tối đa 3 hình ảnh!"}), 400
    if not parsed_images:
        return jsonify({"message": "Vui lòng cung cấp ít nhất 1 hình ảnh sản phẩm hợp lệ!"}), 400

    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute("SELECT id FROM CATEGORIES WHERE id = %s", (category_id,))
            if not cursor.fetchone():
                conn.rollback()
                return jsonify({"message": "Danh mục sản phẩm không tồn tại!"}), 404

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
            product_id = cursor.lastrowid

            sql_image = """
                INSERT INTO PRODUCT_IMAGES (product_id, image_url, public_id, sort_order)
                VALUES (%s, %s, %s, %s)
            """
            for image_url, public_id, sort_order in parsed_images:
                cursor.execute(sql_image, (product_id, image_url, public_id, sort_order))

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
        return server_error_response("create_product", e, "Lỗi hệ thống khi đăng sản phẩm!")


# 9. API Lấy danh sách và tìm kiếm sản phẩm (Công khai)
@app.route('/api/products', methods=['GET'])
def get_products():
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

    order_map = {
        'newest': 'p.created_at DESC, p.id DESC',
        'price_asc': 'p.price ASC, p.id DESC',
        'price_desc': 'p.price DESC, p.id DESC'
    }
    order_clause = f" ORDER BY {order_map.get(sort_by, order_map['newest'])}"

    try:
        with get_db_cursor() as cursor:
            count_sql = f"SELECT COUNT(*) AS total FROM PRODUCTS p {where_clause}"
            cursor.execute(count_sql, tuple(params))
            total_items = cursor.fetchone()['total']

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
            cursor.execute(sql, tuple(params + [limit, offset]))
            products = cursor.fetchall()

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
        return server_error_response("get_products", e, "Lỗi khi lấy danh sách sản phẩm!")


# 10. API Lấy thông tin chi tiết một sản phẩm (Công khai)
@app.route('/api/products/<int:product_id>', methods=['GET'])
def get_product_detail(product_id):
    try:
        with get_db_cursor() as cursor:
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
                    "joined_at": row['seller_joined_at'].isoformat() if row['seller_joined_at'] else None
                },
                "images": images
            }

        return jsonify({
            "status": "success",
            "product": product_detail
        }), 200
    except Exception as e:
        return server_error_response("get_product_detail", e, "Lỗi khi lấy chi tiết sản phẩm!")


# 11. API Thêm sản phẩm vào giỏ hàng
@app.route('/api/cart', methods=['POST'])
@token_required
def add_to_cart(current_user):
    data = get_json_dict()
    product_id = parse_positive_int(data.get('product_id'))

    if not product_id:
        return jsonify({"message": "Vui lòng cung cấp product_id hợp lệ (số nguyên dương)!"}), 400

    user_id = current_user['user_id']
    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "SELECT id, seller_id, status FROM PRODUCTS WHERE id = %s",
                (product_id,)
            )
            product = cursor.fetchone()

            if not product:
                conn.rollback()
                return jsonify({"message": "Sản phẩm không tồn tại!"}), 404

            if product['status'] != 'active':
                conn.rollback()
                return jsonify({"message": "Sản phẩm này hiện không khả dụng để mua!"}), 400

            if product['seller_id'] == user_id:
                conn.rollback()
                return jsonify({"message": "Bạn không thể tự thêm sản phẩm của chính mình vào giỏ hàng!"}), 400

            cursor.execute(
                "SELECT id FROM CART_ITEMS WHERE user_id = %s AND product_id = %s",
                (user_id, product_id)
            )
            if cursor.fetchone():
                conn.rollback()
                return jsonify({"message": "Sản phẩm này đã có trong giỏ hàng của bạn!"}), 409

            cursor.execute(
                "INSERT INTO CART_ITEMS (user_id, product_id) VALUES (%s, %s)",
                (user_id, product_id)
            )

        return jsonify({
            "status": "success",
            "message": "Đã thêm sản phẩm vào giỏ hàng!"
        }), 201
    except Exception as e:
        return server_error_response("add_to_cart", e, "Lỗi hệ thống khi thêm vào giỏ hàng!")


# 12. API Xem giỏ hàng hiện tại
@app.route('/api/cart', methods=['GET'])
@token_required
def get_cart(current_user):
    user_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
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

            total_amount = Decimal('0')
            for item in items:
                price_dec = Decimal(str(item['price']))
                item['price'] = float(price_dec)
                if item['added_at']:
                    item['added_at'] = item['added_at'].isoformat()
                if item['product_status'] == 'active':
                    total_amount += price_dec

        return jsonify({
            "status": "success",
            "total_items": len(items),
            "total_amount": float(total_amount),
            "items": items
        }), 200
    except Exception as e:
        return server_error_response("get_cart", e, "Lỗi khi lấy giỏ hàng!")


# 13. API Xóa một sản phẩm khỏi giỏ hàng
@app.route('/api/cart/<int:product_id>', methods=['DELETE'])
@token_required
def remove_from_cart(current_user, product_id):
    user_id = current_user['user_id']
    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "DELETE FROM CART_ITEMS WHERE user_id = %s AND product_id = %s",
                (user_id, product_id)
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return jsonify({"message": "Sản phẩm không có trong giỏ hàng!"}), 404

        return jsonify({
            "status": "success",
            "message": "Đã xóa sản phẩm khỏi giỏ hàng!"
        }), 200
    except Exception as e:
        return server_error_response("remove_from_cart", e, "Lỗi hệ thống khi xóa sản phẩm khỏi giỏ hàng!")


# 14. API Tạo đơn hàng từ giỏ hàng (Tự động tách đơn theo từng seller_id)
@app.route('/api/orders', methods=['POST'])
@token_required
def create_order(current_user):
    data = get_json_dict()
    shipping_name = (str(data.get('shipping_name') or '')).strip()
    shipping_phone = (str(data.get('shipping_phone') or '')).strip()
    shipping_address = (str(data.get('shipping_address') or '')).strip()
    note = (str(data.get('note') or '')).strip() or None

    if not shipping_name or not shipping_phone or not shipping_address:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: shipping_name, shipping_phone và shipping_address!"
        }), 400

    buyer_id = current_user['user_id']
    try:
        with get_db_transaction() as (conn, cursor):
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
                conn.rollback()
                return jsonify({"message": "Giỏ hàng của bạn đang trống!"}), 400

            orders_by_seller = {}
            for prod in cart_products:
                if prod['status'] != 'active':
                    conn.rollback()
                    return jsonify({
                        "message": f"Sản phẩm '{prod['title']}' vừa có người khác đặt mua hoặc đã ẩn. Vui lòng xóa khỏi giỏ hàng!"
                    }), 409
                if prod['seller_id'] == buyer_id:
                    conn.rollback()
                    return jsonify({
                        "message": f"Bạn không thể mua sản phẩm '{prod['title']}' của chính mình!"
                    }), 400

                orders_by_seller.setdefault(prod['seller_id'], []).append(prod)

            sql_order = """
                INSERT INTO ORDERS (
                    buyer_id, seller_id, total_amount, status,
                    shipping_name, shipping_phone, shipping_address, note
                )
                VALUES (%s, %s, %s, 'pending', %s, %s, %s, %s)
            """
            sql_order_item = """
                INSERT INTO ORDER_ITEMS (order_id, product_id, title_snapshot, price_snapshot)
                VALUES (%s, %s, %s, %s)
            """
            sql_update_product = "UPDATE PRODUCTS SET status = 'sold' WHERE id = %s"

            created_orders = []
            for seller_id, seller_items in orders_by_seller.items():
                seller_total = sum(
                    (Decimal(str(item['price'])) for item in seller_items),
                    Decimal('0')
                )
                cursor.execute(sql_order, (
                    buyer_id,
                    seller_id,
                    seller_total,
                    shipping_name,
                    shipping_phone,
                    shipping_address,
                    note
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
                    "total_amount": float(seller_total),
                    "status": "pending",
                    "shipping_name": shipping_name,
                    "shipping_phone": shipping_phone,
                    "shipping_address": shipping_address,
                    "note": note
                })

            cursor.execute("DELETE FROM CART_ITEMS WHERE user_id = %s", (buyer_id,))

        return jsonify({
            "status": "success",
            "message": f"Đặt hàng thành công ({len(created_orders)} đơn hàng)!",
            "orders": created_orders
        }), 201
    except Exception as e:
        return server_error_response("create_order", e, "Lỗi khi tạo đơn hàng!")


# 15. API Xem lịch sử đơn hàng của người mua
@app.route('/api/orders', methods=['GET'])
@token_required
def get_my_orders(current_user):
    buyer_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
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
                    o.note,
                    o.created_at,
                    COALESCE(
                        (SELECT p.status FROM PAYMENTS p WHERE p.order_id = o.id ORDER BY p.id DESC LIMIT 1),
                        'pending'
                    ) AS payment_status
                FROM ORDERS o
                JOIN USERS u ON o.seller_id = u.id
                WHERE o.buyer_id = %s
                ORDER BY o.created_at DESC
                """,
                (buyer_id,)
            )
            orders = cursor.fetchall()

            for order in orders:
                order['total_amount'] = float(order['total_amount'])
                order['is_paid'] = (order['payment_status'] == 'completed')
                if order['created_at']:
                    order['created_at'] = order['created_at'].isoformat()

            attach_order_items(cursor, orders)

        return jsonify({
            "status": "success",
            "orders": orders
        }), 200
    except Exception as e:
        return server_error_response("get_my_orders", e, "Lỗi khi lấy lịch sử đơn hàng!")


# 16. API Lấy danh sách sản phẩm do chính người dùng đăng bán (Seller)
@app.route('/api/seller/products', methods=['GET'])
@token_required
def get_seller_products(current_user):
    seller_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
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
        return server_error_response("get_seller_products", e, "Lỗi khi tải tin đăng!")


# 17. API Ẩn / Hiện lại tin đăng của người bán
@app.route('/api/seller/products/<int:product_id>/visibility', methods=['PATCH'])
@token_required
def toggle_product_visibility(current_user, product_id):
    seller_id = current_user['user_id']
    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "SELECT id, status FROM PRODUCTS WHERE id = %s AND seller_id = %s FOR UPDATE",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                conn.rollback()
                return jsonify({"message": "Không tìm thấy tin đăng của bạn!"}), 404

            if product['status'] not in ['active', 'hidden']:
                conn.rollback()
                return jsonify({
                    "message": "Chỉ có thể ẩn hoặc hiện lại các tin đang bán (active) hoặc đang ẩn (hidden)!"
                }), 400

            new_status = 'hidden' if product['status'] == 'active' else 'active'
            cursor.execute(
                "UPDATE PRODUCTS SET status = %s WHERE id = %s",
                (new_status, product_id)
            )

        msg = "Đã ẩn tin đăng khỏi chợ!" if new_status == 'hidden' else "Đã hiển thị lại tin đăng!"
        return jsonify({
            "status": "success",
            "message": msg,
            "new_status": new_status
        }), 200
    except Exception as e:
        return server_error_response("toggle_product_visibility", e, "Lỗi hệ thống khi cập nhật hiển thị tin đăng!")


# 18. API Lấy danh sách đơn hàng khách đặt của người bán (Seller)
@app.route('/api/seller/orders', methods=['GET'])
@token_required
def get_seller_orders(current_user):
    seller_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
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
                    o.note,
                    o.created_at,
                    COALESCE(
                        (SELECT p.status FROM PAYMENTS p WHERE p.order_id = o.id ORDER BY p.id DESC LIMIT 1),
                        'pending'
                    ) AS payment_status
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
                order['is_paid'] = (order['payment_status'] == 'completed')
                if order['created_at']:
                    order['created_at'] = order['created_at'].isoformat()

            attach_order_items(cursor, orders)

        return jsonify({
            "status": "success",
            "orders": orders
        }), 200
    except Exception as e:
        return server_error_response("get_seller_orders", e, "Lỗi khi tải đơn bán!")


# 19. API Cập nhật trạng thái đơn hàng (Xác nhận / Hoàn thành / Hủy đơn)
@app.route('/api/orders/<int:order_id>/status', methods=['PATCH'])
@token_required
def update_order_status(current_user, order_id):
    data = get_json_dict()
    new_status = (str(data.get('status') or '')).strip()
    user_id = current_user['user_id']
    is_admin = (current_user.get('role') == 'admin')

    if new_status not in ['confirmed', 'completed', 'cancelled']:
        return jsonify({"message": "Trạng thái cập nhật không hợp lệ!"}), 400

    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "SELECT id, buyer_id, seller_id, status FROM ORDERS WHERE id = %s FOR UPDATE",
                (order_id,)
            )
            order = cursor.fetchone()

            if not order:
                conn.rollback()
                return jsonify({"message": "Không tìm thấy đơn hàng!"}), 404

            is_seller = (order['seller_id'] == user_id)
            is_buyer = (order['buyer_id'] == user_id)

            if not is_seller and not is_buyer and not is_admin:
                conn.rollback()
                return jsonify({"message": "Bạn không có quyền thao tác trên đơn hàng này!"}), 403

            current_status = order['status']
            if current_status in ['completed', 'cancelled']:
                conn.rollback()
                return jsonify({"message": "Đơn hàng đã kết thúc, không thể thay đổi trạng thái!"}), 400

            # Khóa bản ghi thanh toán gần nhất kèm đầy đủ thông tin đối soát
            cursor.execute(
                """
                SELECT id, status, transaction_code, amount
                FROM PAYMENTS
                WHERE order_id = %s
                ORDER BY id DESC LIMIT 1
                FOR UPDATE
                """,
                (order_id,)
            )
            payment = cursor.fetchone()
            is_paid = bool(payment and payment['status'] == 'completed')

            # Chặn hoàn thành đơn khi giao dịch VietQR chưa ở trạng thái 'completed'
            if new_status == 'completed' and not is_paid:
                conn.rollback()
                return jsonify({
                    "message": "Đơn hàng chưa được thanh toán qua VietQR, không thể đánh dấu hoàn thành!"
                }), 400

            # Phân quyền chuyển trạng thái
            if is_buyer and not is_seller and not is_admin:
                if new_status != 'cancelled' or current_status != 'pending':
                    conn.rollback()
                    return jsonify({"message": "Người mua chỉ có thể hủy đơn khi đơn đang chờ xác nhận!"}), 403

            if is_seller or is_admin:
                if new_status == 'confirmed' and current_status != 'pending':
                    conn.rollback()
                    return jsonify({"message": "Chỉ có thể xác nhận đơn đang chờ xử lý!"}), 400
                if new_status == 'completed' and current_status not in ['pending', 'confirmed']:
                    conn.rollback()
                    return jsonify({"message": "Không thể hoàn tất đơn hàng ở trạng thái hiện tại!"}), 400

            # Chặn tự hủy đơn đã thanh toán VietQR (chỉ admin được phép xử lý hủy/hoàn tiền)
            if new_status == 'cancelled' and is_paid and not is_admin:
                conn.rollback()
                return jsonify({
                    "message": "Đơn hàng đã thanh toán qua VietQR, không thể tự hủy. Vui lòng liên hệ quản trị viên để hỗ trợ hoàn tiền!"
                }), 400

            cursor.execute(
                "UPDATE ORDERS SET status = %s WHERE id = %s",
                (new_status, order_id)
            )

            if new_status == 'cancelled':
                # Cập nhật trạng thái bản ghi thanh toán tương ứng
                if payment:
                    if payment['status'] == 'pending':
                        cursor.execute(
                            "UPDATE PAYMENTS SET status = 'failed' WHERE order_id = %s AND status = 'pending'",
                            (order_id,)
                        )
                    elif payment['status'] == 'completed' and is_admin:
                        try:
                            cursor.execute(
                                "UPDATE PAYMENTS SET status = 'refunded' WHERE id = %s",
                                (payment['id'],)
                            )
                        except Exception:
                            cursor.execute(
                                "UPDATE PAYMENTS SET status = 'failed' WHERE id = %s",
                                (payment['id'],)
                            )
                        app.logger.warning(
                            "[MANUAL_REFUND_REQUIRED] Admin user_id=%s hủy đơn #%s đã thanh toán "
                            "(payment_id=%s, tx=%s, amount=%s, buyer_id=%s). Cần chuyển hoàn thủ công qua ngân hàng.",
                            user_id,
                            order_id,
                            payment['id'],
                            payment.get('transaction_code'),
                            payment.get('amount'),
                            order['buyer_id'],
                        )

                # Khôi phục trạng thái 'active' cho các sản phẩm trong đơn
                cursor.execute("SELECT product_id FROM ORDER_ITEMS WHERE order_id = %s", (order_id,))
                for item in cursor.fetchall():
                    cursor.execute(
                        "UPDATE PRODUCTS SET status = 'active' WHERE id = %s",
                        (item['product_id'],)
                    )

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
        return server_error_response("update_order_status", e, "Lỗi cập nhật trạng thái đơn hàng!")


# 20. API Lấy danh sách tin đăng chờ duyệt dành cho Quản trị viên (Admin)
@app.route('/api/admin/products', methods=['GET'])
@token_required
def get_admin_products(current_user):
    if current_user.get('role') != 'admin':
        return jsonify({"message": "Chức năng này chỉ dành cho Quản trị viên (Admin)!"}), 403

    status_filter = request.args.get('status', 'pending').strip()
    try:
        with get_db_cursor() as cursor:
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
        return server_error_response("get_admin_products", e, "Lỗi tải danh sách duyệt tin!")


# 21. API Duyệt hoặc Từ chối tin đăng (Admin)
@app.route('/api/admin/products/<int:product_id>/status', methods=['PATCH'])
@token_required
def moderate_product(current_user, product_id):
    if current_user.get('role') != 'admin':
        return jsonify({"message": "Chức năng này chỉ dành cho Quản trị viên (Admin)!"}), 403

    data = get_json_dict()
    new_status = (str(data.get('status') or '')).strip()

    if new_status not in ['active', 'rejected']:
        return jsonify({"message": "Trạng thái duyệt chỉ chấp nhận 'active' hoặc 'rejected'!"}), 400

    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute("SELECT id, title FROM PRODUCTS WHERE id = %s FOR UPDATE", (product_id,))
            product = cursor.fetchone()
            if not product:
                conn.rollback()
                return jsonify({"message": "Không tìm thấy sản phẩm!"}), 404

            cursor.execute(
                "UPDATE PRODUCTS SET status = %s WHERE id = %s",
                (new_status, product_id)
            )

        msg = f"Đã duyệt hiển thị '{product['title']}'!" if new_status == 'active' else f"Đã từ chối tin '{product['title']}'!"
        return jsonify({
            "status": "success",
            "message": msg
        }), 200
    except Exception as e:
        return server_error_response("moderate_product", e, "Lỗi khi duyệt tin đăng!")

# 22. API Upload hình ảnh sản phẩm lên Cloudinary (Yêu cầu đăng nhập)
@app.route('/api/upload', methods=['POST'])
@token_required
def upload_images(current_user):
    if not cloudinary_is_configured:
        return jsonify({
            "message": "Dịch vụ lưu trữ ảnh (Cloudinary) chưa được cấu hình trên máy chủ!"
        }), 503

    if 'images' not in request.files:
        return jsonify({"message": "Không tìm thấy tệp hình ảnh nào được gửi lên!"}), 400

    files = request.files.getlist('images')
    valid_files = [f for f in files if f and f.filename and f.filename.strip() != '']

    if len(valid_files) == 0:
        return jsonify({"message": "Vui lòng chọn ít nhất 1 hình ảnh!"}), 400

    if len(valid_files) > 3:
        return jsonify({"message": "Chỉ được phép tải lên tối đa 3 hình ảnh cho mỗi sản phẩm!"}), 400

    allowed_extensions = {'jpg', 'jpeg', 'png', 'webp'}
    max_file_size = 5 * 1024 * 1024  # 5MB / ảnh

    for file in valid_files:
        ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
        if ext not in allowed_extensions:
            return jsonify({
                "message": f"Định dạng tệp '{file.filename}' không hợp lệ! Chỉ chấp nhận JPG, PNG, WEBP."
            }), 400

        file.seek(0, os.SEEK_END)
        file_size = file.tell()
        file.seek(0)

        if file_size == 0:
            return jsonify({
                "message": f"Tệp '{file.filename}' bị rỗng, không thể tải lên!"
            }), 400

        if file_size > max_file_size:
            return jsonify({
                "message": f"Tệp '{file.filename}' vượt quá dung lượng tối đa 5MB!"
            }), 413

        if not _is_valid_image_header(file):
            return jsonify({
                "message": f"Nội dung tệp '{file.filename}' không phải định dạng ảnh JPG, PNG hoặc WEBP hợp lệ!"
            }), 400

    uploaded_images = []
    try:
        for file in valid_files:
            result = upload_image(file)
            if not result or not result.get('url'):
                raise RuntimeError("Cloudinary không trả về đường dẫn ảnh hợp lệ.")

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
    except CloudinaryNotConfiguredError as e:
        return jsonify({"message": str(e)}), 503
    except Exception as e:
        # Rollback các ảnh đã tải thành công trong cùng request để tránh ảnh rác
        for img in uploaded_images:
            if img.get('public_id'):
                delete_image_by_public_id(img['public_id'])
        return server_error_response("upload_images", e, "Lỗi khi tải ảnh lên Cloudinary!")

# 23. API Lấy chi tiết một tin đăng của chính người bán (phục vụ form Chỉnh sửa)
@app.route('/api/seller/products/<int:product_id>', methods=['GET'])
@token_required
def get_seller_product_detail(current_user, product_id):
    seller_id = current_user['user_id']
    try:
        with get_db_cursor() as cursor:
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
        return server_error_response("get_seller_product_detail", e, "Lỗi khi lấy chi tiết tin đăng!")


# 24. API Chỉnh sửa thông tin & hình ảnh tin đăng (Seller)
@app.route('/api/products/<int:product_id>', methods=['PUT'])
@token_required
def update_product(current_user, product_id):
    data = get_json_dict()
    seller_id = current_user['user_id']

    title = (str(data.get('title') or '')).strip()
    description = (str(data.get('description') or '')).strip()
    raw_price = data.get('price')
    condition_status = (str(data.get('condition_status') or '')).strip()
    raw_category_id = data.get('category_id')
    images = data.get('images')

    if not title or raw_price is None or not condition_status or raw_category_id is None:
        return jsonify({
            "message": "Vui lòng nhập đầy đủ: title, price, condition_status và category_id!"
        }), 400

    price_val = parse_positive_decimal(raw_price)
    if price_val is None:
        return jsonify({"message": "Giá sản phẩm phải là số hợp lệ lớn hơn 0!"}), 400

    category_id = parse_positive_int(raw_category_id)
    if not category_id:
        return jsonify({"message": "category_id phải là số nguyên dương hợp lệ!"}), 400

    valid_conditions = ['like_new', 'good', 'fair', 'poor']
    if condition_status not in valid_conditions:
        return jsonify({"message": "Tình trạng sản phẩm không hợp lệ!"}), 400

    parsed_images = parse_product_images(images)
    if parsed_images is None or not parsed_images:
        return jsonify({"message": "Sản phẩm phải có từ 1 đến 3 hình ảnh hợp lệ!"}), 400

    new_public_ids = {pid for _, pid, _ in parsed_images if pid}

    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "SELECT id, status FROM PRODUCTS WHERE id = %s AND seller_id = %s FOR UPDATE",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                conn.rollback()
                return jsonify({"message": "Không tìm thấy sản phẩm hoặc bạn không có quyền chỉnh sửa!"}), 404

            if product['status'] in ['sold', 'reserved']:
                conn.rollback()
                return jsonify({"message": "Không thể chỉnh sửa sản phẩm đã bán hoặc đang được đặt mua!"}), 400

            cursor.execute("SELECT id FROM CATEGORIES WHERE id = %s", (category_id,))
            if not cursor.fetchone():
                conn.rollback()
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
            removed_public_ids = list(old_public_ids - new_public_ids)

            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE product_id = %s", (product_id,))
            sql_image = """
                INSERT INTO PRODUCT_IMAGES (product_id, image_url, public_id, sort_order)
                VALUES (%s, %s, %s, %s)
            """
            for url, pid, idx in parsed_images:
                cursor.execute(sql_image, (product_id, url, pid, idx))

        for pid in removed_public_ids:
            try:
                delete_image_by_public_id(pid)
            except Exception as e:
                app.logger.warning("Không thể xóa ảnh Cloudinary (%s): %s", pid, e)

        msg = "Cập nhật tin đăng thành công!"
        if product['status'] == 'rejected':
            msg += " Tin đã được gửi lại để chờ duyệt."

        return jsonify({
            "status": "success",
            "message": msg
        }), 200
    except Exception as e:
        return server_error_response("update_product", e, "Lỗi khi cập nhật sản phẩm!")


# 25. API Xóa tin đăng của người bán (Seller)
@app.route('/api/products/<int:product_id>', methods=['DELETE'])
@token_required
def delete_product(current_user, product_id):
    seller_id = current_user['user_id']
    try:
        with get_db_transaction() as (conn, cursor):
            cursor.execute(
                "SELECT id, title, status FROM PRODUCTS WHERE id = %s AND seller_id = %s FOR UPDATE",
                (product_id, seller_id)
            )
            product = cursor.fetchone()

            if not product:
                conn.rollback()
                return jsonify({"message": "Không tìm thấy sản phẩm hoặc bạn không có quyền xóa!"}), 404

            if product['status'] in ['sold', 'reserved']:
                conn.rollback()
                return jsonify({"message": "Không thể xóa sản phẩm đã bán hoặc đang có đơn đặt!"}), 400

            cursor.execute("SELECT id FROM ORDER_ITEMS WHERE product_id = %s LIMIT 1", (product_id,))
            if cursor.fetchone():
                conn.rollback()
                return jsonify({
                    "message": "Sản phẩm này đã từng phát sinh giao dịch nên không thể xóa vĩnh viễn. Hãy dùng tính năng 'Ẩn tin'!"
                }), 400

            cursor.execute(
                "SELECT public_id FROM PRODUCT_IMAGES WHERE product_id = %s AND public_id IS NOT NULL",
                (product_id,)
            )
            public_ids = [row['public_id'] for row in cursor.fetchall()]

            cursor.execute("DELETE FROM CART_ITEMS WHERE product_id = %s", (product_id,))
            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE product_id = %s", (product_id,))
            cursor.execute("DELETE FROM PRODUCTS WHERE id = %s", (product_id,))

        for pid in public_ids:
            try:
                delete_image_by_public_id(pid)
            except Exception as e:
                app.logger.warning("Không thể xóa ảnh Cloudinary (%s): %s", pid, e)

        return jsonify({
            "status": "success",
            "message": f"Đã xóa tin đăng '{product['title']}'!"
        }), 200
    except Exception as e:
        return server_error_response("delete_product", e, "Lỗi khi xóa sản phẩm!")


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