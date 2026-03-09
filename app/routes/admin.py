from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import current_user
from functools import wraps
from app.extensions import db
from app.models import User, MeterModel, Notification
from app.decorators import admin_required, advanced_required
import secrets
import string

bp = Blueprint('admin', __name__, url_prefix='/admin')

# Декораторы (уже есть)
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

def advanced_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role not in ['advanced', 'admin']:
            abort(403)
        return f(*args, **kwargs)
    return decorated_function

# --- Управление пользователями ---
@bp.route('/users')
@admin_required
def users_list():
    users = User.query.all()
    return render_template('admin/users.html', users=users)

@bp.route('/users/create', methods=['GET', 'POST'])
@admin_required
def user_create():
    if request.method == 'POST':
        badge = request.form.get('badge')
        full_name = request.form.get('full_name')
        role = request.form.get('role')
        if not badge or not full_name or not role:
            flash('Все поля обязательны', 'danger')
            return redirect(url_for('admin.user_create'))
        existing = User.query.filter_by(badge_number=badge).first()
        if existing:
            flash('Пользователь с таким табельным номером уже существует', 'danger')
            return redirect(url_for('admin.user_create'))
        alphabet = string.ascii_letters + string.digits
        password = ''.join(secrets.choice(alphabet) for _ in range(8))
        user = User(
            badge_number=badge,
            full_name=full_name,
            role=role,
            force_password_change=True,
            is_active=True
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        flash(f'Пользователь создан. Пароль: {password}', 'success')
        return redirect(url_for('admin.users_list'))
    return render_template('admin/user_create.html')

@bp.route('/users/<int:user_id>/reset-password', methods=['POST'])
@admin_required
def user_reset_password(user_id):
    user = User.query.get_or_404(user_id)
    alphabet = string.ascii_letters + string.digits
    new_password = ''.join(secrets.choice(alphabet) for _ in range(8))
    user.set_password(new_password)
    user.force_password_change = True
    db.session.commit()
    flash(f'Новый пароль для {user.full_name}: {new_password}', 'success')
    return redirect(url_for('admin.users_list'))

@bp.route('/users/<int:user_id>/toggle-active', methods=['POST'])
@admin_required
def user_toggle_active(user_id):
    if user_id == current_user.id:
        flash('Нельзя деактивировать самого себя', 'danger')
        return redirect(url_for('admin.users_list'))
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    status = 'активирован' if user.is_active else 'деактивирован'
    flash(f'Пользователь {user.full_name} {status}', 'success')
    return redirect(url_for('admin.users_list'))

# --- Управление моделями приборов ---
@bp.route('/models')
@admin_required
def models_list():
    models = MeterModel.query.all()
    return render_template('admin/models.html', models=models)

@bp.route('/models/create', methods=['GET', 'POST'])
@admin_required
def model_create():
    if request.method == 'POST':
        name = request.form.get('name')
        if not name:
            flash('Название модели обязательно', 'danger')
            return redirect(url_for('admin.model_create'))
        existing = MeterModel.query.filter_by(name=name).first()
        if existing:
            flash('Модель с таким названием уже существует', 'danger')
            return redirect(url_for('admin.model_create'))
        model = MeterModel(name=name, is_active=True)
        db.session.add(model)
        db.session.commit()
        flash(f'Модель "{name}" создана', 'success')
        return redirect(url_for('admin.models_list'))
    return render_template('admin/model_create.html')

@bp.route('/models/<int:model_id>/edit', methods=['GET', 'POST'])
@admin_required
def model_edit(model_id):
    model = MeterModel.query.get_or_404(model_id)
    if request.method == 'POST':
        name = request.form.get('name')
        if not name:
            flash('Название модели обязательно', 'danger')
            return redirect(url_for('admin.model_edit', model_id=model_id))
        existing = MeterModel.query.filter(MeterModel.name == name, MeterModel.id != model_id).first()
        if existing:
            flash('Модель с таким названием уже существует', 'danger')
            return redirect(url_for('admin.model_edit', model_id=model_id))
        model.name = name
        db.session.commit()
        flash('Модель обновлена', 'success')
        return redirect(url_for('admin.models_list'))
    return render_template('admin/model_edit.html', model=model)

@bp.route('/models/<int:model_id>/toggle-active', methods=['POST'])
@admin_required
def model_toggle_active(model_id):
    model = MeterModel.query.get_or_404(model_id)
    model.is_active = not model.is_active
    db.session.commit()
    status = 'активирована' if model.is_active else 'деактивирована'
    flash(f'Модель "{model.name}" {status}', 'success')
    return redirect(url_for('admin.models_list'))

# --- Уведомления ---
@bp.route('/notifications')
@admin_required
def notifications():
    page = request.args.get('page', 1, type=int)
    per_page = 20
    notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).paginate(page=page, per_page=per_page)
    unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
    return render_template('admin/notifications.html', notifications=notifications, unread_count=unread_count)

@bp.route('/notifications/<int:notif_id>/read', methods=['POST'])
@admin_required
def mark_read(notif_id):
    notif = Notification.query.get_or_404(notif_id)
    if notif.user_id != current_user.id:
        abort(403)
    notif.is_read = True
    db.session.commit()
    return redirect(url_for('admin.notifications'))

@bp.route('/notifications/read-all', methods=['POST'])
@admin_required
def mark_all_read():
    Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
    db.session.commit()
    return redirect(url_for('admin.notifications'))

@bp.route('/notifications/<int:notif_id>/delete', methods=['POST'])
@admin_required
def delete_notification(notif_id):
    notif = Notification.query.get_or_404(notif_id)
    if notif.user_id != current_user.id:
        abort(403)
    db.session.delete(notif)
    db.session.commit()
    return redirect(url_for('admin.notifications'))