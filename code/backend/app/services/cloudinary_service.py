"""
Cloudinary Service - Quản lý upload và dọn dẹp ảnh rác trên Cloudinary
Thành viên 6: DevOps, Cloud & Extra APIs
"""

import os
import logging
import cloudinary
import cloudinary.uploader
import cloudinary.api
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

# Cấu hình Cloudinary
CLOUD_NAME = os.getenv('CLOUDINARY_CLOUD_NAME')
API_KEY = os.getenv('CLOUDINARY_API_KEY')
API_SECRET = os.getenv('CLOUDINARY_API_SECRET')

is_configured = bool(
    CLOUD_NAME and API_KEY and API_SECRET 
    and CLOUD_NAME != 'nhap_cloud_name'
)

if is_configured:
    cloudinary.config(
        cloud_name=CLOUD_NAME,
        api_key=API_KEY,
        api_secret=API_SECRET,
        secure=True
    )
    logger.info("Cloudinary configured successfully.")
else:
    logger.warning("Cloudinary credentials not provided or using defaults. Fallback mode enabled.")


def upload_image(file_to_upload, folder="secondhand_products"):
    """
    Tải ảnh lên Cloudinary và lưu public_id để quản lý vòng đời.
    Trả về dict: {"url": str, "public_id": str}
    """
    if not is_configured:
        # Chế độ dự phòng khi chạy localhost không có key thật
        filename = getattr(file_to_upload, 'filename', 'image.jpg')
        return {
            "url": f"https://placehold.co/600x400/212529/ffffff?text={filename}",
            "public_id": f"mock_public_id_{filename}"
        }

    try:
        response = cloudinary.uploader.upload(
            file_to_upload,
            folder=folder,
            resource_type="image",
            transformation=[
                {"width": 1200, "height": 1200, "crop": "limit"},
                {"quality": "auto", "fetch_format": "auto"}
            ]
        )
        return {
            "url": response.get("secure_url"),
            "public_id": response.get("public_id")
        }
    except Exception as e:
        logger.error(f"Lỗi khi upload ảnh lên Cloudinary: {str(e)}")
        raise e


def delete_image_by_public_id(public_id):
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
        logger.info(f"Đã xóa ảnh Cloudinary public_id: {public_id}, kết quả: {response}")
        return response
    except Exception as e:
        logger.error(f"Lỗi khi xóa ảnh Cloudinary ({public_id}): {str(e)}")
        return {"result": "error", "message": str(e)}


def cleanup_orphan_images(cursor):
    """
    Dọn dẹp ảnh rác: Xóa những ảnh trong bảng PRODUCT_IMAGES
    mà không còn liên kết với sản phẩm hợp lệ nào trong bảng PRODUCTS.
    """
    cursor.execute("""
        SELECT pi.id, pi.public_id, pi.image_url 
        FROM PRODUCT_IMAGES pi
        LEFT JOIN PRODUCTS p ON pi.product_id = p.id
        WHERE p.id IS NULL AND pi.public_id IS NOT NULL
    """)
    orphan_images = cursor.fetchall()
    deleted_count = 0

    for img in orphan_images:
        pub_id = img.get('public_id')
        if pub_id:
            delete_image_by_public_id(pub_id)
            cursor.execute("DELETE FROM PRODUCT_IMAGES WHERE id = %s", (img['id'],))
            deleted_count += 1

    return {"deleted_count": deleted_count}
