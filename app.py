import os
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import wraps
from urllib.parse import quote_plus

import click
from dotenv import load_dotenv

from flask import (
    Flask, render_template, redirect, url_for,
    flash, request, abort, session, make_response
)

from flask_sqlalchemy import SQLAlchemy
from flask_login import (
    LoginManager, UserMixin, login_user,
    logout_user, login_required, current_user
)

from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy import func


# =========================================================
# 1. ENVIRONMENT CONFIGURATION
# =========================================================

load_dotenv()

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY is missing. Configure it in .env.")

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = os.getenv("DB_PORT", "3307")
DB_NAME = os.getenv("DB_NAME", "maziwa_db")
DB_USER = os.getenv("DB_USER", "root")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")

DATABASE_URI = (
    f"mysql+pymysql://{quote_plus(DB_USER)}:"
    f"{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/"
    f"{DB_NAME}?charset=utf8mb4"
)


# =========================================================
# 2. FLASK CONFIGURATION
# =========================================================

app = Flask(__name__)

app.config.update(
    SECRET_KEY=SECRET_KEY,
    SQLALCHEMY_DATABASE_URI=DATABASE_URI,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={
        "pool_pre_ping": True,
        "pool_recycle": 280,
    },

    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=False,

    REMEMBER_COOKIE_HTTPONLY=True,
    REMEMBER_COOKIE_SECURE=False,

    PERMANENT_SESSION_LIFETIME=timedelta(minutes=5),
    SESSION_REFRESH_EACH_REQUEST=True,
)

db = SQLAlchemy(app)

login_manager = LoginManager(app)
login_manager.login_view = "login"
login_manager.login_message = "Please sign in to access MAZIWA."
login_manager.login_message_category = "warning"

csrf = CSRFProtect(app)

INACTIVITY_TIMEOUT = 300


# =========================================================
# 3. DATABASE MODELS
# =========================================================

class Department(db.Model):

    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    users = db.relationship("User", back_populates="department")


class Role(db.Model):

    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text)
    is_system_role = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    users = db.relationship("User", back_populates="role")


class Permission(db.Model):

    __tablename__ = "permissions"

    id = db.Column(db.Integer, primary_key=True)
    module = db.Column(db.String(100), nullable=False)
    action = db.Column(db.String(30), nullable=False)
    description = db.Column(db.String(255))

    __table_args__ = (
        db.UniqueConstraint(
            "module",
            "action",
            name="unique_module_action"
        ),
    )


class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    full_name = db.Column(db.String(150), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)

    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"))
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"))

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    last_login = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    role = db.relationship("Role", back_populates="users")
    department = db.relationship("Department", back_populates="users")

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    @property
    def is_system_administrator(self):
        return (
            self.role is not None
            and self.role.name == "System Administrator"
        )


# =========================================================
# 4. MILK RECEPTION MODEL
# =========================================================

class MilkReception(db.Model):

    __tablename__ = "milk_receptions"

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(40), unique=True, nullable=False, index=True)
    reception_date = db.Column(db.DateTime, nullable=False, index=True)
    milk_source = db.Column(db.String(150), nullable=False)

    quantity_received = db.Column(db.Numeric(12, 2), nullable=False)
    quantity_accepted = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    quantity_rejected = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    temperature = db.Column(db.Numeric(6, 2), nullable=False)
    fat_content = db.Column(db.Numeric(6, 2))
    acidity = db.Column(db.Numeric(6, 2))

    quality_status = db.Column(db.String(20), nullable=False, default="Pending")
    delivery_reference = db.Column(db.String(100))
    remarks = db.Column(db.Text)

    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])

    @property
    def status(self):

        if self.quality_status == "Pending":
            return "Pending"

        if self.quantity_accepted == 0:
            return "Rejected"

        if self.quantity_rejected == 0:
            return "Accepted"

        return "Partially Accepted"


# =========================================================
# 5. PRODUCTION MODEL
# =========================================================

class ProductionBatch(db.Model):

    __tablename__ = "production_batches"

    id = db.Column(db.Integer, primary_key=True)
    batch_reference = db.Column(db.String(40), unique=True, nullable=False, index=True)

    production_date = db.Column(db.DateTime, nullable=False, index=True)
    product_name = db.Column(db.String(150), nullable=False)

    milk_used = db.Column(db.Numeric(12, 2), nullable=False)
    output_quantity = db.Column(db.Numeric(12, 2), nullable=False)
    output_unit = db.Column(db.String(30), nullable=False)

    processing_loss = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))

    notes = db.Column(db.Text)
    status = db.Column(db.String(30), nullable=False, default="Completed")

    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])


# =========================================================
# 6. INVENTORY MODELS
# =========================================================

class InventoryItem(db.Model):

    __tablename__ = "inventory_items"

    id = db.Column(db.Integer, primary_key=True)
    product_name = db.Column(db.String(150), nullable=False)
    unit = db.Column(db.String(30), nullable=False)

    quantity = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    reorder_level = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("10.00"))

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    __table_args__ = (
        db.UniqueConstraint(
            "product_name",
            "unit",
            name="unique_inventory_product_unit"
        ),
    )

    @property
    def is_low_stock(self):
        return self.quantity <= self.reorder_level


class StockMovement(db.Model):

    __tablename__ = "stock_movements"

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(45), unique=True, nullable=False, index=True)

    inventory_item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id"), nullable=False)

    movement_type = db.Column(db.String(30), nullable=False)
    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    balance_after = db.Column(db.Numeric(12, 2), nullable=False)

    description = db.Column(db.String(255))
    source_reference = db.Column(db.String(50))

    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    inventory_item = db.relationship("InventoryItem")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])


# =========================================================
# 7. SALES MODEL
# =========================================================

class Sale(db.Model):

    __tablename__ = "sales"

    id = db.Column(db.Integer, primary_key=True)
    reference = db.Column(db.String(45), unique=True, nullable=False, index=True)

    sale_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    customer_name = db.Column(db.String(150), nullable=False)
    customer_phone = db.Column(db.String(30))

    inventory_item_id = db.Column(db.Integer, db.ForeignKey("inventory_items.id"), nullable=False)

    product_name = db.Column(db.String(150), nullable=False)
    unit = db.Column(db.String(30), nullable=False)

    quantity = db.Column(db.Numeric(12, 2), nullable=False)
    unit_price = db.Column(db.Numeric(12, 2), nullable=False)

    total_amount = db.Column(db.Numeric(14, 2), nullable=False)
    amount_paid = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))
    balance = db.Column(db.Numeric(14, 2), nullable=False, default=Decimal("0.00"))

    payment_method = db.Column(db.String(30), nullable=False)
    payment_status = db.Column(db.String(30), nullable=False)

    notes = db.Column(db.Text)

    recorded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)

    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    inventory_item = db.relationship("InventoryItem")
    recorded_by = db.relationship("User", foreign_keys=[recorded_by_id])

    @property
    def is_paid(self):
        return self.balance == Decimal("0.00")


# =========================================================
# 8. LOGIN MANAGEMENT AND SECURITY
# =========================================================

@login_manager.user_loader
def load_user(user_id):

    try:
        user = db.session.get(User, int(user_id))

        if user and not user.is_active:
            return None

        return user

    except (ValueError, TypeError):
        return None


@app.before_request
def enforce_session_security():

    # Login, static files and security endpoints are excluded.
    excluded_endpoints = {
        "login",
        "index",
        "static",
        "security_refresh_logout",
        "security_activity",
    }

    if request.endpoint in excluded_endpoints:
        return None

    if not current_user.is_authenticated:
        return None

    now = datetime.utcnow()
    last_activity = session.get("last_activity")

    if last_activity:

        try:
            last_activity = datetime.fromisoformat(last_activity)

            elapsed = (now - last_activity).total_seconds()

            if elapsed > INACTIVITY_TIMEOUT:

                logout_user()
                session.clear()

                flash(
                    "Your session expired after 5 minutes of inactivity. Please sign in again.",
                    "warning"
                )

                return redirect(url_for("login"))

        except (ValueError, TypeError):
            logout_user()
            session.clear()
            return redirect(url_for("login"))

    session["last_activity"] = now.isoformat()
    session.permanent = True

    return None


# =========================================================
# 9. DATABASE INITIALIZATION
# =========================================================

def initialize_database():

    db.create_all()

    default_departments = [
        "Management",
        "Milk Operations",
        "Production",
        "Quality Control",
        "Inventory",
        "Sales & Distribution",
        "Procurement & Finance",
        "Administration",
        "Staff",
    ]

    for name in default_departments:

        if not Department.query.filter_by(name=name).first():
            db.session.add(Department(name=name, is_active=True))

    default_roles = [
        {
            "name": "System Administrator",
            "description": "Full system access.",
            "is_system_role": True,
        },
        {
            "name": "Management",
            "description": "Management access based on permissions.",
            "is_system_role": False,
        },
        {
            "name": "Staff",
            "description": "Staff access based on permissions.",
            "is_system_role": False,
        },
    ]

    for role_data in default_roles:

        if not Role.query.filter_by(name=role_data["name"]).first():
            db.session.add(Role(**role_data))

    db.session.commit()


# =========================================================
# 10. ACCESS CONTROL
# =========================================================

def administrator_required(function):

    @wraps(function)
    @login_required
    def decorated_function(*args, **kwargs):

        if not current_user.is_system_administrator:
            abort(403)

        return function(*args, **kwargs)

    return decorated_function


# =========================================================
# 11. GENERAL HELPERS
# =========================================================

def money(value):

    return Decimal(str(value)).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


def get_or_create_inventory_item(product_name, unit):

    item = InventoryItem.query.filter_by(
        product_name=product_name,
        unit=unit
    ).with_for_update().first()

    if item is None:

        item = InventoryItem(
            product_name=product_name,
            unit=unit,
            quantity=Decimal("0.00"),
            reorder_level=Decimal("10.00")
        )

        db.session.add(item)
        db.session.flush()

    return item


def record_stock_movement(
    item,
    movement_type,
    quantity,
    description,
    source_reference=None
):

    movement = StockMovement(

        reference=(
            f"SM-{datetime.utcnow():%Y%m%d}-"
            f"{uuid.uuid4().hex[:8].upper()}"
        ),

        inventory_item_id=item.id,
        movement_type=movement_type,
        quantity=quantity,
        balance_after=item.quantity,
        description=description,
        source_reference=source_reference,
        recorded_by_id=current_user.id
    )

    db.session.add(movement)


def parse_decimal(value, field_name):

    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"Enter a valid {field_name}.")

    if not number.is_finite():
        raise ValueError(f"{field_name.capitalize()} must be a valid number.")

    return number


def get_active_administrator_count():

    return (
        User.query
        .join(Role)
        .filter(
            Role.name == "System Administrator",
            User.is_active.is_(True)
        )
        .count()
    )


def validate_email(email):

    email = email.strip().lower()

    if len(email) > 150 or "@" not in email:
        raise ValueError("Enter a valid email address.")

    local_part, separator, domain = email.partition("@")

    if not separator or not local_part or "." not in domain:
        raise ValueError("Enter a valid email address.")

    return email


def get_selected_department(department_id):

    if not department_id:
        raise ValueError("Please select a department.")

    try:
        department_id = int(department_id)
    except (ValueError, TypeError):
        raise ValueError("Invalid department selection.")

    department = db.session.get(Department, department_id)

    if department is None or not department.is_active:
        raise ValueError("The selected department is unavailable.")

    return department


def get_selected_role(role_id, allow_system_admin=False):

    if not role_id:
        raise ValueError("Please select a system role.")

    try:
        role_id = int(role_id)
    except (ValueError, TypeError):
        raise ValueError("Invalid role selection.")

    role = db.session.get(Role, role_id)

    if role is None:
        raise ValueError("The selected role does not exist.")

    if role.name == "System Administrator" and not allow_system_admin:
        raise ValueError(
            "The System Administrator role cannot be assigned through ordinary employee account creation or editing."
        )

    return role


# =========================================================
# 12. AUTHENTICATION ROUTES
# =========================================================

@app.route("/", methods=["GET"])
def index():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(url_for("dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):

            if not user.is_active:

                flash(
                    "Your account is inactive. Contact your administrator.",
                    "danger"
                )

                return redirect(url_for("login"))

            session.clear()

            login_user(user, remember=False, fresh=True)

            session.permanent = True
            session["last_activity"] = datetime.utcnow().isoformat()

            user.last_login = datetime.utcnow()
            db.session.commit()

            next_page = request.args.get("next")

            if (
                next_page
                and next_page.startswith("/")
                and not next_page.startswith("//")
                and "\\" not in next_page
            ):
                return redirect(next_page)

            return redirect(url_for("dashboard"))

        flash("Invalid email address or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():

    logout_user()
    session.clear()

    flash("You have successfully signed out.", "success")

    return redirect(url_for("login"))


# =========================================================
# 12A. SECURITY: LOGOUT ON PAGE REFRESH
# =========================================================

@app.route(
    "/security/refresh-logout",
    methods=["POST"]
)
@login_required
@csrf.exempt
def security_refresh_logout():

    logout_user()
    session.clear()

    response = make_response({"success": True})

    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"

    return response


# =========================================================
# 12B. SECURITY: ACTIVE SESSION HEARTBEAT
# =========================================================

@app.route(
    "/security/activity",
    methods=["POST"]
)
@login_required
@csrf.exempt
def security_activity():

    session["last_activity"] = datetime.utcnow().isoformat()
    session.permanent = True

    return {"success": True}


# =========================================================
# 13. LIVE MANAGEMENT DASHBOARD
# =========================================================

@app.route("/dashboard")
@login_required
def dashboard():

    now = datetime.now()

    today_start = datetime.combine(now.date(), time.min)
    tomorrow_start = datetime.combine(now.date(), time.max)

    total_milk_received = db.session.query(
        func.coalesce(func.sum(MilkReception.quantity_received), 0)
    ).scalar()

    today_production = db.session.query(
        func.coalesce(func.sum(ProductionBatch.output_quantity), 0)
    ).filter(
        ProductionBatch.production_date >= today_start,
        ProductionBatch.production_date <= tomorrow_start
    ).scalar()

    available_finished_products = db.session.query(
        func.coalesce(func.sum(InventoryItem.quantity), 0)
    ).scalar()

    today_sales = db.session.query(
        func.coalesce(func.sum(Sale.total_amount), 0)
    ).filter(
        Sale.sale_date >= today_start,
        Sale.sale_date <= tomorrow_start
    ).scalar()

    total_users = User.query.count()
    active_users = User.query.filter_by(is_active=True).count()

    total_departments = Department.query.filter_by(
        is_active=True
    ).count()

    return render_template(
        "dashboard.html",
        total_milk_received=total_milk_received,
        today_production=today_production,
        available_finished_products=available_finished_products,
        today_sales=today_sales,
        total_users=total_users,
        active_users=active_users,
        total_departments=total_departments,
        now=now
    )


# =========================================================
# 14. MILK RECEPTION
# =========================================================

@app.route("/milk", methods=["GET", "POST"])
@login_required
def milk_reception():

    if request.method == "POST":

        try:

            reception_date_text = request.form.get("reception_date", "").strip()
            milk_source = request.form.get("milk_source", "").strip()

            quantity_received_text = request.form.get("quantity_received", "").strip()
            quantity_accepted_text = request.form.get("quantity_accepted", "0").strip() or "0"
            quantity_rejected_text = request.form.get("quantity_rejected", "0").strip() or "0"

            temperature_text = request.form.get("temperature", "").strip()
            fat_content_text = request.form.get("fat_content", "").strip()
            acidity_text = request.form.get("acidity", "").strip()

            quality_status = request.form.get("quality_status", "Pending").strip()
            delivery_reference = request.form.get("delivery_reference", "").strip()
            remarks = request.form.get("remarks", "").strip()

            if not reception_date_text:
                raise ValueError("Reception date is required.")

            if not milk_source:
                raise ValueError("Milk source is required.")

            if not quantity_received_text or not temperature_text:
                raise ValueError("Quantity received and temperature are required.")

            try:
                reception_date = datetime.strptime(reception_date_text, "%Y-%m-%dT%H:%M")
            except ValueError:
                reception_date = datetime.strptime(reception_date_text, "%Y-%m-%dT%H:%M:%S")

            quantity_received = parse_decimal(quantity_received_text, "quantity received")
            quantity_accepted = parse_decimal(quantity_accepted_text, "accepted quantity")
            quantity_rejected = parse_decimal(quantity_rejected_text, "rejected quantity")
            temperature = parse_decimal(temperature_text, "temperature")

            fat_content = parse_decimal(fat_content_text, "fat content") if fat_content_text else None
            acidity = parse_decimal(acidity_text, "acidity") if acidity_text else None

            if quantity_received <= 0:
                raise ValueError("Quantity received must be greater than zero.")

            if quantity_accepted < 0 or quantity_rejected < 0:
                raise ValueError("Accepted and rejected quantities cannot be negative.")

            if fat_content is not None and not Decimal("0") <= fat_content <= Decimal("100"):
                raise ValueError("Fat content must be between 0 and 100.")

            if acidity is not None and acidity < 0:
                raise ValueError("Acidity cannot be negative.")

            if quality_status not in ["Pending", "Passed", "Failed"]:
                raise ValueError("Invalid quality assessment status.")

            if quality_status == "Pending":

                if quantity_accepted != 0 or quantity_rejected != 0:
                    raise ValueError("Pending milk cannot have accepted or rejected quantities.")

            elif quality_status == "Passed":

                if quantity_accepted + quantity_rejected != quantity_received:
                    raise ValueError("Accepted and rejected quantities must equal total received.")

            elif quality_status == "Failed":

                if quantity_accepted != 0:
                    raise ValueError("Failed milk cannot have accepted quantities.")

                if quantity_rejected != quantity_received:
                    raise ValueError("Failed milk must have its entire quantity rejected.")

            reference = (
                f"MR-{datetime.utcnow():%Y%m%d}-"
                f"{uuid.uuid4().hex[:8].upper()}"
            )

            reception = MilkReception(
                reference=reference,
                reception_date=reception_date,
                milk_source=milk_source,
                quantity_received=quantity_received,
                quantity_accepted=quantity_accepted,
                quantity_rejected=quantity_rejected,
                temperature=temperature,
                fat_content=fat_content,
                acidity=acidity,
                quality_status=quality_status,
                delivery_reference=delivery_reference or None,
                remarks=remarks or None,
                recorded_by_id=current_user.id
            )

            db.session.add(reception)
            db.session.commit()

            flash(f"Milk reception {reference} recorded successfully.", "success")

        except ValueError as error:

            db.session.rollback()
            flash(str(error), "danger")

        except Exception:

            db.session.rollback()
            app.logger.exception("Milk reception recording failed.")
            flash("An unexpected error occurred while recording milk reception.", "danger")

        return redirect(url_for("milk_reception"))

    receptions = MilkReception.query.order_by(
        MilkReception.reception_date.desc(),
        MilkReception.id.desc()
    ).all()

    totals = db.session.query(
        func.coalesce(func.sum(MilkReception.quantity_received), 0).label("received"),
        func.coalesce(func.sum(MilkReception.quantity_accepted), 0).label("accepted"),
        func.coalesce(func.sum(MilkReception.quantity_rejected), 0).label("rejected")
    ).one()

    pending_count = MilkReception.query.filter_by(
        quality_status="Pending"
    ).count()

    return render_template(
        "milk_reception.html",
        receptions=receptions,
        total_received=totals.received,
        total_accepted=totals.accepted,
        total_rejected=totals.rejected,
        pending_count=pending_count,
        now=datetime.now()
    )


# =========================================================
# 15. PRODUCTION
# =========================================================

def get_available_milk():

    accepted_total = db.session.query(
        func.coalesce(func.sum(MilkReception.quantity_accepted), 0)
    ).filter(
        MilkReception.quality_status == "Passed"
    ).scalar()

    allocated_total = db.session.query(
        func.coalesce(func.sum(ProductionBatch.milk_used), 0)
    ).scalar()

    return Decimal(str(accepted_total)) - Decimal(str(allocated_total))


@app.route("/production", methods=["GET", "POST"])
@login_required
def production():

    if request.method == "POST":

        try:

            production_date_text = request.form.get("production_date", "").strip()
            product_name = request.form.get("product_name", "").strip()
            milk_used_text = request.form.get("milk_used", "").strip()
            output_quantity_text = request.form.get("output_quantity", "").strip()
            output_unit = request.form.get("output_unit", "").strip()

            processing_loss_text = request.form.get("processing_loss", "0").strip() or "0"
            notes = request.form.get("notes", "").strip()

            if not production_date_text or not product_name:
                raise ValueError("Production date and product are required.")

            if not milk_used_text or not output_quantity_text:
                raise ValueError("Milk used and finished output are required.")

            if not output_unit:
                raise ValueError("Output measurement unit is required.")

            try:
                production_date = datetime.strptime(production_date_text, "%Y-%m-%dT%H:%M")
            except ValueError:
                production_date = datetime.strptime(production_date_text, "%Y-%m-%dT%H:%M:%S")

            milk_used = parse_decimal(milk_used_text, "milk used")
            output_quantity = parse_decimal(output_quantity_text, "output quantity")
            processing_loss = parse_decimal(processing_loss_text, "processing loss")

            if milk_used <= 0 or output_quantity <= 0:
                raise ValueError("Milk used and finished output must be greater than zero.")

            if processing_loss < 0:
                raise ValueError("Processing loss cannot be negative.")

            available_milk = get_available_milk()

            if milk_used > available_milk:
                raise ValueError(
                    f"Insufficient accepted milk. Available milk: {available_milk:.2f} litres."
                )

            batch_reference = (
                f"PB-{datetime.utcnow():%Y%m%d}-"
                f"{uuid.uuid4().hex[:8].upper()}"
            )

            batch = ProductionBatch(
                batch_reference=batch_reference,
                production_date=production_date,
                product_name=product_name,
                milk_used=milk_used,
                output_quantity=output_quantity,
                output_unit=output_unit,
                processing_loss=processing_loss,
                notes=notes or None,
                status="Completed",
                recorded_by_id=current_user.id
            )

            db.session.add(batch)
            db.session.flush()

            item = get_or_create_inventory_item(product_name, output_unit)

            item.quantity = Decimal(str(item.quantity)) + output_quantity

            record_stock_movement(
                item=item,
                movement_type="Production",
                quantity=output_quantity,
                description=f"Finished goods received from production batch {batch_reference}.",
                source_reference=batch_reference
            )

            db.session.commit()

            flash(
                f"Production batch {batch_reference} recorded. "
                f"{output_quantity} {output_unit} added to inventory.",
                "success"
            )

        except ValueError as error:

            db.session.rollback()
            flash(str(error), "danger")

        except Exception:

            db.session.rollback()
            app.logger.exception("Production recording failed.")
            flash("An unexpected error occurred while recording production.", "danger")

        return redirect(url_for("production"))

    batches = ProductionBatch.query.order_by(
        ProductionBatch.production_date.desc(),
        ProductionBatch.id.desc()
    ).all()

    available_milk = get_available_milk()

    total_milk_processed = db.session.query(
        func.coalesce(func.sum(ProductionBatch.milk_used), 0)
    ).scalar()

    total_output = db.session.query(
        func.coalesce(func.sum(ProductionBatch.output_quantity), 0)
    ).scalar()

    total_batches = ProductionBatch.query.count()

    total_losses = db.session.query(
        func.coalesce(func.sum(ProductionBatch.processing_loss), 0)
    ).scalar()

    return render_template(
        "production.html",
        batches=batches,
        available_milk=available_milk,
        total_milk_processed=total_milk_processed,
        total_output=total_output,
        total_batches=total_batches,
        total_losses=total_losses,
        now=datetime.now()
    )


# =========================================================
# 16. INVENTORY MANAGEMENT
# =========================================================

@app.route("/inventory")
@login_required
def inventory():

    items = InventoryItem.query.order_by(
        InventoryItem.product_name.asc(),
        InventoryItem.unit.asc()
    ).all()

    total_products = len(items)

    total_stock = sum(
        (Decimal(str(item.quantity)) for item in items),
        Decimal("0.00")
    )

    low_stock_count = sum(
        1 for item in items if item.is_low_stock
    )

    movements = StockMovement.query.order_by(
        StockMovement.created_at.desc(),
        StockMovement.id.desc()
    ).limit(50).all()

    total_movements = StockMovement.query.count()

    return render_template(
        "inventory.html",
        items=items,
        movements=movements,
        total_products=total_products,
        total_stock=total_stock,
        low_stock_count=low_stock_count,
        total_movements=total_movements,
        now=datetime.now()
    )


@app.route("/inventory/adjust", methods=["POST"])
@login_required
def inventory_adjust():

    try:

        product_name = request.form.get("product_name", "").strip()
        unit = request.form.get("unit", "").strip()
        quantity_text = request.form.get("quantity", "").strip()
        movement_type = request.form.get("movement_type", "").strip()
        description = request.form.get("description", "").strip()
        reorder_level_text = request.form.get("reorder_level", "10").strip() or "10"

        if not product_name or not unit:
            raise ValueError("Product name and unit are required.")

        if not quantity_text:
            raise ValueError("Quantity is required.")

        if movement_type not in ["Addition", "Deduction", "Damaged", "Expired"]:
            raise ValueError("Select a valid stock adjustment type.")

        quantity = parse_decimal(quantity_text, "quantity")
        reorder_level = parse_decimal(reorder_level_text, "reorder level")

        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if reorder_level < 0:
            raise ValueError("Reorder level cannot be negative.")

        item = get_or_create_inventory_item(product_name, unit)

        if movement_type == "Addition":

            item.quantity = Decimal(str(item.quantity)) + quantity
            recorded_quantity = quantity

        else:

            if quantity > Decimal(str(item.quantity)):
                raise ValueError(f"Insufficient stock. Available: {item.quantity} {unit}.")

            item.quantity = Decimal(str(item.quantity)) - quantity
            recorded_quantity = -quantity

        item.reorder_level = reorder_level

        record_stock_movement(
            item=item,
            movement_type=movement_type,
            quantity=recorded_quantity,
            description=description or movement_type,
            source_reference=None
        )

        db.session.commit()

        flash(
            f"Stock updated successfully. Current balance: {item.quantity} {item.unit}.",
            "success"
        )

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Inventory adjustment failed.")
        flash("Unable to update inventory. Please try again.", "danger")

    return redirect(url_for("inventory"))


# =========================================================
# 17. SALES MANAGEMENT
# =========================================================

@app.route("/sales", methods=["GET", "POST"])
@login_required
def sales():

    if request.method == "POST":

        try:

            customer_name = request.form.get("customer_name", "").strip()
            customer_phone = request.form.get("customer_phone", "").strip()

            inventory_item_id_text = request.form.get("inventory_item_id", "").strip()
            quantity_text = request.form.get("quantity", "").strip()
            unit_price_text = request.form.get("unit_price", "").strip()

            payment_method = request.form.get("payment_method", "").strip()
            amount_paid_text = request.form.get("amount_paid", "0").strip() or "0"
            notes = request.form.get("notes", "").strip()

            if not customer_name:
                raise ValueError("Customer name is required.")

            if not inventory_item_id_text:
                raise ValueError("Please select a finished product.")

            if not quantity_text or not unit_price_text:
                raise ValueError("Quantity and unit price are required.")

            if payment_method not in ["Cash", "M-Pesa", "Bank", "Credit"]:
                raise ValueError("Select a valid payment method.")

            try:
                inventory_item_id = int(inventory_item_id_text)
            except (ValueError, TypeError):
                raise ValueError("Invalid inventory product selection.")

            quantity = parse_decimal(quantity_text, "quantity")
            unit_price = parse_decimal(unit_price_text, "unit price")
            amount_paid = parse_decimal(amount_paid_text, "amount paid")

            if quantity <= 0:
                raise ValueError("Sale quantity must be greater than zero.")

            if unit_price <= 0:
                raise ValueError("Unit price must be greater than zero.")

            if amount_paid < 0:
                raise ValueError("Amount paid cannot be negative.")

            item = db.session.get(
                InventoryItem,
                inventory_item_id,
                with_for_update=True
            )

            if item is None:
                raise ValueError("The selected inventory product does not exist.")

            available_stock = Decimal(str(item.quantity))

            if quantity > available_stock:
                raise ValueError(
                    f"Insufficient stock. Available: {available_stock} {item.unit}."
                )

            total_amount = money(quantity * unit_price)
            amount_paid = money(amount_paid)

            if amount_paid > total_amount:
                raise ValueError("Amount paid cannot exceed the total sale amount.")

            balance = money(total_amount - amount_paid)

            if balance == Decimal("0.00"):
                payment_status = "Paid"
            elif amount_paid > Decimal("0.00"):
                payment_status = "Partially Paid"
            else:
                payment_status = "Pending"

            sale_reference = (
                f"SL-{datetime.utcnow():%Y%m%d}-"
                f"{uuid.uuid4().hex[:8].upper()}"
            )

            sale = Sale(
                reference=sale_reference,
                sale_date=datetime.utcnow(),
                customer_name=customer_name,
                customer_phone=customer_phone or None,
                inventory_item_id=item.id,
                product_name=item.product_name,
                unit=item.unit,
                quantity=quantity,
                unit_price=money(unit_price),
                total_amount=total_amount,
                amount_paid=amount_paid,
                balance=balance,
                payment_method=payment_method,
                payment_status=payment_status,
                notes=notes or None,
                recorded_by_id=current_user.id
            )

            item.quantity = available_stock - quantity

            db.session.add(sale)
            db.session.flush()

            record_stock_movement(
                item=item,
                movement_type="Sale",
                quantity=-quantity,
                description=f"Stock sold to {customer_name}. Sale reference: {sale_reference}.",
                source_reference=sale_reference
            )

            db.session.commit()

            flash(
                f"Sale {sale_reference} recorded successfully. "
                f"Total: KSh {total_amount:,.2f}. Payment status: {payment_status}.",
                "success"
            )

        except ValueError as error:

            db.session.rollback()
            flash(str(error), "danger")

        except Exception:

            db.session.rollback()
            app.logger.exception("Sales transaction failed.")
            flash(
                "An unexpected error occurred while recording the sale. No stock was deducted.",
                "danger"
            )

        return redirect(url_for("sales"))

    now = datetime.now()

    today_start = datetime.combine(now.date(), time.min)
    tomorrow_start = datetime.combine(now.date(), time.max)

    today_revenue = db.session.query(
        func.coalesce(func.sum(Sale.total_amount), 0)
    ).filter(
        Sale.sale_date >= today_start,
        Sale.sale_date <= tomorrow_start
    ).scalar()

    today_transactions = Sale.query.filter(
        Sale.sale_date >= today_start,
        Sale.sale_date <= tomorrow_start
    ).count()

    total_revenue = db.session.query(
        func.coalesce(func.sum(Sale.total_amount), 0)
    ).scalar()

    outstanding_credit = db.session.query(
        func.coalesce(func.sum(Sale.balance), 0)
    ).scalar()

    inventory_items = InventoryItem.query.filter(
        InventoryItem.quantity > 0
    ).order_by(
        InventoryItem.product_name.asc()
    ).all()

    sales_records = Sale.query.order_by(
        Sale.sale_date.desc(),
        Sale.id.desc()
    ).limit(100).all()

    return render_template(
        "sales.html",
        now=now,
        today_revenue=today_revenue,
        today_transactions=today_transactions,
        total_revenue=total_revenue,
        outstanding_credit=outstanding_credit,
        inventory_items=inventory_items,
        sales_records=sales_records
    )


# =========================================================
# 18. ADMINISTRATION
# =========================================================

@app.route("/administration", methods=["GET"])
@administrator_required
def administration():

    users = User.query.order_by(User.full_name.asc()).all()
    departments = Department.query.order_by(Department.name.asc()).all()
    roles = Role.query.order_by(Role.name.asc()).all()

    return render_template(
        "administration.html",
        users=users,
        departments=departments,
        roles=roles,
        now=datetime.now()
    )


# =========================================================
# 18A. CREATE EMPLOYEE ACCOUNT
# =========================================================

@app.route("/administration/users/create", methods=["POST"])
@administrator_required
def create_employee():

    try:

        full_name = request.form.get("full_name", "").strip()
        email = validate_email(request.form.get("email", ""))
        password = request.form.get("password", "")

        department = get_selected_department(request.form.get("department_id"))
        role = get_selected_role(request.form.get("role_id"))

        if len(full_name) < 2:
            raise ValueError("Enter the employee's full name.")

        if len(full_name) > 150:
            raise ValueError("The employee's name is too long.")

        if len(password) < 10:
            raise ValueError("The temporary password must contain at least 10 characters.")

        if User.query.filter_by(email=email).first():
            raise ValueError("An account with this email address already exists.")

        employee = User(
            full_name=full_name,
            email=email,
            department=department,
            role=role,
            is_active=True
        )

        employee.set_password(password)

        db.session.add(employee)
        db.session.commit()

        flash(f"Employee account for {full_name} created successfully.", "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Employee account creation failed.")
        flash("Unable to create the employee account. Please try again.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 18B. EDIT EMPLOYEE ACCOUNT
# =========================================================

@app.route("/administration/users/<int:user_id>/edit", methods=["POST"])
@administrator_required
def edit_employee(user_id):

    employee = db.session.get(User, user_id)

    if employee is None:
        abort(404)

    try:

        full_name = request.form.get("full_name", "").strip()
        email = validate_email(request.form.get("email", ""))

        department = get_selected_department(request.form.get("department_id"))

        role = get_selected_role(
            request.form.get("role_id"),
            allow_system_admin=employee.is_system_administrator
        )

        if len(full_name) < 2:
            raise ValueError("Enter the employee's full name.")

        if len(full_name) > 150:
            raise ValueError("The employee's name is too long.")

        existing_email = User.query.filter(
            User.email == email,
            User.id != employee.id
        ).first()

        if existing_email:
            raise ValueError("Another account already uses this email address.")

        if (
            employee.is_system_administrator
            and role.name != "System Administrator"
            and employee.is_active
            and get_active_administrator_count() <= 1
        ):
            raise ValueError(
                "You cannot remove the role of the last active System Administrator."
            )

        employee.full_name = full_name
        employee.email = email
        employee.department = department
        employee.role = role

        new_password = request.form.get("password", "").strip()

        if new_password:

            if len(new_password) < 10:
                raise ValueError("A new password must contain at least 10 characters.")

            employee.set_password(new_password)

        db.session.commit()

        flash(f"Employee account for {employee.full_name} updated successfully.", "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Employee account update failed.")
        flash("Unable to update the employee account.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 18C. ACTIVATE / DEACTIVATE EMPLOYEE ACCOUNT
# =========================================================

@app.route(
    "/administration/users/<int:user_id>/toggle-status",
    methods=["POST"]
)
@administrator_required
def toggle_employee_status(user_id):

    employee = db.session.get(User, user_id)

    if employee is None:
        abort(404)

    try:

        if employee.id == current_user.id:
            raise ValueError("You cannot deactivate your own administrator account.")

        if employee.is_active:

            if employee.is_system_administrator:

                if get_active_administrator_count() <= 1:
                    raise ValueError(
                        "You cannot deactivate the last active System Administrator."
                    )

            employee.is_active = False
            action_message = f"{employee.full_name}'s account has been deactivated."

        else:

            if employee.department is None or not employee.department.is_active:
                raise ValueError(
                    "The employee's department is inactive. Assign an active department before activating this account."
                )

            employee.is_active = True
            action_message = f"{employee.full_name}'s account has been activated."

        db.session.commit()
        flash(action_message, "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Employee status update failed.")
        flash("Unable to update the employee's account status.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 18D. CREATE DEPARTMENT
# =========================================================

@app.route("/administration/departments/create", methods=["POST"])
@administrator_required
def create_department():

    try:

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()

        if len(name) < 2:
            raise ValueError("Enter a valid department name.")

        if len(name) > 100:
            raise ValueError("Department name is too long.")

        existing = Department.query.filter(
            func.lower(Department.name) == name.lower()
        ).first()

        if existing:
            raise ValueError("A department with this name already exists.")

        department = Department(
            name=name,
            description=description or None,
            is_active=True
        )

        db.session.add(department)
        db.session.commit()

        flash(f"Department '{name}' created successfully.", "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Department creation failed.")
        flash("Unable to create the department.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 18E. ACTIVATE / DEACTIVATE DEPARTMENT
# =========================================================

@app.route(
    "/administration/departments/<int:department_id>/toggle-status",
    methods=["POST"]
)
@administrator_required
def toggle_department_status(department_id):

    department = db.session.get(Department, department_id)

    if department is None:
        abort(404)

    try:

        if department.is_active:

            active_users = User.query.filter_by(
                department_id=department.id,
                is_active=True
            ).count()

            if active_users:
                raise ValueError(
                    "This department has active employees. Reassign or deactivate those accounts first."
                )

            department.is_active = False
            message = f"Department '{department.name}' deactivated."

        else:

            department.is_active = True
            message = f"Department '{department.name}' activated."

        db.session.commit()
        flash(message, "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Department status update failed.")
        flash("Unable to update the department.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 18F. CREATE STANDARD SYSTEM ROLE
# =========================================================

@app.route("/administration/roles/create", methods=["POST"])
@administrator_required
def create_role():

    try:

        name = request.form.get("name", "").strip()
        description = request.form.get("description", "").strip()

        if len(name) < 2:
            raise ValueError("Enter a valid role name.")

        if len(name) > 100:
            raise ValueError("Role name is too long.")

        if name.lower() == "system administrator":
            raise ValueError("The System Administrator role is reserved.")

        existing = Role.query.filter(
            func.lower(Role.name) == name.lower()
        ).first()

        if existing:
            raise ValueError("A role with this name already exists.")

        role = Role(
            name=name,
            description=description or None,
            is_system_role=False
        )

        db.session.add(role)
        db.session.commit()

        flash(f"System role '{name}' created successfully.", "success")

    except ValueError as error:

        db.session.rollback()
        flash(str(error), "danger")

    except Exception:

        db.session.rollback()
        app.logger.exception("Role creation failed.")
        flash("Unable to create the system role.", "danger")

    return redirect(url_for("administration"))


# =========================================================
# 19. SECURITY: NO-CACHE HEADERS AND BROWSER SCRIPT
# =========================================================

@app.after_request
def apply_security_headers(response):

    if current_user.is_authenticated:

        response.headers["Cache-Control"] = (
            "no-store, no-cache, must-revalidate, max-age=0, private"
        )

        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"

    # Add the browser security script to authenticated HTML pages.
    if (
        current_user.is_authenticated
        and response.mimetype == "text/html"
        and response.status_code == 200
    ):

        security_script = """
<script>
(function () {
    "use strict";

    const LOGIN_URL = "/login";
    const LOGOUT_URL = "/security/refresh-logout";
    const ACTIVITY_URL = "/security/activity";

    const TIMEOUT = 5 * 60 * 1000;
    const HEARTBEAT_INTERVAL = 30000;

    let inactivityTimer = null;
    let lastInteraction = Date.now();
    let logoutStarted = false;

    function logoutUser(message) {
        if (logoutStarted) return;

        logoutStarted = true;

        if (message) {
            try {
                sessionStorage.setItem("maziwa_logout_message", message);
            } catch (e) {}
        }

        fetch(LOGOUT_URL, {
            method: "POST",
            credentials: "same-origin",
            cache: "no-store"
        }).finally(function () {
            window.location.replace(LOGIN_URL);
        });
    }

    function resetInactivityTimer() {
        if (logoutStarted) return;

        lastInteraction = Date.now();

        clearTimeout(inactivityTimer);

        inactivityTimer = setTimeout(function () {
            logoutUser("Your session expired after 5 minutes of inactivity. Please sign in again.");
        }, TIMEOUT);
    }

    const activityEvents = [
        "mousedown",
        "mousemove",
        "keydown",
        "scroll",
        "touchstart",
        "click"
    ];

    activityEvents.forEach(function (eventName) {
        document.addEventListener(eventName, resetInactivityTimer, {
            passive: true
        });
    });

    // Send activity to the server while the user is actively working.
    setInterval(function () {
        if (logoutStarted) return;

        const elapsed = Date.now() - lastInteraction;

        if (elapsed < TIMEOUT) {
            fetch(ACTIVITY_URL, {
                method: "POST",
                credentials: "same-origin",
                cache: "no-store"
            }).catch(function () {});
        }
    }, HEARTBEAT_INTERVAL);

    // Detect a browser refresh and immediately terminate the session.
    const navigationEntries = performance.getEntriesByType("navigation");

    if (
        navigationEntries.length > 0 &&
        navigationEntries[0].type === "reload"
    ) {
        document.documentElement.style.visibility = "hidden";

        logoutUser("You were signed out because the page was refreshed. Please sign in again.");
        return;
    }

    // Handle browser Back/Forward cache restoration.
    window.addEventListener("pageshow", function (event) {
        if (event.persisted) {
            window.location.replace(LOGIN_URL);
        }
    });

    // Prevent a page restored from cache from remaining visible.
    window.addEventListener("pagehide", function () {
        clearTimeout(inactivityTimer);
    });

    resetInactivityTimer();

})();
</script>
"""

        html = response.get_data(as_text=True)

        if "</body>" in html:
            html = html.replace(
                "</body>",
                security_script + "\\n</body>",
                1
            )

            response.set_data(html)

    return response


# =========================================================
# 20. ERROR HANDLERS
# =========================================================

@app.errorhandler(403)
def forbidden(error):

    return render_template(
        "base.html",
        error_message="You do not have permission to access this area.",
        now=datetime.now()
    ), 403


@app.errorhandler(404)
def page_not_found(error):

    return render_template(
        "base.html",
        error_message="The requested page could not be found.",
        now=datetime.now()
    ), 404


# =========================================================
# 21. CREATE SYSTEM ADMINISTRATOR
# =========================================================

@app.cli.command("create-admin")
def create_admin():

    with app.app_context():

        initialize_database()

        existing_admin = (
            User.query
            .join(Role)
            .filter(Role.name == "System Administrator")
            .first()
        )

        if existing_admin:
            click.echo("A System Administrator account already exists.")
            return

        click.echo("\\nMAZIWA - Create System Administrator\\n")

        full_name = click.prompt("Administrator full name").strip()
        email = click.prompt("Administrator email").strip().lower()

        password = click.prompt(
            "Enter administrator password",
            hide_input=True,
            confirmation_prompt="Confirm administrator password"
        )

        if not full_name or not email:
            click.echo("Name and email are required.")
            return

        if len(password) < 10:
            click.echo("Password must contain at least 10 characters.")
            return

        if User.query.filter_by(email=email).first():
            click.echo("This email address is already registered.")
            return

        role = Role.query.filter_by(name="System Administrator").first()
        department = Department.query.filter_by(name="Administration").first()

        administrator = User(
            full_name=full_name,
            email=email,
            role=role,
            department=department,
            is_active=True
        )

        administrator.set_password(password)

        db.session.add(administrator)
        db.session.commit()

        click.echo("\\nSystem Administrator created successfully!")
        click.echo(f"Login email: {email}")


# =========================================================
# 22. APPLICATION STARTUP
# =========================================================

if __name__ == "__main__":

    with app.app_context():
        initialize_database()

    print("\\n======================================")
    print(" MAZIWA DAIRY MANAGEMENT SYSTEM")
    print("======================================")
    print(" Database: Connected during startup")
    print(" Security: 5-minute inactivity timeout")
    print(" Security: Logout on page refresh")
    print(" Address: http://127.0.0.1:5002")
    print("======================================\\n")

    app.run(
        host="127.0.0.1",
        port=5002,
        debug=True
    )