import io
import qrcode

from app.config import get_settings


def build_room_qr_url(qr_token: str, base_url: str | None = None) -> str:
    base = (base_url or get_settings().public_app_url).rstrip("/")
    return f"{base}/#/qr/{qr_token}"


def generate_room_qr_png(qr_token: str, base_url: str | None = None) -> bytes:
    """Generate a PNG QR code pointing to the room's mobile maintenance form."""
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=2,
    )
    qr.add_data(build_room_qr_url(qr_token, base_url=base_url))
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0f172a", back_color="#ffffff")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
