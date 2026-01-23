"""
Server-Side Message Encryption using AES-256-GCM.

Industry Standard Implementation:
- AES-256-GCM for encryption + integrity (auth tag)
- Unique IV (nonce) for every message
- Base64 encoding for storage
"""

import os
import base64
from typing import Tuple, Optional
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from config.settings import settings
from config.logging_config import get_logger

logger = get_logger(__name__)


class MessageEncryption:
    """
    AES-256-GCM Encryption for chat messages.

    Why AES-256-GCM?
    - AES-256: 256-bit key (military grade)
    - GCM: Galois/Counter Mode provides both encryption AND integrity
    - Auth Tag: Detects if someone tampered with the ciphertext
    """

    def __init__(self):
        self._key: Optional[bytes] = None
        self._aesgcm: Optional[AESGCM] = None

    def _get_key(self) -> bytes:
        """
        Get encryption key from environment.
        Key must be exactly 32 bytes (256 bits) for AES-256.
        """
        if self._key is None:
            key_b64 = settings.CHAT_ENCRYPTION_KEY
            if not key_b64:
                raise ValueError("CHAT_ENCRYPTION_KEY not configured in environment")

            # Decode base64 key
            self._key = base64.b64decode(key_b64)

            # Validate key length (must be 32 bytes for AES-256)
            if len(self._key) != 32:
                raise ValueError(f"Encryption key must be 32 bytes, got {len(self._key)}")

            # Create AESGCM instance
            self._aesgcm = AESGCM(self._key)

        return self._key

    def _get_cipher(self) -> AESGCM:
        """Get AESGCM cipher instance."""
        if self._aesgcm is None:
            self._get_key()
        return self._aesgcm

    def encrypt(self, plaintext: str) -> Tuple[str, str, str]:
        """
        Encrypt a message using AES-256-GCM.

        Args:
            plaintext: Original message text

        Returns:
            Tuple of (ciphertext_b64, iv_b64, auth_tag_b64)
            All values are base64 encoded for safe storage

        How it works:
        1. Generate random 12-byte IV (nonce) - MUST be unique per message
        2. Encrypt plaintext with key + IV
        3. GCM automatically appends 16-byte auth tag to ciphertext
        4. Separate ciphertext and auth tag
        5. Base64 encode all for storage
        """
        cipher = self._get_cipher()

        # Generate random 12-byte IV (recommended size for GCM)
        # IV = Initialization Vector, also called Nonce
        iv = os.urandom(12)

        # Encrypt: returns ciphertext + auth_tag combined
        # GCM auth tag is always 16 bytes at the end
        plaintext_bytes = plaintext.encode('utf-8')
        ciphertext_with_tag = cipher.encrypt(iv, plaintext_bytes, None)

        # Split ciphertext and auth tag (last 16 bytes is auth tag)
        ciphertext = ciphertext_with_tag[:-16]
        auth_tag = ciphertext_with_tag[-16:]

        # Base64 encode for safe database storage
        ciphertext_b64 = base64.b64encode(ciphertext).decode('utf-8')
        iv_b64 = base64.b64encode(iv).decode('utf-8')
        auth_tag_b64 = base64.b64encode(auth_tag).decode('utf-8')

        return ciphertext_b64, iv_b64, auth_tag_b64

    def decrypt(self, ciphertext_b64: str, iv_b64: str, auth_tag_b64: str) -> str:
        """
        Decrypt a message using AES-256-GCM.

        Args:
            ciphertext_b64: Base64 encoded ciphertext
            iv_b64: Base64 encoded IV
            auth_tag_b64: Base64 encoded auth tag

        Returns:
            Original plaintext message

        Raises:
            InvalidTag: If message was tampered with

        How it works:
        1. Base64 decode all inputs
        2. Combine ciphertext + auth_tag (GCM expects them together)
        3. Decrypt with key + IV
        4. GCM automatically verifies auth tag (tamper detection)
        """
        cipher = self._get_cipher()

        # Base64 decode
        ciphertext = base64.b64decode(ciphertext_b64)
        iv = base64.b64decode(iv_b64)
        auth_tag = base64.b64decode(auth_tag_b64)

        # Combine ciphertext + auth_tag (GCM expects them together)
        ciphertext_with_tag = ciphertext + auth_tag

        # Decrypt and verify auth tag
        # If tampered, raises InvalidTag exception
        plaintext_bytes = cipher.decrypt(iv, ciphertext_with_tag, None)

        return plaintext_bytes.decode('utf-8')


# Singleton instance
message_encryption = MessageEncryption()


def encrypt_message(plaintext: str) -> Tuple[str, str, str]:
    """
    Encrypt a chat message.

    Args:
        plaintext: Original message

    Returns:
        (ciphertext, iv, auth_tag) - all base64 encoded
    """
    return message_encryption.encrypt(plaintext)


def decrypt_message(ciphertext: str, iv: str, auth_tag: str) -> str:
    """
    Decrypt a chat message.

    Args:
        ciphertext: Encrypted message (base64)
        iv: Initialization vector (base64)
        auth_tag: Authentication tag (base64)

    Returns:
        Original plaintext message
    """
    return message_encryption.decrypt(ciphertext, iv, auth_tag)
