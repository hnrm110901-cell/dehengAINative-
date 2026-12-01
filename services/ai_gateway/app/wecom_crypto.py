from __future__ import annotations

import base64
import hashlib
import os
import struct
import xml.etree.ElementTree as ET
from typing import Any
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


class WeComCryptError(ValueError):
    """企业微信回调签名或加解密异常。"""


class WXBizMsgCrypt:
    """企业微信官方回调加解密与 SHA1 验签实现（AES-256-CBC + PKCS7 32字节分组）。"""

    def __init__(self, token: str, encoding_aes_key: str, receive_id: str) -> None:
        if not (token and encoding_aes_key and receive_id):
            raise WeComCryptError("企业微信回调配置不完整（需 token / encoding_aes_key / corp_id）")
        self.token = token
        self.receive_id = receive_id
        key = base64.b64decode(encoding_aes_key + "=")
        if len(key) != 32:
            raise WeComCryptError("EncodingAESKey 解码长度必须为 32 字节")
        self.aes_key = key
        self.iv = key[:16]

    def calc_signature(self, timestamp: str, nonce: str, encrypt_text: str) -> str:
        items = sorted([self.token, timestamp, nonce, encrypt_text])
        return hashlib.sha1("".join(items).encode("utf-8")).hexdigest()

    def verify_signature(self, msg_signature: str, timestamp: str, nonce: str, encrypt_text: str) -> None:
        expected = self.calc_signature(timestamp, nonce, encrypt_text)
        if expected != msg_signature:
            raise WeComCryptError("企业微信回调签名校验失败")

    @staticmethod
    def _pkcs7_pad(data: bytes, block_size: int = 32) -> bytes:
        pad_len = block_size - (len(data) % block_size)
        if pad_len == 0:
            pad_len = block_size
        return data + bytes([pad_len] * pad_len)

    @staticmethod
    def _pkcs7_unpad(data: bytes) -> bytes:
        if not data:
            raise WeComCryptError("解密内容为空")
        pad = data[-1]
        if pad < 1 or pad > 32 or pad > len(data):
            raise WeComCryptError("PKCS7 填充非法")
        return data[:-pad]

    def encrypt_raw(self, plain_text: str) -> str:
        raw_msg = plain_text.encode("utf-8")
        packed = (
            os.urandom(16)
            + struct.pack("!I", len(raw_msg))
            + raw_msg
            + self.receive_id.encode("utf-8")
        )
        padded = self._pkcs7_pad(packed, 32)
        cipher = Cipher(algorithms.AES(self.aes_key), modes.CBC(self.iv))
        encryptor = cipher.encryptor()
        encrypted = encryptor.update(padded) + encryptor.finalize()
        return base64.b64encode(encrypted).decode("utf-8")

    def decrypt_raw(self, encrypt_text: str) -> str:
        cipher = Cipher(algorithms.AES(self.aes_key), modes.CBC(self.iv))
        decryptor = cipher.decryptor()
        padded = decryptor.update(base64.b64decode(encrypt_text)) + decryptor.finalize()
        plain = self._pkcs7_unpad(padded)
        if len(plain) < 20:
            raise WeComCryptError("解密报文长度不足")
        msg_len = struct.unpack("!I", plain[16:20])[0]
        msg_bytes = plain[20 : 20 + msg_len]
        from_receive_id = plain[20 + msg_len :].decode("utf-8")
        if from_receive_id != self.receive_id:
            raise WeComCryptError("CorpID 不匹配，已拒绝非法回调")
        return msg_bytes.decode("utf-8")

    def verify_url(self, msg_signature: str, timestamp: str, nonce: str, echostr: str) -> str:
        self.verify_signature(msg_signature, timestamp, nonce, echostr)
        return self.decrypt_raw(echostr)

    def decrypt_xml_message(
        self, xml_body: str, msg_signature: str, timestamp: str, nonce: str
    ) -> dict[str, Any]:
        root = ET.fromstring(xml_body)
        encrypt_node = root.find("Encrypt")
        if encrypt_node is None or not encrypt_node.text:
            raise WeComCryptError("回调 XML 缺少 Encrypt 节点")
        encrypt_text = encrypt_node.text.strip()
        self.verify_signature(msg_signature, timestamp, nonce, encrypt_text)
        decrypted_xml = self.decrypt_raw(encrypt_text)
        msg_root = ET.fromstring(decrypted_xml)
        result: dict[str, Any] = {}
        for child in msg_root:
            result[child.tag] = (child.text or "").strip()
        return result
