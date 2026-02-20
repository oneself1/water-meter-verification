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
        meter_model_id = request.form.get('meter_model_id')
        profile_name = request.form.get('profile_name')
        dn = request.form.get('dn')
        qmin = request.form.get('qmin')
        qt = request.form.get('qt')
        qmax = request.form.get('qmax')
        impulse_coefficient = request.form.get('impulse_coefficient') or None
        allowable_error_low = request.form.get('allowable_error_low')
        allowable_error_high = request.form.get('allowable_error_high')

        if not all([meter_model_id, profile_name, dn, qmin, qt, qmax, allowable_error_low, allowable_error_high]):
            flash('Все поля, кроме импульсного коэффициента, обязательны', 'danger')
            return redirect(url_for('profiles.create_profile'))

        model = MeterModel.query.get(meter_model_id)
        if not model:
            flash('Выбрана несуществующая модель', 'danger')
            return redirect(url_for('profiles.create_profile'))

        profile = MeterProfile(
            meter_model_id=meter_model_id,
            profile_name=profile_name,
            dn=dn,
            qmin=float(qmin),
            qt=float(qt),
            qmax=float(qmax),
            impulse_coefficient=float(impulse_coefficient) if impulse_coefficient else None,
            allowable_error_low=float(allowable_error_low),
            allowable_error_high=float(allowable_error_high),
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
        profile.profile_name = request.form.get('profile_name')
        profile.dn = request.form.get('dn')
        profile.qmin = float(request.form.get('qmin'))
        profile.qt = float(request.form.get('qt'))
        profile.qmax = float(request.form.get('qmax'))
        impulse = request.form.get('impulse_coefficient')
        profile.impulse_coefficient = float(impulse) if impulse else None
        profile.allowable_error_low = float(request.form.get('allowable_error_low'))
        profile.allowable_error_high = float(request.form.get('allowable_error_high'))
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