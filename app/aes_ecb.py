"""纯 Python 的 AES-128-ECB 解密（PKCS7 去填充）。

为什么自己写而不装 cryptography：Termux（安卓平板）上装带 C 扩展的包要现场编译，
容易失败；这里的实现只依赖标准库，云主机和平板都能直接跑。
算法为 FIPS-197 标准的等价逆密码（InvShiftRows / InvSubBytes / InvMixColumns）。
"""
from __future__ import annotations


def _rotl8(x: int, s: int) -> int:
    return ((x << s) | (x >> (8 - s))) & 0xFF


def _build_sbox() -> tuple[list[int], list[int]]:
    sbox = [0] * 256
    p = q = 1
    while True:
        # p 按 GF(2^8) 乘 3 迭代，q 是 p 的乘法逆
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= (q << 1) & 0xFF
        q ^= (q << 2) & 0xFF
        q ^= (q << 4) & 0xFF
        q &= 0xFF
        if q & 0x80:
            q ^= 0x09
        x = q ^ _rotl8(q, 1) ^ _rotl8(q, 2) ^ _rotl8(q, 3) ^ _rotl8(q, 4)
        sbox[p] = x ^ 0x63
        if p == 1:
            break
    sbox[0] = 0x63
    inv = [0] * 256
    for i, v in enumerate(sbox):
        inv[v] = i
    return sbox, inv


SBOX, INV_SBOX = _build_sbox()
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36]

_ROUNDS = 10


def _xtime(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF


def _mul(a: int, b: int) -> int:
    out = 0
    for _ in range(8):
        if b & 1:
            out ^= a
        a = _xtime(a)
        b >>= 1
    return out


def _expand_key(key: bytes) -> list[int]:
    if len(key) != 16:
        raise ValueError(f"AES-128 需要 16 字节密钥，收到 {len(key)}")
    words = [int.from_bytes(key[i * 4 : i * 4 + 4], "big") for i in range(4)]
    for i in range(4, 4 * (_ROUNDS + 1)):
        temp = words[i - 1]
        if i % 4 == 0:
            temp = ((temp << 8) | (temp >> 24)) & 0xFFFFFFFF  # RotWord
            temp = (
                (SBOX[(temp >> 24) & 0xFF] << 24)
                | (SBOX[(temp >> 16) & 0xFF] << 16)
                | (SBOX[(temp >> 8) & 0xFF] << 8)
                | SBOX[temp & 0xFF]
            )  # SubWord
            temp ^= RCON[i // 4 - 1] << 24
        words.append(words[i - 4] ^ temp)
    return words


def _add_round_key(state: list[int], words: list[int], rnd: int) -> None:
    for c in range(4):
        w = words[rnd * 4 + c]
        state[4 * c] ^= (w >> 24) & 0xFF
        state[4 * c + 1] ^= (w >> 16) & 0xFF
        state[4 * c + 2] ^= (w >> 8) & 0xFF
        state[4 * c + 3] ^= w & 0xFF


def _inv_shift_rows(state: list[int]) -> None:
    # 第 r 行循环右移 r 位
    for r in range(1, 4):
        row = [state[r + 4 * c] for c in range(4)]
        for c in range(4):
            state[r + 4 * c] = row[(c - r) % 4]


def _inv_mix_columns(state: list[int]) -> None:
    for c in range(4):
        a = state[4 * c : 4 * c + 4]
        state[4 * c + 0] = _mul(a[0], 14) ^ _mul(a[1], 11) ^ _mul(a[2], 13) ^ _mul(a[3], 9)
        state[4 * c + 1] = _mul(a[0], 9) ^ _mul(a[1], 14) ^ _mul(a[2], 11) ^ _mul(a[3], 13)
        state[4 * c + 2] = _mul(a[0], 13) ^ _mul(a[1], 9) ^ _mul(a[2], 14) ^ _mul(a[3], 11)
        state[4 * c + 3] = _mul(a[0], 11) ^ _mul(a[1], 13) ^ _mul(a[2], 9) ^ _mul(a[3], 14)


def _decrypt_block(block: bytes, words: list[int]) -> bytes:
    state = list(block)
    _add_round_key(state, words, _ROUNDS)
    for rnd in range(_ROUNDS - 1, 0, -1):
        _inv_shift_rows(state)
        for i in range(16):
            state[i] = INV_SBOX[state[i]]
        _add_round_key(state, words, rnd)
        _inv_mix_columns(state)
    _inv_shift_rows(state)
    for i in range(16):
        state[i] = INV_SBOX[state[i]]
    _add_round_key(state, words, 0)
    return bytes(state)


def decrypt_raw(key: bytes, data: bytes) -> bytes:
    """AES-128-ECB 解密，不去填充。data 长度必须是 16 的整数倍。"""
    if len(data) % 16:
        raise ValueError("密文长度不是 16 的倍数")
    words = _expand_key(key)
    return b"".join(_decrypt_block(data[i : i + 16], words) for i in range(0, len(data), 16))


def decrypt_pkcs7(key: bytes, data: bytes) -> bytes:
    """AES-128-ECB 解密并去掉 PKCS7 填充（微信 CDN 媒体就是这套）。"""
    plain = decrypt_raw(key, data)
    if not plain:
        return plain
    pad = plain[-1]
    if 1 <= pad <= 16 and plain[-pad:] == bytes([pad]) * pad:
        return plain[:-pad]
    return plain
