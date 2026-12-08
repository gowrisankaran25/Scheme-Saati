"""User, citizen profile and administrator models."""
from __future__ import annotations

from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db


def utcnow() -> datetime:
    return datetime.utcnow()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(150), nullable=False)
    phone = db.Column(db.String(15), nullable=True)
    role = db.Column(db.String(20), nullable=False, default="citizen")  # citizen | admin
    preferred_language = db.Column(db.String(5), nullable=False, default="en")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    email_verified = db.Column(db.Boolean, nullable=False, default=False)
    terms_accepted_at = db.Column(db.DateTime, nullable=True)

    failed_login_count = db.Column(db.Integer, nullable=False, default=0)
    locked_until = db.Column(db.DateTime, nullable=True)
    last_login_at = db.Column(db.DateTime, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    profile = db.relationship(
        "CitizenProfile", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    admin_record = db.relationship(
        "AdminUser", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    saved_schemes = db.relationship(
        "SavedScheme", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    documents = db.relationship(
        "UploadedDocument", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    applications = db.relationship(
        "Application", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    notifications = db.relationship(
        "Notification", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )
    chat_sessions = db.relationship(
        "ChatSession", back_populates="user", cascade="all, delete-orphan", lazy="dynamic"
    )

    # --- auth helpers -------------------------------------------------------
    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password, method="scrypt")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password or "")

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @property
    def display_name(self) -> str:
        return (self.full_name or self.email or "Citizen").split(" ")[0]

    @property
    def is_locked(self) -> bool:
        return bool(self.locked_until and self.locked_until > utcnow())

    def register_failed_login(self, max_attempts: int, lock_minutes: int) -> None:
        from datetime import timedelta

        self.failed_login_count = (self.failed_login_count or 0) + 1
        if self.failed_login_count >= max_attempts:
            self.locked_until = utcnow() + timedelta(minutes=lock_minutes)
            self.failed_login_count = 0

    def reset_login_failures(self) -> None:
        self.failed_login_count = 0
        self.locked_until = None
        self.last_login_at = utcnow()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User {self.email}>"


class CitizenProfile(db.Model):
    __tablename__ = "citizen_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )

    full_name = db.Column(db.String(150), nullable=True)
    date_of_birth = db.Column(db.Date, nullable=True)
    gender = db.Column(db.String(20), nullable=True)  # female | male | other
    state = db.Column(db.String(80), nullable=True)
    district = db.Column(db.String(100), nullable=True)
    area_type = db.Column(db.String(10), nullable=True)  # rural | urban

    occupation = db.Column(db.String(60), nullable=True)
    employment_sector = db.Column(db.String(20), nullable=True)  # organised | unorganised
    annual_income = db.Column(db.Integer, nullable=True)
    category = db.Column(db.String(20), nullable=True)  # general | obc | sc | st | ews
    family_size = db.Column(db.Integer, nullable=True)
    landholding_acres = db.Column(db.Float, nullable=True)
    education_level = db.Column(db.String(40), nullable=True)
    is_student = db.Column(db.Boolean, nullable=True)
    disability_percent = db.Column(db.Integer, nullable=True)
    marital_status = db.Column(db.String(20), nullable=True)

    has_aadhaar = db.Column(db.Boolean, nullable=True)
    has_bank_account = db.Column(db.Boolean, nullable=True)
    is_bpl = db.Column(db.Boolean, nullable=True)
    owns_pucca_house = db.Column(db.Boolean, nullable=True)
    ration_card_type = db.Column(db.String(20), nullable=True)  # aay | phh | apl | none
    is_street_vendor = db.Column(db.Boolean, nullable=True)
    is_artisan = db.Column(db.Boolean, nullable=True)
    has_business = db.Column(db.Boolean, nullable=True)
    is_woman_head = db.Column(db.Boolean, nullable=True)

    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    user = db.relationship("User", back_populates="profile")

    IMPORTANT_FIELDS = [
        "date_of_birth",
        "gender",
        "state",
        "district",
        "area_type",
        "occupation",
        "annual_income",
        "category",
        "family_size",
        "has_aadhaar",
        "has_bank_account",
    ]

    @property
    def age(self) -> int | None:
        from app.utils.validators import age_from_dob

        return age_from_dob(self.date_of_birth)

    @property
    def completion_percent(self) -> int:
        if not self.user:
            return 0
        total = len(self.IMPORTANT_FIELDS) + 2  # name + phone live on the user
        filled = 0
        if self.full_name or self.user.full_name:
            filled += 1
        if self.user.phone:
            filled += 1
        for field in self.IMPORTANT_FIELDS:
            value = getattr(self, field, None)
            if value is not None and value != "":
                filled += 1
        return int(round(filled / total * 100))

    @property
    def missing_fields(self) -> list[str]:
        missing = []
        for field in self.IMPORTANT_FIELDS:
            value = getattr(self, field, None)
            if value is None or value == "":
                missing.append(field)
        return missing

    def to_eligibility_context(self) -> dict:
        """Flat dictionary consumed by the eligibility engine and agents."""
        return {
            "full_name": self.full_name or (self.user.full_name if self.user else None),
            "age": self.age,
            "gender": self.gender,
            "state": self.state,
            "district": self.district,
            "area_type": self.area_type,
            "occupation": self.occupation,
            "employment_sector": self.employment_sector,
            "annual_income": self.annual_income,
            "category": self.category,
            "family_size": self.family_size,
            "landholding_acres": self.landholding_acres,
            "education_level": self.education_level,
            "is_student": self.is_student,
            "disability_percent": self.disability_percent,
            "marital_status": self.marital_status,
            "has_aadhaar": self.has_aadhaar,
            "has_bank_account": self.has_bank_account,
            "is_bpl": self.is_bpl,
            "owns_pucca_house": self.owns_pucca_house,
            "ration_card_type": self.ration_card_type,
            "is_street_vendor": self.is_street_vendor,
            "is_artisan": self.is_artisan,
            "has_business": self.has_business,
            "is_woman_head": self.is_woman_head,
        }

    def __repr__(self) -> str:  # pragma: no cover
        return f"<CitizenProfile user={self.user_id}>"


class AdminUser(db.Model):
    """Administrator metadata. Authentication still happens through `User`."""

    __tablename__ = "admin_users"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    admin_level = db.Column(db.String(20), nullable=False, default="manager")
    department = db.Column(db.String(120), nullable=True)
    last_action_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    user = db.relationship("User", back_populates="admin_record")
