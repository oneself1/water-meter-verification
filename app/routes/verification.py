import os
import uuid
from datetime import datetime
from flask import Blueprint, render_template, redirect, url_for, flash, request, jsonify, current_app, send_file
from flask_login import login_required, current_user
from werkzeug.utils import secure_filename
from app.extensions import db
from app.models import MeterModel, MeterProfile, Verification
from app.decorators import advanced_required
from tasks.ocr_tasks import recognize_image
from celery.result import AsyncResult
from tasks.celery import celery

bp = Blueprint('verification', __name__, url_prefix='/verification')

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in current_app.config.get('ALLOWED_EXTENSIONS', {})

@bp.route('/new', methods=['GET', 'POST'])
@login_required
def new_verification():
    try:
        if request.method == 'POST':
            profile_id = request.form.get('profile_id')
            meter_serial = request.form.get('meter_serial')
            last_check_date = request.form.get('last_check_date')

            if not profile_id or not meter_serial:
                flash('Необходимо выбрать профиль и указать заводской номер', 'danger')
                return redirect(url_for('verification.new_verification'))

            profile = MeterProfile.query.get(profile_id)
            if not profile or not profile.is_active:
                flash('Выбранный профиль недействителен', 'danger')
                return redirect(url_for('verification.new_verification'))

            verif = Verification(
                user_id=current_user.id,
                meter_profile_id=profile.id,
                meter_serial=meter_serial,
                status='in_progress',
                extra_data={'last_check_date': last_check_date} if last_check_date else None
            )
            db.session.add(verif)
            db.session.commit()
            return redirect(url_for('verification.capture_start', verif_id=verif.id))

        models = MeterModel.query.filter_by(is_active=True).all()
        today = datetime.now().strftime('%Y-%m-%d')
        return render_template('verification/new.html', models=models, today=today)
    except Exception as e:
        current_app.logger.error(f"Error in new_verification: {e}", exc_info=True)
        flash('Произошла ошибка при создании поверки', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/<int:verif_id>/capture-start')
@login_required
def capture_start(verif_id):
    try:
        verif = Verification.query.get_or_404(verif_id)
        if verif.user_id != current_user.id and not current_user.is_admin():
            flash('Доступ запрещён', 'danger')
            return redirect(url_for('main.index'))
        return render_template('verification/capture_start.html', verif=verif)
    except Exception as e:
        current_app.logger.error(f"Error in capture_start: {e}", exc_info=True)
        flash('Ошибка загрузки страницы', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/<int:verif_id>/enter-etalon', methods=['GET', 'POST'])
@login_required
def enter_etalon(verif_id):
    try:
        verif = Verification.query.get_or_404(verif_id)
        if verif.user_id != current_user.id and not current_user.is_admin():
            flash('Доступ запрещён', 'danger')
            return redirect(url_for('main.index'))

        if request.method == 'POST':
            etalon = request.form.get('etalon')
            comment = request.form.get('comment')
            if not etalon:
                flash('Введите эталонный объём', 'danger')
                return redirect(url_for('verification.enter_etalon', verif_id=verif_id))
            try:
                et_val = float(etalon)
                if et_val <= 0:
                    flash('Эталонный объём должен быть положительным числом', 'danger')
                    return redirect(url_for('verification.enter_etalon', verif_id=verif_id))
                verif.etalon_value = et_val
                verif.comment = comment
                db.session.commit()
                return redirect(url_for('verification.capture_end', verif_id=verif_id))
            except ValueError:
                flash('Неверное значение (должно быть числом)', 'danger')
                return redirect(url_for('verification.enter_etalon', verif_id=verif_id))

        return render_template('verification/enter_etalon.html', verif=verif)
    except Exception as e:
        current_app.logger.error(f"Error in enter_etalon: {e}", exc_info=True)
        flash('Ошибка при вводе эталонного объёма', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/<int:verif_id>/capture-end')
@login_required
def capture_end(verif_id):
    try:
        verif = Verification.query.get_or_404(verif_id)
        if verif.user_id != current_user.id and not current_user.is_admin():
            flash('Доступ запрещён', 'danger')
            return redirect(url_for('main.index'))
        return render_template('verification/capture_end.html', verif=verif)
    except Exception as e:
        current_app.logger.error(f"Error in capture_end: {e}", exc_info=True)
        flash('Ошибка загрузки страницы', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/<int:verif_id>/result')
@login_required
def result(verif_id):
    try:
        verif = Verification.query.get_or_404(verif_id)
        if verif.user_id != current_user.id and not current_user.is_admin():
            flash('Доступ запрещён', 'danger')
            return redirect(url_for('main.index'))
        return render_template('verification/result.html', verif=verif)
    except Exception as e:
        current_app.logger.error(f"Error in result: {e}", exc_info=True)
        flash('Ошибка загрузки страницы', 'danger')
        return redirect(url_for('main.index'))

@bp.route('/download-act/<int:verif_id>')
@login_required
def download_act(verif_id):
    try:
        verif = Verification.query.get_or_404(verif_id)
        if verif.user_id != current_user.id and not current_user.is_admin():
            abort(403)
        if not verif.act_file_path or not os.path.exists(verif.act_file_path):
            flash('Акт не найден', 'danger')
            return redirect(url_for('verification.result', verif_id=verif.id))
        return send_file(verif.act_file_path, as_attachment=True, download_name=f'act_{verif_id}.xlsx')
    except Exception as e:
        current_app.logger.error(f"Error downloading act: {e}", exc_info=True)
        flash('Ошибка при скачивании акта', 'danger')
        return redirect(url_for('main.index'))

# ---------- API маршруты ----------
@bp.route('/api/profiles/<int:model_id>')
@login_required
def get_profiles(model_id):
    try:
        profiles = MeterProfile.query.filter_by(meter_model_id=model_id, is_active=True).all()
        return jsonify([{
            'id': p.id,
            'name': p.profile_name,
            'dn': p.dn,
            'qmin': p.qmin,
            'qt': p.qt,
            'qmax': p.qmax,
            'impulse_coefficient': p.impulse_coefficient,
            'allowable_error_low': p.allowable_error_low,
            'allowable_error_high': p.allowable_error_high
        } for p in profiles])
    except Exception as e:
        current_app.logger.error(f"Error in get_profiles: {e}", exc_info=True)
        return jsonify({'error': 'Ошибка получения профилей'}), 500

@bp.route('/api/upload_photo', methods=['POST'])
@login_required
def upload_photo():
    try:
        if 'photo' not in request.files:
            return jsonify({'error': 'Нет файла'}), 400
        file = request.files['photo']
        verif_id = request.form.get('verif_id')
        photo_type = request.form.get('type')

        if not verif_id or not photo_type:
            return jsonify({'error': 'Не указан ID поверки или тип фото'}), 400

        verif = Verification.query.get(verif_id)
        if not verif or verif.user_id != current_user.id:
            return jsonify({'error': 'Поверка не найдена или доступ запрещён'}), 403

        if file.filename == '' or not allowed_file(file.filename):
            return jsonify({'error': 'Недопустимый формат файла'}), 400

        # Получаем model_id из профиля поверки
        if verif.meter_profile is None:
            return jsonify({'error': 'Профиль не выбран'}), 400
        model_id = verif.meter_profile.meter_model_id

        filename = secure_filename(file.filename)
        unique_id = str(uuid.uuid4())
        ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else 'jpg'
        temp_filename = f"temp_{photo_type}_{unique_id}.{ext}"
        temp_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'temp', temp_filename)
        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
        file.save(temp_path)

        # Передаём model_id в задачу
        task = recognize_image.delay(temp_path, model_id)

        return jsonify({'task_id': task.id, 'temp_filename': temp_filename})
    except Exception as e:
        current_app.logger.error(f"Error in upload_photo: {e}", exc_info=True)
        return jsonify({'error': 'Внутренняя ошибка сервера'}), 500

@bp.route('/api/task-status/<task_id>')
@login_required
def task_status(task_id):
    try:
        task = AsyncResult(task_id, app=celery)
        if task.ready():
            return jsonify({'status': 'SUCCESS', 'result': task.result})
        else:
            return jsonify({'status': 'PENDING'})
    except Exception as e:
        current_app.logger.error(f"Error in task_status: {e}", exc_info=True)
        return jsonify({'error': 'Ошибка получения статуса'}), 500

@bp.route('/api/confirm-reading', methods=['POST'])
@login_required
def confirm_reading():
    try:
        data = request.get_json()
        verif_id = data.get('verif_id')
        value = data.get('value')
        photo_type = data.get('type')
        temp_filename = data.get('temp_filename')

        if not all([verif_id, value, photo_type, temp_filename]):
            return jsonify({'error': 'Не все данные предоставлены'}), 400

        verif = Verification.query.get(verif_id)
        if not verif or verif.user_id != current_user.id:
            return jsonify({'error': 'Поверка не найдена'}), 403

        date_path = datetime.utcnow().strftime('%Y/%m/%d')
        dest_dir = os.path.join(current_app.config['UPLOAD_FOLDER'], 'verifications', date_path)
        os.makedirs(dest_dir, exist_ok=True)
        new_filename = f"{verif_id}_{photo_type}_{uuid.uuid4()}.jpg"
        dest_path = os.path.join(dest_dir, new_filename)

        temp_path = os.path.join(current_app.config['UPLOAD_FOLDER'], 'temp', temp_filename)
        if os.path.exists(temp_path):
            os.rename(temp_path, dest_path)
        else:
            return jsonify({'error': 'Временный файл не найден'}), 404

        photo_field = 'photo_start' if photo_type == 'start' else 'photo_end'
        setattr(verif, photo_field, os.path.join('uploads', 'verifications', date_path, new_filename))
        if photo_type == 'start':
            verif.start_value = float(value)
        else:
            verif.end_value = float(value)
        db.session.commit()

        redirect_url = url_for('verification.enter_etalon', verif_id=verif_id) if photo_type == 'start' else url_for('verification.result', verif_id=verif_id)
        return jsonify({'success': True, 'redirect': redirect_url})
    except Exception as e:
        current_app.logger.error(f"Error in confirm_reading: {e}", exc_info=True)
        return jsonify({'error': 'Внутренняя ошибка сервера'}), 500