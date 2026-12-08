"""Authentication and citizen profile forms."""
from __future__ import annotations

from datetime import date

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    FloatField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.validators import (
    DataRequired,
    EqualTo,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)

from app.schemes.eligibility import FIELD_SPECS

STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh",
    "Goa", "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka",
    "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram",
    "Nagaland", "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu",
    "Telangana", "Tripura", "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman and Nicobar Islands", "Chandigarh", "Dadra and Nagar Haveli and Daman and Diu",
    "Delhi", "Jammu and Kashmir", "Ladakh", "Lakshadweep", "Puducherry",
]

OCCUPATIONS = [
    ("farmer", "Farmer / agriculture"),
    ("student", "Student"),
    ("daily_wage", "Daily wage worker"),
    ("salaried", "Salaried employee"),
    ("self_employed", "Self-employed"),
    ("street_vendor", "Street vendor"),
    ("artisan", "Artisan / craftsperson"),
    ("homemaker", "Homemaker"),
    ("unemployed", "Unemployed / looking for work"),
    ("retired", "Retired"),
    ("fisher", "Fisher"),
    ("weaver", "Weaver"),
    ("other", "Other"),
]

YES_NO = [("", "Not specified"), ("yes", "Yes"), ("no", "No")]


def email_address(message: str = "Enter a valid email address."):
    """Syntax-only email check.

    ``email_validator`` rejects reserved domains such as ``.local``, which the
    seeded demo accounts use.  Sign-up only needs a plausible address, and real
    delivery is not part of the flow, so we validate the shape ourselves.
    """

    def _validate(form, field):  # noqa: ANN001
        from app.utils.validators import is_valid_email

        if field.data and not is_valid_email(field.data.strip()):
            raise ValidationError(message)

    return _validate


class RegistrationForm(FlaskForm):
    full_name = StringField(
        "Full name", validators=[DataRequired(), Length(min=2, max=150)]
    )
    email = StringField(
        "Email address",
        validators=[
            DataRequired(),
            # Deliverability checks are skipped (offline hackathon deployments)
            # and reserved domains are allowed so the seeded .local accounts work.
            email_address(),
            Length(max=255),
        ],
    )
    phone = StringField(
        "Mobile number",
        validators=[
            Optional(),
            Regexp(r"^[0-9+\s-]{10,15}$", message="Enter a valid mobile number."),
        ],
    )
    password = PasswordField("Password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm password",
        validators=[DataRequired(), EqualTo("password", message="Passwords must match.")],
    )
    accept_terms = BooleanField(
        "I agree to the terms of use and privacy notice.", validators=[DataRequired()]
    )
    submit = SubmitField("Create free account")


class LoginForm(FlaskForm):
    email = StringField(
        "Email address",
        validators=[DataRequired(), email_address()],
    )
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Keep me signed in")
    submit = SubmitField("Sign in")


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField("Current password", validators=[DataRequired()])
    new_password = PasswordField("New password", validators=[DataRequired(), Length(min=8, max=128)])
    confirm_password = PasswordField(
        "Confirm new password",
        validators=[DataRequired(), EqualTo("new_password", message="Passwords must match.")],
    )
    submit = SubmitField("Update password")


class ProfileForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(min=2, max=150)])
    phone = StringField(
        "Mobile number",
        validators=[Optional(), Regexp(r"^[0-9+\s-]{10,15}$", message="Enter a valid mobile number.")],
    )
    date_of_birth = DateField("Date of birth", validators=[Optional()])
    gender = SelectField(
        "Gender",
        choices=[("", "Select"), ("female", "Female"), ("male", "Male"), ("other", "Other")],
        validators=[Optional()],
    )
    state = SelectField(
        "State", choices=[("", "Select")] + [(s, s) for s in STATES], validators=[Optional()]
    )
    district = StringField("District", validators=[Optional(), Length(max=100)])
    area_type = SelectField(
        "Area", choices=[("", "Select"), ("rural", "Rural"), ("urban", "Urban")], validators=[Optional()]
    )
    occupation = SelectField(
        "Occupation", choices=[("", "Select")] + OCCUPATIONS, validators=[Optional()]
    )
    employment_sector = SelectField(
        "Employment sector",
        choices=[("", "Select"), ("organised", "Organised"), ("unorganised", "Unorganised")],
        validators=[Optional()],
    )
    annual_income = IntegerField(
        "Annual household income (₹)",
        validators=[Optional(), NumberRange(min=0, max=100000000)],
    )
    category = SelectField(
        "Social category",
        choices=[
            ("", "Select"), ("general", "General"), ("obc", "OBC"),
            ("sc", "Scheduled Caste"), ("st", "Scheduled Tribe"), ("ews", "EWS"),
        ],
        validators=[Optional()],
    )
    family_size = IntegerField(
        "Family size", validators=[Optional(), NumberRange(min=1, max=50)]
    )
    landholding_acres = FloatField(
        "Agricultural landholding (acres)", validators=[Optional(), NumberRange(min=0, max=10000)]
    )
    education_level = SelectField(
        "Highest education",
        choices=[
            ("", "Select"), ("none", "No formal schooling"), ("school", "School"),
            ("plus_two", "Class 12"), ("graduate", "Graduate"), ("postgraduate", "Postgraduate"),
        ],
        validators=[Optional()],
    )
    is_student = SelectField("Currently studying", choices=YES_NO, validators=[Optional()])
    disability_percent = IntegerField(
        "Certified disability (%)", validators=[Optional(), NumberRange(min=0, max=100)]
    )
    marital_status = SelectField(
        "Marital status",
        choices=[
            ("", "Select"), ("single", "Single"), ("married", "Married"),
            ("widowed", "Widowed"), ("divorced", "Divorced"),
        ],
        validators=[Optional()],
    )
    has_aadhaar = SelectField("Aadhaar card", choices=YES_NO, validators=[Optional()])
    has_bank_account = SelectField("Bank account", choices=YES_NO, validators=[Optional()])
    is_bpl = SelectField("Below poverty line household", choices=YES_NO, validators=[Optional()])
    owns_pucca_house = SelectField("Owns a pucca house", choices=YES_NO, validators=[Optional()])
    ration_card_type = SelectField(
        "Ration card",
        choices=[
            ("", "Select"), ("aay", "AAY (Antyodaya)"), ("phh", "Priority household"),
            ("apl", "APL"), ("none", "No ration card"),
        ],
        validators=[Optional()],
    )
    is_street_vendor = SelectField("Street vendor", choices=YES_NO, validators=[Optional()])
    is_artisan = SelectField("Artisan / craftsperson", choices=YES_NO, validators=[Optional()])
    has_business = SelectField("Runs a small business", choices=YES_NO, validators=[Optional()])
    is_woman_head = SelectField("Woman head of household", choices=YES_NO, validators=[Optional()])
    submit = SubmitField("Save profile")

    def validate_date_of_birth(self, field):
        if field.data:
            today = date.today()
            if field.data > today:
                raise ValidationError("Date of birth cannot be in the future.")
            if today.year - field.data.year > 120:
                raise ValidationError("Please enter a valid date of birth.")


def yes_no_to_bool(value) -> bool | None:
    if value == "yes":
        return True
    if value == "no":
        return False
    return None


def bool_to_yes_no(value) -> str:
    if value is True:
        return "yes"
    if value is False:
        return "no"
    return ""


def populate_profile_form(form: ProfileForm, user, profile) -> None:
    form.full_name.data = profile.full_name or user.full_name
    form.phone.data = user.phone
    form.date_of_birth.data = profile.date_of_birth
    for field in (
        "gender", "state", "district", "area_type", "occupation", "employment_sector",
        "annual_income", "category", "family_size", "landholding_acres", "education_level",
        "disability_percent", "marital_status", "ration_card_type",
    ):
        field_obj = getattr(form, field)
        value = getattr(profile, field)
        field_obj.data = "" if value is None else value
    for field in (
        "is_student", "has_aadhaar", "has_bank_account", "is_bpl", "owns_pucca_house",
        "is_street_vendor", "is_artisan", "has_business", "is_woman_head",
    ):
        getattr(form, field).data = bool_to_yes_no(getattr(profile, field))


def occupation_label(value: str) -> str:
    return dict(OCCUPATIONS).get(value, (value or "Not specified").replace("_", " ").title())


def field_question(field: str) -> str:
    return FIELD_SPECS.get(field, {}).get("question", field.replace("_", " ").title())
