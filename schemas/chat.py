from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from datetime import datetime


# ---------- COMMON RESPONSE ----------

class MessageResponse(BaseModel):
    message: str


# ---------- CREATE ROOM ----------

class CreateRoomRequest(BaseModel):
    type: str = Field(..., description="Room type: 'private' or 'group'")
    name: Optional[str] = Field(None, max_length=255)
    user_ids: List[int] = Field(..., min_length=1)


class CreateRoomResponse(BaseModel):
    id: int
    type: str
    name: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------- ADD/REMOVE USERS ----------

class AddUsersRequest(BaseModel):
    user_ids: List[int] = Field(..., min_length=1)


class AddUsersResponse(BaseModel):
    added_users: List[int]
    already_members: List[int]


class RemoveUserRequest(BaseModel):
    user_id: int


# ---------- ROOM MEMBERS ----------

class RoomMemberResponse(BaseModel):
    user_id: int
    username: str
    role: str
    joined_at: datetime


class RoomMembersResponse(BaseModel):
    room_id: int
    members: List[RoomMemberResponse]


# ---------- USER ROOMS ----------

class UserRoomResponse(BaseModel):
    id: int
    type: str
    name: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UserRoomsResponse(BaseModel):
    rooms: List[UserRoomResponse]


# ---------- SEND MESSAGE ----------

class SendMessageRequest(BaseModel):
    room_id: int
    message: str = Field(..., min_length=1, max_length=5000)


class SendMessageResponse(BaseModel):
    id: int
    room_id: int
    sender_id: int
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---------- GET MESSAGES ----------

class ChatMessageResponse(BaseModel):
    id: int
    sender_id: int
    message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GetMessagesResponse(BaseModel):
    room_id: int
    page: int
    limit: int
    messages: List[ChatMessageResponse]
