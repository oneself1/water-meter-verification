from flask import Blueprint, render_template, redirect, url_for, flash, request, abort
from flask_login import login_required, current_user
from app.extensions import db
from app.models import MeterProfile, MeterModel
from app.decorators import advanced_required

bp = Blueprint('profiles', __name__, url_prefix='/profiles')

@bp.route('/')
@login_required
def list_profiles():
    profiles = MeterProfile.query.all()
    return render_template('profiles/list.html', profiles=profiles)

@bp.route('/<int:profile_id>')
@login_required
def view_profile(profile_id):
    profile = MeterProfile.query.get_or_404(profile_id)
    return render_template('profiles/view.html', profile=profile)

@bp.route('/create', methods=['GET', 'POST'])
@advanced_required
def create_profile():
    if request.method == 'POST':
        try:
            meter_model_id = int(request.form.get('meter_model_id'))
            profile_name = request.form.get('profile_name').strip()
            dn = int(request.form.get('dn'))
            qmin = float(request.form.get('qmin'))
            qt = float(request.form.get('qt'))
            qmax = float(request.form.get('qmax'))
            impulse_coefficient = request.form.get('impulse_coefficient')
            impulse = float(impulse_coefficient) if impulse_coefficient else None
            allowable_error_low = float(request.form.get('allowable_error_low'))
            allowable_error_high = float(request.form.get('allowable_error_high'))
        except (TypeError, ValueError):
            flash('Неверный формат данных', 'danger')
            return redirect(url_for('profiles.create_profile'))

        # Валидация значений
        if qmin <= 0 or qt <= 0 or qmax <= 0 or allowable_error_low <= 0 or allowable_error_high <= 0:
            flash('Значения должны быть положительными', 'danger')
            return redirect(url_for('profiles.create_profile'))
        if not (qmin <= qt <= qmax):
            flash('Некорректное соотношение расходов: должно быть Qmin ≤ Qt ≤ Qmax', 'danger')
            return redirect(url_for('profiles.create_profile'))

        model = MeterModel.query.get(meter_model_id)
        if not model:
            flash('Выбрана несуществующая модель', 'danger')
            return redirect(url_for('profiles.create_profile'))

        profile = MeterProfile(
            meter_model_id=meter_model_id,
            profile_name=profile_name,
            dn=dn,
            qmin=qmin,
            qt=qt,
            qmax=qmax,
            impulse_coefficient=impulse,
            allowable_error_low=allowable_error_low,
            allowable_error_high=allowable_error_high,
            is_active=True,
            created_by=current_user.id
        )
        db.session.add(profile)
        db.session.commit()
        flash('Профиль успешно создан', 'success')
        return redirect(url_for('profiles.list_profiles'))

    models = MeterModel.query.filter_by(is_active=True).all()
    return render_template('profiles/create.html', models=models)

@bp.route('/<int:profile_id>/edit', methods=['GET', 'POST'])
@advanced_required
def edit_profile(profile_id):
    profile = MeterProfile.query.get_or_404(profile_id)
    if current_user.role != 'admin' and profile.created_by != current_user.id:
        abort(403)

    if request.method == 'POST':
        try:
            profile.profile_name = request.form.get('profile_name').strip()
            profile.dn = int(request.form.get('dn'))
            profile.qmin = float(request.form.get('qmin'))
            profile.qt = float(request.form.get('qt'))
            profile.qmax = float(request.form.get('qmax'))
            impulse = request.form.get('impulse_coefficient')
            profile.impulse_coefficient = float(impulse) if impulse else None
            profile.allowable_error_low = float(request.form.get('allowable_error_low'))
            profile.allowable_error_high = float(request.form.get('allowable_error_high'))
        except ValueError:
            flash('Неверный формат данных', 'danger')
            return redirect(url_for('profiles.edit_profile', profile_id=profile_id))

        # Валидация
        if profile.qmin <= 0 or profile.qt <= 0 or profile.qmax <= 0 or profile.allowable_error_low <= 0 or profile.allowable_error_high <= 0:
            flash('Значения должны быть положительными', 'danger')
            return redirect(url_for('profiles.edit_profile', profile_id=profile_id))
        if not (profile.qmin <= profile.qt <= profile.qmax):
            flash('Некорректное соотношение расходов', 'danger')
            return redirect(url_for('profiles.edit_profile', profile_id=profile_id))

        db.session.commit()
        flash('Профиль обновлён', 'success')
        return redirect(url_for('profiles.list_profiles'))

    models = MeterModel.query.filter_by(is_active=True).all()
    return render_template('profiles/edit.html', profile=profile, models=models)

@bp.route('/<int:profile_id>/toggle-active', methods=['POST'])
@advanced_required
def toggle_profile_active(profile_id):
    profile = MeterProfile.query.get_or_404(profile_id)
    if current_user.role != 'admin' and profile.created_by != current_user.id:
        abort(403)
    profile.is_active = not profile.is_active
    db.session.commit()
    status = 'активирован' if profile.is_active else 'деактивирован'
    flash(f'Профиль "{profile.profile_name}" {status}', 'success')
    return redirect(url_for('profiles.list_profiles'))