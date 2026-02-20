from flask import Blueprint, render_template, redirect, url_for, flash, request
from flask_login import login_user, logout_user, login_required, current_user
from app.extensions import db
from app.models import User

bp = Blueprint('auth', __name__, url_prefix='/auth')

@bp.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    if request.method == 'POST':
        badge = request.form.get('badge')
        password = request.form.get('password')
        user = User.query.filter_by(badge_number=badge).first()
        if user and user.check_password(password):
            if not user.is_active:
                flash('Учётная запись деактивирована. Обратитесь к администратору.', 'danger')
                return redirect(url_for('auth.login'))
            login_user(user)
            if user.force_password_change:
                return redirect(url_for('auth.change_password'))
            return redirect(url_for('main.index'))
        else:
            flash('Неверный логин или пароль', 'danger')
    return render_template('auth/login.html')

@bp.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('main.index'))

@bp.route('/change-password', methods=['GET', 'POST'])
@login_required
def change_password():
    if request.method == 'POST':
        new_password = request.form.get('new_password')
        confirm = request.form.get('confirm_password')
        if new_password != confirm:
            flash('Пароли не совпадают.', 'danger')
        elif len(new_password) < 8:
            flash('Пароль должен содержать минимум 8 символов.', 'danger')
        else:
            current_user.set_password(new_password)
            current_user.force_password_change = False
            db.session.commit()
            flash('Пароль успешно изменён. Запишите его.', 'success')
            return redirect(url_for('auth.logout'))
    return render_template('auth/change_password.html')