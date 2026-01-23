from sqlalchemy import Column, BigInteger, Text, DateTime, ForeignKey
from sqlalchemy.sql import func
from database import Base


class ChatMessage(Base):
    """
    Chat Message with Server-Side Encryption (AES-256-GCM).

    Database stores ONLY encrypted data:
    - message_ciphertext: Encrypted message (base64)
    - iv: Initialization Vector - unique per message (base64)
    - auth_tag: Authentication tag for tamper detection (base64)

    Original 'message' column is REMOVED for security.
    Plaintext is NEVER stored in database.
    """
    __tablename__ = "chat_messages"

    id = Column(BigInteger, primary_key=True, index=True)
    room_id = Column(BigInteger, ForeignKey("chat_rooms.id"), nullable=False, index=True)
    sender_id = Column(BigInteger, ForeignKey("users.id"), nullable=False, index=True)

    # Encrypted message fields (AES-256-GCM)
    message_ciphertext = Column(Text, nullable=False)  # Encrypted message (base64)
    iv = Column(Text, nullable=False)                  # Initialization Vector (base64)
    auth_tag = Column(Text, nullable=False)            # Auth tag for integrity (base64)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
