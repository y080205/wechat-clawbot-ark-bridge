"""微信 CDN 媒体下载与解密。

对齐官方插件实现：
    URL  = {cdn_base}/download?encrypted_query_param=<encrypt_query_param>
    密文 = AES-128-ECB(PKCS7) 加密的原文件
    aes_key 有两种编码：base64(16 字节原文) 或 base64(32 字符 hex)
"""
from __future__ import annotations

import asyncio
import base64
import logging
from urllib.parse import quote, urlsplit

import httpx

from .aes_ecb import decrypt_pkcs7

_NATIVE_AES = None


def _load_native_aes():
    """首次处理图片才加载原生库，纯文字聊天不增加常驻内存。"""
    global _NATIVE_AES
    if _NATIVE_AES is None:
        try:
            from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
            _NATIVE_AES = (Cipher, algorithms, modes)
        except ImportError:
            _NATIVE_AES = False
    return _NATIVE_AES


def native_aes_available() -> bool:
    return _load_native_aes() is not False

log = logging.getLogger("wechat-bridge.media")

MAX_BYTES = 10 * 1024 * 1024
PURE_PY_LIMIT = 256 * 1024


class MediaError(RuntimeError):
    pass


def parse_aes_key(aes_key_b64: str) -> bytes:
    """把 CDNMedia.aes_key 解成 16 字节密钥（兼容两种编码）。"""
    if not aes_key_b64:
        raise MediaError("缺少 aes_key")
    try:
        decoded = base64.b64decode(aes_key_b64, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise MediaError(f"aes_key 不是合法 base64：{exc!r}") from exc
    if len(decoded) == 16:
        return decoded
    if len(decoded) == 32:
        try:
            return bytes.fromhex(decoded.decode("ascii"))
        except (UnicodeDecodeError, ValueError):
            pass
    raise MediaError(f"aes_key 解出来是 {len(decoded)} 字节，既不是 16 也不是 32 位 hex")


def _allowed_hosts(cdn_base: str) -> set[str]:
    hosts = {urlsplit(cdn_base).netloc.lower()}
    hosts.update({"novac2c.cdn.weixin.qq.com", "cdn.weixin.qq.com", "weixin.qq.com"})
    return {h for h in hosts if h}


def _valid_media_url(full: str, cdn_base: str) -> str:
    parsed = urlsplit(full)
    if parsed.scheme != "https":
        raise MediaError("媒体 URL 必须使用 HTTPS")
    if parsed.username or parsed.password:
        raise MediaError("媒体 URL 不能包含用户信息")
    if parsed.port:
        raise MediaError("媒体 URL 不能使用非标准端口")
    host = parsed.netloc.lower()
    allowed = _allowed_hosts(cdn_base)
    if host not in allowed and not any(host.endswith("." + h) for h in allowed):
        raise MediaError("媒体 URL 主机不在微信官方 CDN 白名单内")
    return full


def _build_url(media: dict, cdn_base: str) -> str:
    full = (media.get("full_url") or "").strip()
    if full:
        return _valid_media_url(full, cdn_base)
    param = (media.get("encrypt_query_param") or "").strip()
    if not param or not cdn_base:
        raise MediaError("媒体缺少 full_url / encrypt_query_param")
    return f"{cdn_base.rstrip('/')}/download?encrypted_query_param={quote(param, safe='')}"


def sniff_mime(buf: bytes) -> str:
    if buf.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if buf.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if buf[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if buf[:4] == b"RIFF" and buf[8:12] == b"WEBP":
        return "image/webp"
    if buf.startswith(b"#!AMR"):
        return "audio/amr"
    return "application/octet-stream"


def decrypt_aes(key: bytes, data: bytes) -> bytes:
    """优先用原生 AES；无依赖时回退纯 Python，结果与旧实现保持一致。"""
    native = _load_native_aes()
    if native is False:
        return decrypt_pkcs7(key, data)
    cipher, algorithms, modes = native
    decryptor = cipher(algorithms.AES(key), modes.ECB()).decryptor()
    plain = decryptor.update(data) + decryptor.finalize()
    if not plain:
        return plain
    pad = plain[-1]
    if 1 <= pad <= 16 and plain[-pad:] == bytes([pad]) * pad:
        return plain[:-pad]
    return plain


async def _download_limited(client: httpx.AsyncClient, url: str, label: str) -> bytes:
    """流式下载，Content-Length 或实际字节一超限就立即中止。"""
    try:
        async with client.stream("GET", url, timeout=30.0) as resp:
            if resp.status_code != 200:
                raise MediaError(f"{label} 下载 HTTP {resp.status_code}")
            length = resp.headers.get("Content-Length", "")
            if length.isdigit() and int(length) > MAX_BYTES:
                raise MediaError(f"{label} 太大（超过 {MAX_BYTES // 1024} KB），已停止下载")
            chunks: list[bytes] = []
            size = 0
            async for chunk in resp.aiter_bytes():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise MediaError(f"{label} 太大（超过 {MAX_BYTES // 1024} KB），已停止下载")
                chunks.append(chunk)
            return b"".join(chunks)
    except MediaError:
        raise
    except httpx.HTTPError as exc:
        raise MediaError(f"{label} 下载失败：{exc!r}") from exc


async def fetch_and_decrypt(
    client: httpx.AsyncClient, media: dict, cdn_base: str, *, aes_key: str = "", label: str = "media"
) -> bytes:
    """限量下载并在线程中解密，避免大图阻塞微信长轮询。"""
    buf = await _download_limited(client, _build_url(media, cdn_base), label)
    key_b64 = (aes_key or media.get("aes_key") or "").strip()
    if not key_b64:
        log.info("%s 无 aes_key，按明文处理", label)
        return buf
    if not native_aes_available() and len(buf) > PURE_PY_LIMIT:
        raise MediaError(f"{label} 超过 {PURE_PY_LIMIT // 1024} KB，当前环境缺少原生 AES 解码，已避免长时间卡住")
    key = parse_aes_key(key_b64)
    try:
        return await asyncio.to_thread(decrypt_aes, key, buf)
    except ValueError as exc:
        raise MediaError(f"{label} 解密失败：{exc}") from exc


def to_data_url(buf: bytes) -> str:
    mime = sniff_mime(buf)
    return f"data:{mime};base64,{base64.b64encode(buf).decode()}"
