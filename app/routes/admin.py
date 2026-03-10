from flask import Blueprint, render_template, redirect, url_for, flash, request, abort, current_app
from flask_login import current_user
from functools import wraps
from app.extensions import db
from app.models import User, MeterModel, Notification, OldFile, AuditLog, OCRCorrection, MeterProfile, Verification
from app.decorators import admin_required, advanced_required
import secrets
import string
import os

# Изменено имя blueprint'а с 'admin' на 'admin_ui'
bp = Blueprint('admin_ui', __name__, url_prefix='/admin')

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
    try:
        users = User.query.all()
        return render_template('admin/users.html', users=users)
    except Exception as e:
        current_app.logger.error(f"Error in users_list: {e}", exc_info=True)
        flash('Ошибка загрузки списка пользователей', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/users/create', methods=['GET', 'POST'])
@admin_required
def user_create():
    try:
        if request.method == 'POST':
            badge = request.form.get('badge')
            full_name = request.form.get('full_name')
            role = request.form.get('role')
            if not badge or not full_name or not role:
                flash('Все поля обязательны', 'danger')
                return redirect(url_for('admin_ui.user_create'))
            existing = User.query.filter_by(badge_number=badge).first()
            if existing:
                flash('Пользователь с таким табельным номером уже существует', 'danger')
                return redirect(url_for('admin_ui.user_create'))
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
            return redirect(url_for('admin_ui.users_list'))
        return render_template('admin/user_create.html')
    except Exception as e:
        current_app.logger.error(f"Error in user_create: {e}", exc_info=True)
        flash('Ошибка при создании пользователя', 'danger')
        return redirect(url_for('admin_ui.users_list'))

@bp.route('/users/<int:user_id>/reset-password', methods=['POST'])
@admin_required
def user_reset_password(user_id):
    try:
        user = User.query.get_or_404(user_id)
        alphabet = string.ascii_letters + string.digits
        new_password = ''.join(secrets.choice(alphabet) for _ in range(8))
        user.set_password(new_password)
        user.force_password_change = True
        db.session.commit()
        flash(f'Новый пароль для {user.full_name}: {new_password}', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error resetting password for user {user_id}: {e}", exc_info=True)
        flash('Ошибка при сбросе пароля', 'danger')
    return redirect(url_for('admin_ui.users_list'))

@bp.route('/users/<int:user_id>/toggle-active', methods=['POST'])
@admin_required
def user_toggle_active(user_id):
    try:
        if user_id == current_user.id:
            flash('Нельзя деактивировать самого себя', 'danger')
            return redirect(url_for('admin_ui.users_list'))
        user = User.query.get_or_404(user_id)
        user.is_active = not user.is_active
        db.session.commit()
        status = 'активирован' if user.is_active else 'деактивирован'
        flash(f'Пользователь {user.full_name} {status}', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error toggling user {user_id}: {e}", exc_info=True)
        flash('Ошибка при изменении статуса', 'danger')
    return redirect(url_for('admin_ui.users_list'))

@bp.route('/users/<int:user_id>/edit', methods=['GET', 'POST'])
@admin_required
def user_edit(user_id):
    try:
        user = User.query.get_or_404(user_id)
        if request.method == 'POST':
            full_name = request.form.get('full_name')
            role = request.form.get('role')
            is_active = request.form.get('is_active') == 'on'

            if not full_name or not role:
                flash('ФИО и роль обязательны', 'danger')
                return redirect(url_for('admin_ui.user_edit', user_id=user.id))

            user.full_name = full_name
            user.role = role
            user.is_active = is_active
            db.session.commit()
            flash('Данные пользователя обновлены', 'success')
            return redirect(url_for('admin_ui.users_list'))

        return render_template('admin/user_edit.html', user=user)
    except Exception as e:
        current_app.logger.error(f"Error editing user {user_id}: {e}", exc_info=True)
        flash('Ошибка при редактировании', 'danger')
        return redirect(url_for('admin_ui.users_list'))

@bp.route('/users/<int:user_id>/delete', methods=['POST'])
@admin_required
def user_delete(user_id):
    try:
        if user_id == current_user.id:
            flash('Нельзя удалить самого себя', 'danger')
            return redirect(url_for('admin_ui.users_list'))

        user = User.query.get_or_404(user_id)

        verifications_count = Verification.query.filter_by(user_id=user.id).count()
        profiles_count = MeterProfile.query.filter_by(created_by=user.id).count()

        if verifications_count > 0 or profiles_count > 0:
            flash('Невозможно удалить пользователя: у него есть связанные поверки или созданные профили. Сначала деактивируйте его.', 'danger')
            return redirect(url_for('admin_ui.users_list'))

        Notification.query.filter_by(user_id=user.id).delete()
        AuditLog.query.filter_by(user_id=user.id).delete()
        OCRCorrection.query.filter_by(user_id=user.id).delete()

        db.session.delete(user)
        db.session.commit()
        flash(f'Пользователь {user.full_name} удалён', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting user {user_id}: {e}", exc_info=True)
        flash(f'Ошибка при удалении: {str(e)}', 'danger')
    return redirect(url_for('admin_ui.users_list'))

# --- Управление моделями приборов ---
@bp.route('/models')
@admin_required
def models_list():
    try:
        models = MeterModel.query.all()
        return render_template('admin/models.html', models=models)
    except Exception as e:
        current_app.logger.error(f"Error in models_list: {e}", exc_info=True)
        flash('Ошибка загрузки списка моделей', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/models/create', methods=['GET', 'POST'])
@admin_required
def model_create():
    try:
        if request.method == 'POST':
            name = request.form.get('name')
            if not name:
                flash('Название модели обязательно', 'danger')
                return redirect(url_for('admin_ui.model_create'))
            existing = MeterModel.query.filter_by(name=name).first()
            if existing:
                flash('Модель с таким названием уже существует', 'danger')
                return redirect(url_for('admin_ui.model_create'))
            model = MeterModel(name=name, is_active=True)
            db.session.add(model)
            db.session.commit()
            flash(f'Модель "{name}" создана', 'success')
            return redirect(url_for('admin_ui.models_list'))
        return render_template('admin/model_create.html')
    except Exception as e:
        current_app.logger.error(f"Error in model_create: {e}", exc_info=True)
        flash('Ошибка при создании модели', 'danger')
        return redirect(url_for('admin_ui.models_list'))

@bp.route('/models/<int:model_id>/edit', methods=['GET', 'POST'])
@admin_required
def model_edit(model_id):
    try:
        model = MeterModel.query.get_or_404(model_id)
        if request.method == 'POST':
            name = request.form.get('name')
            if not name:
                flash('Название модели обязательно', 'danger')
                return redirect(url_for('admin_ui.model_edit', model_id=model_id))
            existing = MeterModel.query.filter(MeterModel.name == name, MeterModel.id != model_id).first()
            if existing:
                flash('Модель с таким названием уже существует', 'danger')
                return redirect(url_for('admin_ui.model_edit', model_id=model_id))
            model.name = name
            db.session.commit()
            flash('Модель обновлена', 'success')
            return redirect(url_for('admin_ui.models_list'))
        return render_template('admin/model_edit.html', model=model)
    except Exception as e:
        current_app.logger.error(f"Error editing model {model_id}: {e}", exc_info=True)
        flash('Ошибка при редактировании', 'danger')
        return redirect(url_for('admin_ui.models_list'))

@bp.route('/models/<int:model_id>/toggle-active', methods=['POST'])
@admin_required
def model_toggle_active(model_id):
    try:
        model = MeterModel.query.get_or_404(model_id)
        model.is_active = not model.is_active
        db.session.commit()
        status = 'активирована' if model.is_active else 'деактивирована'
        flash(f'Модель "{model.name}" {status}', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error toggling model {model_id}: {e}", exc_info=True)
        flash('Ошибка при изменении статуса модели', 'danger')
    return redirect(url_for('admin_ui.models_list'))

# --- Уведомления ---
@bp.route('/notifications')
@admin_required
def notifications():
    try:
        page = request.args.get('page', 1, type=int)
        per_page = 20
        notifications = Notification.query.filter_by(user_id=current_user.id).order_by(Notification.created_at.desc()).paginate(page=page, per_page=per_page)
        unread_count = Notification.query.filter_by(user_id=current_user.id, is_read=False).count()
        return render_template('admin/notifications.html', notifications=notifications, unread_count=unread_count)
    except Exception as e:
        current_app.logger.error(f"Error loading notifications: {e}", exc_info=True)
        flash('Ошибка загрузки уведомлений', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/notifications/<int:notif_id>/read', methods=['POST'])
@admin_required
def mark_read(notif_id):
    try:
        notif = Notification.query.get_or_404(notif_id)
        if notif.user_id != current_user.id:
            abort(403)
        notif.is_read = True
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error marking notification {notif_id} as read: {e}", exc_info=True)
        flash('Ошибка при обновлении уведомления', 'danger')
    return redirect(url_for('admin_ui.notifications'))

@bp.route('/notifications/read-all', methods=['POST'])
@admin_required
def mark_all_read():
    try:
        Notification.query.filter_by(user_id=current_user.id, is_read=False).update({'is_read': True})
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error marking all notifications as read: {e}", exc_info=True)
        flash('Ошибка при обновлении уведомлений', 'danger')
    return redirect(url_for('admin_ui.notifications'))

@bp.route('/notifications/<int:notif_id>/delete', methods=['POST'])
@admin_required
def delete_notification(notif_id):
    try:
        notif = Notification.query.get_or_404(notif_id)
        if notif.user_id != current_user.id:
            abort(403)
        db.session.delete(notif)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting notification {notif_id}: {e}", exc_info=True)
        flash('Ошибка при удалении уведомления', 'danger')
    return redirect(url_for('admin_ui.notifications'))

# --- Управление старыми файлами ---
@bp.route('/old-files')
@admin_required
def old_files():
    try:
        page = request.args.get('page', 1, type=int)
        per_page = 20
        files = OldFile.query.order_by(OldFile.modified_date).paginate(page=page, per_page=per_page)
        return render_template('admin/old_files.html', files=files)
    except Exception as e:
        current_app.logger.error(f"Error loading old files: {e}", exc_info=True)
        flash('Ошибка загрузки старых файлов', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/old-files/archive/<int:file_id>', methods=['POST'])
@admin_required
def archive_file(file_id):
    try:
        file = OldFile.query.get_or_404(file_id)
        archive_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'archive')
        os.makedirs(archive_dir, exist_ok=True)
        new_path = os.path.join(archive_dir, os.path.basename(file.file_path))
        os.rename(file.file_path, new_path)
        file.is_archived = True
        file.file_path = new_path
        db.session.commit()
        flash('Файл перемещён в архив', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error archiving file {file_id}: {e}", exc_info=True)
        flash(f'Ошибка: {e}', 'danger')
    return redirect(url_for('admin_ui.old_files'))

@bp.route('/old-files/delete/<int:file_id>', methods=['POST'])
@admin_required
def delete_file(file_id):
    try:
        file = OldFile.query.get_or_404(file_id)
        os.remove(file.file_path)
        file.is_deleted = True
        db.session.commit()
        flash('Файл удалён', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting file {file_id}: {e}", exc_info=True)
        flash(f'Ошибка: {e}', 'danger')
    return redirect(url_for('admin_ui.old_files'))

@bp.route('/old-files/archive-all', methods=['POST'])
@admin_required
def archive_all():
    try:
        files = OldFile.query.filter_by(is_archived=False, is_deleted=False).all()
        archive_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'archive')
        os.makedirs(archive_dir, exist_ok=True)
        success_count = 0
        for file in files:
            try:
                new_path = os.path.join(archive_dir, os.path.basename(file.file_path))
                os.rename(file.file_path, new_path)
                file.is_archived = True
                file.file_path = new_path
                success_count += 1
            except Exception as e:
                flash(f'Ошибка с файлом {file.file_path}: {e}', 'danger')
        db.session.commit()
        flash(f'Архивировано {success_count} файлов', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error in archive_all: {e}", exc_info=True)
        flash('Ошибка при архивации', 'danger')
    return redirect(url_for('admin_ui.old_files'))

@bp.route('/old-files/delete-all', methods=['POST'])
@admin_required
def delete_all():
    try:
        files = OldFile.query.filter_by(is_deleted=False).all()
        success_count = 0
        for file in files:
            try:
                os.remove(file.file_path)
                file.is_deleted = True
                success_count += 1
            except Exception as e:
                flash(f'Ошибка с файлом {file.file_path}: {e}', 'danger')
        db.session.commit()
        flash(f'Удалено {success_count} файлов', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error in delete_all: {e}", exc_info=True)
        flash('Ошибка при удалении', 'danger')
    return redirect(url_for('admin_ui.old_files'))