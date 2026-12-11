"""Pydantic request/response models."""
from __future__ import annotations

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "standard", "child"]
Ownership = Literal["not_owned", "owned", "wishlist"]
BuildStatus = Literal["not_started", "building", "completed", "partial", "disassembled", "incomplete"]
Language = Literal["en", "de"]
ThemePref = Literal["system", "light", "dark"]
UiMode = Literal["full", "simple"]


def _optional_password(v: str) -> str:
    """Passwords are optional: empty means "no password", otherwise at least 8 characters."""
    if v and len(v) < 8:
        raise ValueError("password must be empty or at least 8 characters")
    return v


OptionalPassword = Annotated[str, Field(max_length=256), AfterValidator(_optional_password)]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---- auth / users -------------------------------------------------------------------
class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(default="", max_length=256)


class SetupIn(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.@-]+$")
    display_name: str = Field(default="", max_length=128)
    password: OptionalPassword = ""
    language: Language | None = None


class UserOut(ORM):
    id: int
    username: str
    display_name: str
    role: Role
    is_active: bool
    can_import: bool
    can_upload: bool
    can_edit_catalog: bool
    language: str | None
    theme: str
    ui_mode: str
    has_password: bool
    avatar: str | None
    must_change_password: bool
    created_at: datetime
    last_login_at: datetime | None


class MeOut(UserOut):
    permissions: dict[str, bool]


class ProfileIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=128)
    language: Language | None = None
    theme: ThemePref | None = None
    ui_mode: UiMode | None = None


class PasswordChangeIn(BaseModel):
    current_password: str = ""
    new_password: OptionalPassword = ""


class UserCreateIn(BaseModel):
    username: str = Field(min_length=2, max_length=64, pattern=r"^[A-Za-z0-9_.@-]+$")
    display_name: str = Field(default="", max_length=128)
    password: OptionalPassword = ""
    role: Role = "standard"
    ui_mode: UiMode | None = None
    can_import: bool | None = None
    can_upload: bool | None = None
    can_edit_catalog: bool | None = None
    language: Language | None = None


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(default=None, max_length=128)
    ui_mode: UiMode | None = None
    role: Role | None = None
    is_active: bool | None = None
    can_import: bool | None = None
    can_upload: bool | None = None
    can_edit_catalog: bool | None = None


class PasswordResetIn(BaseModel):
    new_password: OptionalPassword = ""
    must_change: bool = True


# ---- catalog --------------------------------------------------------------------------
class ManualOut(ORM):
    id: int
    set_id: int
    name: str
    booklet_number: int
    language: str
    description: str
    file_size: int
    sha256: str
    page_count: int | None
    source_url: str | None
    original_filename: str
    created_at: datetime


class SetIn(BaseModel):
    # Optional for non-LEGO items: an item number is generated from brand and name when empty.
    set_number: str = Field(default="", max_length=32, pattern=r"^[A-Za-z0-9._-]*$")
    name: str = Field(min_length=1, max_length=255)
    brand: str = Field(default="LEGO", max_length=64)
    theme: str = Field(default="", max_length=128)
    subtheme: str = Field(default="", max_length=128)
    year: int | None = Field(default=None, ge=1932, le=2100)
    pieces: int | None = Field(default=None, ge=0, le=100000)
    age_label: str = Field(default="", max_length=16)
    age_min: float | None = Field(default=None, ge=0, le=99)
    description: str = Field(default="", max_length=20000)
    keywords: str = Field(default="", max_length=2000)
    image_url: str | None = Field(default=None, max_length=1024)
    instructions_url: str | None = Field(default=None, max_length=1024)

    @field_validator("image_url", "instructions_url")
    @classmethod
    def _http(cls, v: str | None) -> str | None:
        if v and not v.startswith(("http://", "https://")):
            raise ValueError("must be an http(s) URL")
        return v or None


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    slug: str | None = Field(default=None, max_length=255)


class SetUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    brand: str | None = Field(default=None, max_length=64)
    theme: str | None = Field(default=None, max_length=128)
    subtheme: str | None = Field(default=None, max_length=128)
    year: int | None = Field(default=None, ge=1932, le=2100)
    pieces: int | None = Field(default=None, ge=0, le=100000)
    age_label: str | None = Field(default=None, max_length=16)
    age_min: float | None = Field(default=None, ge=0, le=99)
    description: str | None = Field(default=None, max_length=20000)
    keywords: str | None = Field(default=None, max_length=2000)
    instructions_url: str | None = Field(default=None, max_length=1024)
    categories: list[CategoryIn] | None = Field(default=None, max_length=50)


class CollectionIn(BaseModel):
    ownership: Ownership | None = None
    quantity: int | None = Field(default=None, ge=1, le=999)
    purchase_date: date | None = None
    purchase_price: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, max_length=8)
    location: str | None = Field(default=None, max_length=255)
    notes: str | None = Field(default=None, max_length=10000)
    wishlist_priority: int | None = Field(default=None, ge=1, le=5)
    wishlist_notes: str | None = Field(default=None, max_length=10000)
    target_price: float | None = Field(default=None, ge=0)


class BuildIn(BaseModel):
    status: BuildStatus | None = None
    notes: str | None = Field(default=None, max_length=10000)
    missing_pieces: str | None = Field(default=None, max_length=10000)
    started_on: date | None = None
    completed_on: date | None = None


class SessionNotesIn(BaseModel):
    notes: str = Field(default="", max_length=10000)


class ProgressIn(BaseModel):
    page: int = Field(ge=1, le=100000)
    zoom: float = Field(default=1.0, ge=0.1, le=10)
    zoom_mode: Literal["width", "page", "custom"] = "width"


class ManualUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    booklet_number: int | None = Field(default=None, ge=0, le=999)
    language: str | None = Field(default=None, max_length=16)
    description: str | None = Field(default=None, max_length=10000)


# ---- discover -----------------------------------------------------------------------
class ImportBookletIn(BaseModel):
    url: str = Field(max_length=1024)
    name: str = Field(default="", max_length=255)
    booklet_number: int | None = Field(default=None, ge=0, le=999)
    language: str = Field(default="", max_length=16)


class ImportIn(BaseModel):
    provider: str = "lego"
    set_number: str = Field(min_length=3, max_length=32)
    locale: str = "en-us"
    booklets: list[ImportBookletIn] = Field(default_factory=list, max_length=50)
    include_image: bool = True
    metadata: SetIn | None = None
    mark_owned: bool = False  # "I own this": marks the set owned for the importing user


class BulkImportIn(BaseModel):
    provider: str = "lego"
    set_numbers: list[str] = Field(min_length=1, max_length=100)
    locale: str = "en-us"
    include_image: bool = True
    include_additional: bool = True
    mark_owned: bool = False


class BackupScheduleIn(BaseModel):
    enabled: bool
    interval_hours: float = Field(ge=1, le=24 * 30)
    keep: int = Field(ge=1, le=100)


class RestoreIn(BaseModel):
    confirm: str
