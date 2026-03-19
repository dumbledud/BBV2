import hashlib
import imghdr
from dataclasses import dataclass
from typing import Iterable

import streamlit as st

APP_TITLE = "NPTRM.ai Ear-ID Demo"
APP_SUBTITLE = (
    "Upload an ear photo, preview it, and generate a deterministic demo ID "
    "from the uploaded image instead of hardcoded values."
)
MAX_UPLOAD_SIZE_MB = 10
BASE62_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
SUPPORTED_SIDES = ("Right", "Left", "Unknown")


@dataclass(frozen=True)
class EarSignature:
    side_code: str
    normalized_features: tuple[float, ...]
    serialized_features: str
    short_id: str
    final_id: str


st.set_page_config(
    page_title=APP_TITLE,
    layout="centered",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
      .stApp {
        background: linear-gradient(180deg, #080808 0%, #111827 100%);
        color: #f8fafc;
      }
      .main .block-container {
        max-width: 920px;
        padding-top: 2rem;
        padding-bottom: 3rem;
      }
      .hero-card, .result-card {
        border: 1px solid rgba(16, 185, 129, 0.28);
        background: rgba(17, 24, 39, 0.78);
        backdrop-filter: blur(10px);
        border-radius: 18px;
        padding: 1.25rem 1.4rem;
        box-shadow: 0 12px 30px rgba(0, 0, 0, 0.25);
      }
      .metric-chip {
        display: inline-block;
        padding: 0.25rem 0.7rem;
        margin: 0.15rem 0.35rem 0.15rem 0;
        border-radius: 999px;
        background: rgba(16, 185, 129, 0.16);
        border: 1px solid rgba(16, 185, 129, 0.28);
        font-size: 0.92rem;
      }
      .generated-id {
        font-size: 2rem;
        font-weight: 800;
        color: #34d399;
        letter-spacing: 0.04em;
        margin: 0.35rem 0 0.75rem 0;
      }
      div[data-testid="stFileUploaderDropzone"] {
        background: rgba(15, 23, 42, 0.82);
        border: 2px dashed rgba(52, 211, 153, 0.65);
      }
    </style>
    """,
    unsafe_allow_html=True,
)


def base62_from_bytes(raw_bytes: bytes, min_length: int = 11) -> str:
    number = int.from_bytes(raw_bytes, byteorder="big", signed=False)
    if number == 0:
        return "0" * min_length

    encoded = ""
    while number > 0:
        number, remainder = divmod(number, 62)
        encoded = BASE62_ALPHABET[remainder] + encoded

    return encoded.rjust(min_length, "0")[-min_length:]


def normalized(values: Iterable[float]) -> tuple[float, ...]:
    result = []
    for value in values:
        clamped = min(max(float(value), 0.0), 1.0)
        result.append(round(clamped, 6))
    return tuple(result)


def extract_demo_features(image_bytes: bytes) -> tuple[float, ...]:
    if not image_bytes:
        return normalized([0.0] * 16)

    length = len(image_bytes)
    chunk_size = max(length // 8, 1)
    byte_total = sum(image_bytes)
    unique_ratio = len(set(image_bytes)) / 256
    even_ratio = sum(1 for byte in image_bytes if byte % 2 == 0) / length
    high_ratio = sum(1 for byte in image_bytes if byte >= 128) / length

    features = [
        min(length / (1024 * 1024 * MAX_UPLOAD_SIZE_MB), 1.0),
        (byte_total / length) / 255,
        unique_ratio,
        even_ratio,
        high_ratio,
    ]

    for index in range(8):
        start = index * chunk_size
        end = length if index == 7 else min((index + 1) * chunk_size, length)
        chunk = image_bytes[start:end] or b"\x00"
        features.append((sum(chunk) / len(chunk)) / 255)

    digest = hashlib.sha256(image_bytes).digest()
    features.extend(byte / 255 for byte in digest[:3])
    return normalized(features)


def create_signature(image_bytes: bytes, side_label: str) -> EarSignature:
    image_kind = imghdr.what(None, h=image_bytes)
    if image_kind is None:
        raise ValueError("Unsupported or invalid image file.")

    features = extract_demo_features(image_bytes)
    side_code = {"Right": "R", "Left": "L", "Unknown": "U"}[side_label]
    serialized_features = side_code + "," + ",".join(f"{value:.6f}" for value in features)
    digest = hashlib.sha256(serialized_features.encode("utf-8") + b"|" + image_bytes).digest()
    short_id = base62_from_bytes(digest[:8], min_length=11)
    final_id = f"nptrm.ai {short_id}"
    return EarSignature(
        side_code=side_code,
        normalized_features=features,
        serialized_features=serialized_features,
        short_id=short_id,
        final_id=final_id,
    )


st.markdown(
    f"""
    <div class="hero-card">
      <h1 style="margin-bottom:0.35rem; color:#34d399;">{APP_TITLE}</h1>
      <p style="font-size:1.05rem; margin-bottom:0.3rem;">{APP_SUBTITLE}</p>
      <div>
        <span class="metric-chip">Deterministic demo ID</span>
        <span class="metric-chip">Uploaded-image dependent</span>
        <span class="metric-chip">No hardcoded feature vector</span>
      </div>
    </div>
    """,
    unsafe_allow_html=True,
)

st.write("")

with st.form("ear_id_form"):
    upload = st.file_uploader(
        "Upload an ear photo",
        type=["png", "jpg", "jpeg", "webp", "bmp", "gif"],
        help=(
            "Choose a clear ear image. For more stable IDs, keep lighting, framing, and crop "
            "quality consistent across uploads."
        ),
    )
    side = st.radio("Ear side", SUPPORTED_SIDES, horizontal=True)
    submitted = st.form_submit_button("Generate My NPTRM ID", use_container_width=True)

if upload is not None:
    file_size_mb = upload.size / (1024 * 1024)
    if file_size_mb > MAX_UPLOAD_SIZE_MB:
        st.error(f"Please upload an image smaller than {MAX_UPLOAD_SIZE_MB} MB.")
        st.stop()

    image_bytes = upload.getvalue()

    preview_col, tips_col = st.columns([1.1, 0.9], gap="large")
    with preview_col:
        st.image(image_bytes, caption=f"Preview: {upload.name}", use_container_width=True)
    with tips_col:
        st.markdown("### Capture tips")
        st.markdown(
            "- Use a single ear as the primary subject.\n"
            "- Avoid heavy shadows and motion blur.\n"
            "- Keep framing consistent if you compare results across uploads."
        )
        st.caption(
            "This demo now produces a repeatable ID from the uploaded file itself plus the selected "
            "ear side. It is still not a production biometric authentication pipeline."
        )

    if submitted:
        try:
            signature = create_signature(image_bytes=image_bytes, side_label=side)
        except ValueError as error:
            st.error(str(error))
        else:
            st.markdown('<div class="result-card">', unsafe_allow_html=True)
            st.success("SUCCESS — Your demo ID is ready.")
            st.markdown(f'<div class="generated-id">{signature.final_id}</div>', unsafe_allow_html=True)

            summary_col, audit_col = st.columns([0.8, 1.2], gap="large")
            with summary_col:
                st.markdown("### Summary")
                st.write(f"**Uploaded file:** {upload.name}")
                st.write(f"**Detected type:** {imghdr.what(None, h=image_bytes)}")
                st.write(f"**Ear side:** {side} ({signature.side_code})")
                st.write(f"**Feature count:** {len(signature.normalized_features)}")
                st.write(f"**Short ID:** `{signature.short_id}`")
            with audit_col:
                st.markdown("### Audit trail")
                st.code(signature.serialized_features, language="text")
                st.json(
                    {
                        "side": signature.side_code,
                        "feature_count": len(signature.normalized_features),
                        "features": [f"{value:.6f}" for value in signature.normalized_features],
                    }
                )

            st.info(
                "Improvement over the original demo: the generated ID now depends on the actual uploaded "
                "image bytes and derived statistics rather than a fixed, hardcoded feature vector."
            )
            st.warning(
                "This remains a demo-quality identifier. Production biometric systems require robust landmark "
                "extraction, invariance testing, security review, and privacy controls."
            )
            st.markdown("</div>", unsafe_allow_html=True)
elif submitted:
    st.error("Please upload an ear photo before generating an ID.")
else:
    st.caption("Upload an image to preview it and generate a deterministic demo ID.")
