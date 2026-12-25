from pydantic import BaseModel, Field

class WechatLoginIn(BaseModel):
    code: str = Field(min_length=1)
    nickname: str | None = None
    avatar_url: str | None = None

class CharacterIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    relation: str | None = None
    call_me: str | None = None
    description_mode: str = "simple"  # simple / detailed
    simple_description: str | None = None
    life_timeline: str | None = None
    personality: str | None = None

class CharacterOut(CharacterIn):
    id: str
    role_type_key: str = "memorial"
    accompanied_days: int = 0
    class Config: from_attributes = True
