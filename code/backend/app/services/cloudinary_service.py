"""
Cloudinary Service - Quản lý upload và dọn dẹp ảnh rác trên Cloudinary
Thành viên 6: DevOps, Cloud & Extra APIs
"""

from __future__ import annotations

import logging
import os

import cloudinary
import cloudinary.api
import cloudinary.uploader
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

_PLACEHOLDER_PREFIXES = (
    "nhap_",
    "your_",
    "replace_",
    "cloudinary_",
    "example_",
)


class CloudinaryNotConfiguredError(RuntimeError):
    """Lỗi phát sinh khi máy chủ chưa cấu hình thông tin Cloudinary hợp lệ."""


def _is_valid_env_value(value: str | None) -> bool:
    if not value:
        return False
    cleaned = value.strip()
    if not cleaned:
        return False
    return not cleaned.lower().startswith(_PLACEHOLDER_PREFIXES)


def is_cloudinary_configured() -> bool:
    return all(
        _is_valid_env_value(os.getenv(key))
        for key in ("CLOUDINARY_CLOUD_NAME", "CLOUDINARY_API_KEY", "CLOUDINARY_API_SECRET")
    )


# Cấu hình Cloudinary
CLOUD_NAME = (os.getenv("CLOUDINARY_CLOUD_NAME") or "").strip()
API_KEY = (os.getenv("CLOUDINARY_API_KEY") or "").strip()
API_SECRET = (os.getenv("CLOUDINARY_API_SECRET") or "").strip()

# Giữ biến boolean `is_configured` để tương thích với các module đang import trực tiếp
is_configured = is_cloudinary_configured()

if is_configured:
    cloudinary.config(
        cloud_name=CLOUD_NAME,
        api_key=API_KEY,
        api_secret=API_SECRET,
        secure=True,
    )
    logger.info("Cloudinary configured successfully.")
else:
    logger.warning(
        "Cloudinary credentials missing or using placeholders. Image uploads will fail with 503."
    )


def upload_image(file_to_upload, folder: str = "secondhand_products") -> dict:
    """
    Tải ảnh lên Cloudinary và trả về {"url": str, "public_id": str}.
    Ném CloudinaryNotConfiguredError nếu chưa cấu hình Cloudinary hợp lệ.
    """
    if not is_configured:
        raise CloudinaryNotConfiguredError(
            "Dịch vụ lưu trữ ảnh (Cloudinary) chưa được cấu hình trên máy chủ."
        )

    try:
        response = cloudinary.uploader.upload(
            file_to_upload,
            folder=folder,
            resource_type="image",
            transformation=[
                {"width": 1200, "height": 1200, "crop": "limit"},
                {"quality": "auto", "fetch_format": "auto"},
            ],
        )
        secure_url = response.get("secure_url")
        public_id = response.get("public_id")
        if not secure_url:
            raise RuntimeError("Cloudinary không trả về secure_url hợp lệ.")

        return {
            "url": secure_url,
            "public_id": public_id,
        }
    except Exception as e:
        logger.error("Lỗi khi upload ảnh lên Cloudinary: %s", e)
        raise


def delete_image_by_public_id(public_id: str | None) -> dict:
    """
    Xóa ảnh trên Cloudinary qua public_id.
    Tránh tình trạng tồn đọng ảnh rác khi người dùng xóa sản phẩm hoặc thay đổi ảnh.
    """
    if not public_id or str(public_id).startswith("mock_"):
        return {"result": "ok", "mock": True}

    if not is_configured:
        logger.warning("Cloudinary chưa được cấu hình, bỏ qua xóa ảnh thật.")
        return {"result": "skipped"}

    try:
        response = cloudinary.uploader.destroy(public_id, invalidate=True)
        logger.info("Đã xóa ảnh Cloudinary public_id=%s, kết quả=%s", public_id, response)
        return response
    except Exception as e:
        logger.error("Lỗi khi xóa ảnh Cloudinary (%s): %s", public_id, e)
        return {"result": "error", "message": str(e)}


def cleanup_orphan_images(cursor) -> dict:
    """
    Dọn dẹp ảnh rác: Xóa những ảnh trong bảng PRODUCT_IMAGES
    mà không còn liên kết với sản phẩm hợp lệ nào trong bảng PRODUCTS.
    Chỉ xóa bản ghi DB khi ảnh trên Cloudinary đã được xóa thành công (hoặc không còn tồn tại).
    """
    cursor.execute("""
        SELECT pi.id, pi.public_id, pi.image_url
        FROM PRODUCT_IMAGES pi
        LEFT JOIN PRODUCTS p ON pi.product_id = p.id
        WHERE p.id IS NULL AND pi.public_id IS NOT NULL
    """)
    orphan_images = cursor.fetchall()
    deleted_count = 0
    skipped_count = 0

    for img in orphan_images:
        pub_id = img.get("public_id")
        if not pub_id:
            continue

        result = delete_image_by_public_id(pub_id)
        status = result.get("result") if isinstance(result, dict) else None

        if status in ("ok", "not found"):
            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE id = %s", (img["id"],))
            deleted_count += 1
        else:
            skipped_count += 1

    return {"deleted_count": deleted_count, "skipped_count": skipped_count}