import sqlite3
import os
import sys
import uuid
import psycopg2
from psycopg2.extras import RealDictCursor
from urllib.parse import urlparse
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

DB_NAME = 'gaziantep_neto.db'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'}
SESSION_INSTANCE_ID = str(uuid.uuid4())

def resource_path(relative_path):
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)

app = Flask(__name__, 
            template_folder=resource_path('templates'),
            static_folder=resource_path('static'))
app.secret_key = 'super_secret_lgs_key_for_nural_enver_taner'
app.config['PERMANENT_SESSION_LIFETIME'] = __import__('datetime').timedelta(days=365)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max

UPLOAD_FOLDER = os.path.join(resource_path('static'), 'uploads')
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_db():
    db_url = os.environ.get('DATABASE_URL')
    if db_url:
        # PostgreSQL (Cloud)
        conn = psycopg2.connect(db_url)
        conn.autocommit = True
        return conn
    else:
        # SQLite (Local)
        conn = sqlite3.connect(DB_NAME)
        conn.row_factory = sqlite3.Row
        return conn

def db_query(conn, query, params=(), one=False):
    is_pg = hasattr(conn, 'cursor_factory') # psycopg2
    q = query.replace('?', '%s') if is_pg else query
    
    # SQLite -> PG Syntax Fixes
    if is_pg:
        q = q.replace('INSERT OR REPLACE INTO', 'INSERT INTO')
        if 'INSERT INTO schedule_metadata' in q:
            q += ' ON CONFLICT (grade, branch) DO UPDATE SET last_update = EXCLUDED.last_update'
        if 'INSERT OR IGNORE' in q:
            q = q.replace('INSERT OR IGNORE', 'INSERT') + ' ON CONFLICT DO NOTHING'

    if is_pg:
        cur = conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(q, params)
        if q.strip().upper().startswith('SELECT'):
            res = cur.fetchall()
            cur.close()
            return (res[0] if res else None) if one else res
        cur.close()
        return None
    else:
        cur = conn.execute(q, params)
        if q.strip().upper().startswith('SELECT'):
            res = cur.fetchall()
            return (res[0] if res else None) if one else res
        return None

@app.before_request
def enforce_session_lifetime():
    if request.path.startswith('/static/'): return
    if session.get('user_id') and session.get('remember') != 'yes':
        if session.get('instance_id') != SESSION_INSTANCE_ID:
            session.clear()

@app.errorhandler(Exception)
def handle_exception(e):
    print("Error:", e)
    return f"Sistemde bir hata oluştu: {str(e)}", 500

@app.after_request
def add_cors(response):
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-User, X-Pass'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, DELETE, OPTIONS'
    return response

@app.route('/api/login', methods=['POST','OPTIONS'])
def api_login():
    if request.method == 'OPTIONS': return jsonify({}), 200
    d = request.get_json()
    conn = get_db()
    user = db_query(conn, 'SELECT * FROM users WHERE username=?', (d.get('username',''),), one=True)
    conn.close()
    if user and check_password_hash(user['password_hash'], d.get('password','')):
        return jsonify({
            'ok': True,
            'user': {
                'id': user['id'],
                'username': user['username'],
                'role': user['role'],
                'grade': user['grade'],
                'branch': user['branch'],
                'password': d.get('password','')
            }
        })
    return jsonify({'ok': False, 'error': 'Kullanıcı adı veya parola hatalı.'})

def api_auth():
    u = request.headers.get('X-User','')
    p = request.headers.get('X-Pass','')
    conn = get_db()
    user = db_query(conn, 'SELECT * FROM users WHERE username=?', (u,), one=True)
    conn.close()
    if user and check_password_hash(user['password_hash'], p):
        return user
    return None

@app.route('/api/announcements', methods=['GET','POST','OPTIONS'])
def api_announcements():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False, 'error': 'Yetkisiz'}), 401
    conn = get_db()
    if request.method == 'POST':
        d = request.get_json()
        db_query(conn, 'INSERT INTO announcements (title, content, date) VALUES (?,?, CURRENT_TIMESTAMP)', (d['title'], d['content']))
        conn.close()
        return jsonify({'ok': True})
    rows = db_query(conn, 'SELECT * FROM announcements ORDER BY date DESC LIMIT 20')
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})

@app.route('/api/announcements/<int:ann_id>', methods=['DELETE','OPTIONS'])
def api_del_ann(ann_id):
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    db_query(conn, 'DELETE FROM announcements WHERE id=?', (ann_id,))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/users', methods=['GET','POST','OPTIONS'])
def api_users():
    if request.method == 'OPTIONS': return jsonify({}), 200
    user = api_auth()
    if not user: return jsonify({'ok': False}), 401
    conn = get_db()
    if request.method == 'POST':
        d = request.get_json()
        ph = generate_password_hash(d['password'])
        db_query(conn, 'INSERT INTO users (username, password_hash, role, grade, branch) VALUES (?,?,?,?,?)',
                     (d['username'], ph, d['role'], d.get('grade') or None, d.get('branch') or None))
        conn.close()
        return jsonify({'ok': True})
    rows = db_query(conn, "SELECT id, username, role, grade, branch FROM users WHERE username != 'netoadmin' ORDER BY role, username")
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})

@app.route('/api/users/<int:uid>', methods=['DELETE','OPTIONS'])
def api_del_user(uid):
    if request.method == 'OPTIONS': return jsonify({}), 200
    user = api_auth()
    if not user: return jsonify({'ok': False}), 401
    conn = get_db()
    db_query(conn, 'DELETE FROM users WHERE id=?', (uid,))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/culture', methods=['GET','POST','OPTIONS'])
def api_culture():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    if request.method == 'POST':
        d = request.get_json()
        for k in ['class_of_the_week','honor_board','flash_message','flash_active']:
            db_query(conn, 'UPDATE global_settings SET value=? WHERE key=?', (d.get(k,''), k))
        conn.close()
        return jsonify({'ok': True})
    rows = db_query(conn, 'SELECT * FROM global_settings')
    conn.close()
    return jsonify({'data': {r['key']: r['value'] for r in rows}})

@app.route('/api/classes', methods=['GET','OPTIONS'])
def api_classes():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    rows = db_query(conn, "SELECT DISTINCT grade, branch FROM schedules ORDER BY grade, branch")
    conn.close()
    return jsonify({'data': [r['grade']+'/'+r['branch'] for r in rows if r['grade'] and r['branch']]})

@app.route('/api/teachers', methods=['GET','OPTIONS'])
def api_teachers():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    rows = db_query(conn, 'SELECT * FROM teachers ORDER BY name')
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})

@app.route('/api/exams', methods=['GET','OPTIONS'])
def api_exams():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    rows = db_query(conn, 'SELECT * FROM exams ORDER BY date DESC')
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})

@app.route('/api/exam_keys', methods=['GET','OPTIONS'])
def api_exam_keys():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    exam_id = request.args.get('exam_id')
    conn = get_db()
    if exam_id:
        rows = db_query(conn, 'SELECT * FROM exam_keys WHERE exam_id=? ORDER BY title', (exam_id,))
    else:
        rows = db_query(conn, 'SELECT * FROM exam_keys ORDER BY title')
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})

@app.route('/api/schedule/add', methods=['POST','OPTIONS'])
def api_add_schedule():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    conn = get_db()
    db_query(conn, 'INSERT INTO schedules (grade, branch, day, period, subject, teacher) VALUES (?,?,?,?,?,?)',
                 (d['grade'], d['branch'], d['day'], d['period'], d['subject'], d['teacher']))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/schedule/bulk', methods=['POST','OPTIONS'])
def api_bulk_schedule():
    if request.method == 'OPTIONS': return jsonify({}), 200
    user = api_auth()
    if not user: return jsonify({'ok': False}), 401
    
    d = request.get_json()
    grade = d.get('grade')
    branch = d.get('branch')
    rows = d.get('rows', [])
    
    conn = get_db()
    
    # 48 Saat Dosyası ve Kontrolü (Admin Muaf)
    if user['role'] != 'admin':
        last = db_query(conn, 'SELECT last_update FROM schedule_metadata WHERE grade=? AND branch=?', (grade, branch), one=True)
        if last:
            from datetime import datetime
            lu = datetime.fromisoformat(last['last_update'])
            diff = (datetime.now() - lu).total_seconds()
            if diff < (45 * 3600): # 45 saat (Test Payı), normalde 48
                conn.close()
                return jsonify({'ok': False, 'error': 'Ders programı sadece 48 saatte bir güncellenebilir.'}), 400

    try:
        db_query(conn, 'DELETE FROM schedules WHERE grade=? AND branch=?', (grade, branch))
        for r in rows:
            subj = r.get('subject', '').strip()
            teach = r.get('teacher', '').strip()
            if subj:
                db_query(conn, 'INSERT INTO schedules (grade, branch, day, period, subject, teacher) VALUES (?,?,?,?,?,?)',
                             (grade, branch, r['day'], r['period'], subj, teach))
        
        # Metadata Güncelle
        from datetime import datetime
        now_str = datetime.now().isoformat()
        db_query(conn, 'INSERT OR REPLACE INTO schedule_metadata (grade, branch, last_update) VALUES (?,?,?)', (grade, branch, now_str))
    except Exception as e: 
        print("Bulk error:", e)
        return jsonify({'ok': False, 'error': str(e)}), 500
    finally: conn.close()
    return jsonify({'ok': True})

@app.route('/api/schedule/metadata', methods=['GET','OPTIONS'])
def api_schedule_metadata():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    g = request.args.get('grade')
    b = request.args.get('branch')
    conn = get_db()
    row = db_query(conn, 'SELECT last_update FROM schedule_metadata WHERE grade=? AND branch=?', (g, b), one=True)
    conn.close()
    return jsonify({'last_update': row['last_update'] if row else None})

@app.route('/api/schedule/check', methods=['GET','OPTIONS'])
def api_check_schedule():
    if request.method == 'OPTIONS': return jsonify({}), 200
    user = api_auth()
    if not user: return jsonify({'ok': False}), 401
    grade = request.args.get('grade')
    branch = request.args.get('branch')
    conn = get_db()
    row = db_query(conn, 'SELECT COUNT(*) as cnt FROM schedules WHERE grade=? AND branch=?', (grade, branch), one=True)
    conn.close()
    return jsonify({'count': row['cnt']})

@app.route('/api/schedule', methods=['GET','OPTIONS'])
def api_get_schedule():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    grade = request.args.get('grade')
    branch = request.args.get('branch')
    if not grade or not branch: return jsonify({'data': []})
    conn = get_db()
    rows = db_query(conn, 'SELECT * FROM schedules WHERE grade=? AND branch=? ORDER BY day, period', (grade, branch))
    conn.close()
    return jsonify({'data': [dict(r) for r in rows]})


@app.route('/api/announcements/add', methods=['POST','OPTIONS'])
def api_add_announcement_new():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    conn = get_db()
    db_query(conn, 'INSERT INTO announcements (title, content, date) VALUES (?,?, CURRENT_TIMESTAMP)', (d['title'], d['content']))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/exams/add', methods=['POST','OPTIONS'])
def api_add_exam_new():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    conn = get_db()
    db_query(conn, 'INSERT INTO exams (title, date) VALUES (?,?)', (d['title'], d['date']))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/teachers/add', methods=['POST','OPTIONS'])
def api_add_teacher_new():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    conn = get_db()
    db_query(conn, 'INSERT INTO teachers (name, subject) VALUES (?,?)', (d['name'], d['subject']))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/users/add', methods=['POST','OPTIONS'])
def api_add_user():
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    ph = generate_password_hash(d['password'])
    conn = get_db()
    db_query(conn, 'INSERT INTO users (username, password_hash, role, grade, branch) VALUES (?,?,?,?,?)',
                 (d['username'], ph, d['role'], d.get('grade'), d.get('branch')))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/users/update/<int:uid>', methods=['POST','OPTIONS'])
def api_update_user(uid):
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    d = request.get_json()
    conn = get_db()
    try:
        if d.get('password'):
            ph = generate_password_hash(d['password'])
            db_query(conn, 'UPDATE users SET username=?, password_hash=?, role=?, grade=?, branch=? WHERE id=?',
                         (d['username'], ph, d['role'], d.get('grade'), d.get('branch'), uid))
        else:
            db_query(conn, 'UPDATE users SET username=?, role=?, grade=?, branch=? WHERE id=?',
                         (d['username'], d['role'], d.get('grade'), d.get('branch'), uid))
        return jsonify({'ok': True})
    except Exception as e: return jsonify({'ok': False, 'error': str(e)})
    finally: conn.close()

@app.route('/api/teachers/<int:tid>', methods=['DELETE','OPTIONS'])
def api_del_teacher(tid):
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    db_query(conn, 'DELETE FROM teachers WHERE id=?', (tid,))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/exams/<int:eid>', methods=['DELETE','OPTIONS'])
def api_del_exam(eid):
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    db_query(conn, 'DELETE FROM exams WHERE id=?', (eid,))
    conn.close()
    return jsonify({'ok': True})

@app.route('/api/exam_keys/<int:kid>', methods=['DELETE','OPTIONS'])
def api_del_exam_key(kid):
    if request.method == 'OPTIONS': return jsonify({}), 200
    if not api_auth(): return jsonify({'ok': False}), 401
    conn = get_db()
    db_query(conn, 'DELETE FROM exam_keys WHERE id=?', (kid,))
    conn.close()
    return jsonify({'ok': True})



@app.route('/')
def index():
    return render_template('index.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        try:
            conn = get_db()
            user = db_query(conn, 'SELECT * FROM users WHERE username = ?', (username,), one=True)
            conn.close()
            
            if user is None:
                flash('Böyle bir kullanıcı bulunamadı.', 'error')
            elif not check_password_hash(user['password_hash'], password):
                flash('Hatalı parola.', 'error')
            else:
                session.clear()
                
                # Beni Hatırla
                if request.form.get('remember') == 'yes':
                    session.permanent = True
                    session['remember'] = 'yes'
                else:
                    session.permanent = False
                    session['remember'] = 'no'
                    session['instance_id'] = SESSION_INSTANCE_ID
                    
                session['user_id'] = user['id']
                session['role'] = user['role']
                session['username'] = user['username']
                session['grade'] = user['grade'] if 'grade' in user.keys() else None
                session['branch'] = user['branch'] if 'branch' in user.keys() else None
                
                if user['role'] == 'admin':
                    return redirect(url_for('admin_dashboard'))
                elif user['role'] == 'class':
                    return redirect(url_for('index'))
                else:
                    return redirect(url_for('index'))
        except Exception as e:
            flash(f"Giriş sırasında bir hata oluştu: {str(e)}", 'error')
            
    return render_template('login.html')

@app.route('/logout', methods=['GET', 'POST'])
def logout():
    if request.method == 'GET' and session.get('role') == 'class':
        return render_template('logout_confirm.html')
        
    if request.method == 'POST' and session.get('role') == 'class':
        if request.form.get('exit_password') != 'netosınıfcıkıs':
            flash('Hatalı çıkış şifresi!', 'error')
            return redirect(url_for('logout'))
            
    session.clear()
    return redirect(url_for('login'))

@app.route('/schedule')
def schedule():
    if not session.get('user_id'):
        return redirect(url_for('login'))
    
    # Sınıf hesabı ise SADECE kendi sınıfını göster
    if session.get('role') == 'class':
        grade = session.get('grade')
        branch = session.get('branch')
        if not grade or not branch:
            return redirect(url_for('setup_class'))
    else:
        grade = request.args.get('grade')
        branch = request.args.get('branch')
    
    grade = grade or ''
    branch = branch or ''
    
    conn = get_db()
    all_classes = conn.execute('SELECT DISTINCT grade, branch FROM schedules ORDER BY grade, branch').fetchall()
    
    schedules = []
    if grade and branch:
        schedules = conn.execute('SELECT * FROM schedules WHERE grade = ? AND branch = ? ORDER BY day, period', (grade, branch)).fetchall()
    conn.close()
    
    days = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma']
    periods = [1, 2, 3, 4, 5, 6, 7]
    timetable = {d: {p: {'subject': '', 'teacher': ''} for p in periods} for d in days}
    for s in schedules:
        if s['day'] in timetable and s['period'] in timetable[s['day']]:
            timetable[s['day']][s['period']] = {'subject': s['subject'], 'teacher': s['teacher']}
        
    has_schedule = len(schedules) > 0
    return render_template('schedule.html', timetable=timetable, days=days, periods=periods,
                           selected_grade=grade, selected_branch=branch, all_classes=all_classes, has_schedule=has_schedule)

@app.route('/exams')
def exams():
    conn = get_db()
    exams_data = conn.execute('SELECT * FROM exams ORDER BY date ASC').fetchall()
    conn.close()
    return render_template('exams.html', exams=exams_data)

@app.route('/exam_keys')
def exam_keys():
    conn = get_db()
    keys = conn.execute('SELECT k.*, e.title as exam_title FROM exam_keys k JOIN exams e ON k.exam_id = e.id ORDER BY e.date DESC').fetchall()
    conn.close()
    return render_template('exam_keys.html', keys=keys)

@app.route('/teachers')
def teachers():
    conn = get_db()
    teacher_list = conn.execute('SELECT * FROM teachers ORDER BY name').fetchall()
    conn.close()
    return render_template('teachers.html', teachers=teacher_list)

# CLASS DASHBOARD
@app.route('/class_dashboard')
def class_dashboard():
    if session.get('role') != 'class':
        return redirect(url_for('login'))
        
    grade = session.get('grade')
    branch = session.get('branch')
    
    conn = get_db()
    schedules = db_query(conn, 'SELECT * FROM schedules WHERE grade = ? AND branch = ? ORDER BY day, period', (grade, branch))
    conn.close()
    
    has_schedule = len(schedules) > 0
    days = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma']
    periods = [1, 2, 3, 4, 5, 6, 7]
    timetable = {d: {p: {'subject': '', 'teacher': ''} for p in periods} for d in days}
    for s in schedules:
        if s['day'] in timetable and s['period'] in timetable[s['day']]:
            timetable[s['day']][s['period']] = {'subject': s['subject'], 'teacher': s['teacher']}
            
    return render_template('class_dashboard.html', timetable=timetable, days=days, periods=periods, grade=grade, branch=branch, has_schedule=has_schedule)

@app.route('/class_dashboard/save_schedule', methods=['POST'])
def class_dashboard_save_schedule():
    if session.get('role') != 'class':
        return redirect(url_for('login'))
    grade = session.get('grade')
    branch = session.get('branch')
    
    if not grade or not branch:
        flash('Lütfen önce sınıf ve şubenizi belirleyin!', 'danger')
        return redirect(url_for('setup_class'))
        
    conn = get_db()
    try:
        db_query(conn, 'DELETE FROM schedules WHERE grade=? AND branch=?', (grade, branch))
        days = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma']
        periods = [1, 2, 3, 4, 5, 6, 7]
        for d in days:
            for p in periods:
                key = f"subject_{d}_{p}"
                subject = request.form.get(key, '').strip()
                if subject:
                    db_query(conn, 'INSERT INTO schedules (grade, branch, day, period, subject, teacher) VALUES (?,?,?,?,?,?)', (grade, branch, d, p, subject, ''))
        flash('Ders programı başarıyla güncellendi.', 'success')
    except Exception as e:
        flash('Hata oluştu: ' + str(e), 'danger')
    finally:
        conn.close()
    return redirect(url_for('schedule'))

@app.route('/setup_class', methods=['GET', 'POST'])
def setup_class():
    if session.get('role') != 'class':
        return redirect(url_for('login'))
        
    if request.method == 'POST':
        grade = request.form.get('grade', '').strip()
        branch = request.form.get('branch', '').strip().upper()
        if grade and branch:
            conn = get_db()
            db_query(conn, 'UPDATE users SET grade=?, branch=? WHERE id=?', (grade, branch, session.get('user_id')))
            conn.close()
            session['grade'] = grade
            session['branch'] = branch
            flash('Sınıf ve şube bilginiz başarıyla ayarlandı. Şimdi program girebilirsiniz.', 'success')
            return redirect(url_for('schedule'))
        flash('Sınıf ve şube alanları zorunludur!', 'danger')
        
    return render_template('setup_class.html')


# ADMIN ROUTES
def admin_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if session.get('role') != 'admin':
            return render_template('403.html'), 403
        return f(*args, **kwargs)
    return decorated_function

@app.route('/admin')
@admin_required
def admin_dashboard():
    try:
        conn = get_db()
        users = db_query(conn, "SELECT * FROM users")
        announcements = db_query(conn, 'SELECT * FROM announcements ORDER BY date DESC')
        exams = db_query(conn, 'SELECT * FROM exams ORDER BY date ASC')
        exam_keys = db_query(conn, 'SELECT k.*, e.title as exam_title FROM exam_keys k JOIN exams e ON k.exam_id = e.id ORDER BY e.date DESC')
        schedules = db_query(conn, 'SELECT * FROM schedules ORDER BY grade, branch, day, period')
        teacher_list = db_query(conn, 'SELECT * FROM teachers ORDER BY name')
        
        settings_rows = db_query(conn, 'SELECT * FROM global_settings')
        settings = {r['key']: r['value'] for r in settings_rows}
        conn.close()
        
        return render_template('admin.html', users=users, announcements=announcements, exams=exams,
                               exam_keys=exam_keys, schedules=schedules, teachers=teacher_list, settings=settings)
    except Exception as e:
        return handle_exception(e)

@app.route('/admin/action', methods=['POST'])
@admin_required
def admin_action():
    action = request.form.get('action')
    conn = get_db()
    
    try:
        if action == 'create_user':
            username = request.form['username']
            password = request.form['password']
            role = request.form['role']
            grade = request.form.get('grade', '').strip()
            branch = request.form.get('branch', '').strip()
            
            db_query(conn, 'INSERT INTO users (username, password_hash, role, grade, branch) VALUES (?, ?, ?, ?, ?)',
                         (username, generate_password_hash(password), role, grade or None, branch or None))
            
            # Eğer sınıf hesabıysa ders programını da kaydet
            if role == 'class' and grade and branch:
                day_map = {
                    'Pazartesi': 'Pazartesi',
                    'Sali': 'Salı',
                    'Carsamba': 'Çarşamba',
                    'Persembe': 'Perşembe',
                    'Cuma': 'Cuma'
                }
                for day_key, day_name in day_map.items():
                    for period in range(1, 8):
                        cell_value = request.form.get(f'sched_{day_key}_{period}', '').strip()
                        if cell_value:
                            # Format: "Ders (Öğretmen)" ya da sadece "Ders"
                            if '(' in cell_value and cell_value.endswith(')'):
                                parts = cell_value.rsplit('(', 1)
                                subject = parts[0].strip()
                                teacher = parts[1].rstrip(')').strip()
                            else:
                                subject = cell_value
                                teacher = ''
                            db_query(conn, 
                                 'INSERT INTO schedules (grade, branch, day, period, subject, teacher) VALUES (?, ?, ?, ?, ?, ?)',
                                 (grade, branch, day_name, period, subject, teacher)
                             )
                            
        elif action == 'edit_user':
            user_id = request.form['id']
            username = request.form['username']
            password = request.form.get('password', '').strip()
            grade = request.form.get('grade', '').strip()
            branch = request.form.get('branch', '').strip()
            
            if password:
                db_query(conn, 'UPDATE users SET username=?, password_hash=?, grade=?, branch=? WHERE id=?',
                             (username, generate_password_hash(password), grade or None, branch or None, user_id))
            else:
                db_query(conn, 'UPDATE users SET username=?, grade=?, branch=? WHERE id=?',
                             (username, grade or None, branch or None, user_id))
                             
        elif action == 'delete_user':
            if session.get('username') == 'netoadmin':
                db_query(conn, 'DELETE FROM users WHERE id = ? AND username != "netoadmin"', (request.form['id'],))
            else:
                db_query(conn, 'DELETE FROM users WHERE id = ? AND role != "admin"', (request.form['id'],))
            
        elif action == 'add_announcement':
            db_query(conn, 'INSERT INTO announcements (title, content, date) VALUES (?, ?, CURRENT_TIMESTAMP)', 
                         (request.form['title'], request.form['content']))
        elif action == 'delete_announcement':
            db_query(conn, 'DELETE FROM announcements WHERE id = ?', (request.form['id'],))
            
        elif action == 'add_exam':
            db_query(conn, 'INSERT INTO exams (title, date) VALUES (?, ?)', 
                         (request.form['title'], request.form['date']))
        elif action == 'delete_exam':
            db_query(conn, 'DELETE FROM exams WHERE id = ?', (request.form['id'],))
            
        elif action == 'add_schedule':
            db_query(conn, 'INSERT INTO schedules (grade, branch, day, period, subject, teacher) VALUES (?, ?, ?, ?, ?, ?)', 
                         (request.form['grade'], request.form['branch'], request.form['day'], 
                           request.form['period'], request.form['subject'], request.form['teacher']))
        elif action == 'delete_schedule':
            db_query(conn, 'DELETE FROM schedules WHERE id = ?', (request.form['id'],))
            
        elif action == 'add_teacher':
            db_query(conn, 'INSERT INTO teachers (name, subject) VALUES (?, ?)', 
                         (request.form['name'], request.form['subject']))
        elif action == 'delete_teacher':
            db_query(conn, 'DELETE FROM teachers WHERE id = ?', (request.form['id'],))
            
        elif action == 'add_exam_key':
            text_content = request.form.get('text_content', '').strip()
            image_filename = None
            
            # Fotoğraf yükleme
            if 'image_file' in request.files:
                file = request.files['image_file']
                if file and file.filename and allowed_file(file.filename):
                    ext = file.filename.rsplit('.', 1)[1].lower()
                    image_filename = f"{uuid.uuid4().hex}.{ext}"
                    file.save(os.path.join(UPLOAD_FOLDER, image_filename))
            
            db_query(conn, 'INSERT INTO exam_keys (exam_id, title, text_content, image_filename) VALUES (?, ?, ?, ?)', 
                         (request.form['exam_id'], request.form['title'], text_content or None, image_filename))
        elif action == 'delete_exam_key':
            # Fotoğrafı da sil
            key_row = db_query(conn, 'SELECT image_filename FROM exam_keys WHERE id = ?', (request.form['id'],), one=True)
            if key_row and key_row['image_filename']:
                img_path = os.path.join(UPLOAD_FOLDER, key_row['image_filename'])
                if os.path.exists(img_path):
                    os.remove(img_path)
            db_query(conn, 'DELETE FROM exam_keys WHERE id = ?', (request.form['id'],))
            
        elif action == 'update_settings':
            db_query(conn, 'UPDATE global_settings SET value = ? WHERE key = ?', (request.form.get('class_of_the_week', ''), 'class_of_the_week'))
            db_query(conn, 'UPDATE global_settings SET value = ? WHERE key = ?', (request.form.get('honor_board', ''), 'honor_board'))
            db_query(conn, 'UPDATE global_settings SET value = ? WHERE key = ?', (request.form.get('flash_message', ''), 'flash_message'))
            db_query(conn, 'UPDATE global_settings SET value = ? WHERE key = ?', (request.form.get('flash_active', '0'), 'flash_active'))
                         
        conn.commit()
        flash('İşlem başarıyla kaydedildi. ✅', 'success')
    except Exception as e:
        flash(f'Hata oluştu: {str(e)}', 'error')
    finally:
        conn.close()
        
    # Sekme hash'ini doğru yönlendir
    tab_map = {
        'create_user': 'users', 'edit_user': 'users', 'delete_user': 'users',
        'add_announcement': 'announcements', 'delete_announcement': 'announcements',
        'add_teacher': 'teachers_tab', 'delete_teacher': 'teachers_tab',
        'add_exam': 'exams_keys', 'delete_exam': 'exams_keys',
        'add_exam_key': 'exams_keys', 'delete_exam_key': 'exams_keys',
        'add_schedule': 'schedules', 'delete_schedule': 'schedules',
        'update_settings': 'settings_tab'
    }
    tab = tab_map.get(action, 'users')
    return redirect(url_for('admin_dashboard') + f'#{tab}')

if __name__ == '__main__':
    if not os.path.exists('gaziantep_neto.db'):
        import database
        database.init_db()
        
    # Self-healing logic for DBs
    try:
        conn = get_db()
        is_pg = hasattr(conn, 'cursor_factory')
        schema = '''
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY if NOT EXISTS id,
            username TEXT UNIQUE,
            password_hash TEXT,
            role TEXT,
            grade TEXT,
            branch TEXT
        );
        CREATE TABLE IF NOT EXISTS announcements (
            id SERIAL PRIMARY KEY,
            title TEXT,
            content TEXT,
            date TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS exams (
            id SERIAL PRIMARY KEY,
            title TEXT,
            date TEXT
        );
        CREATE TABLE IF NOT EXISTS exam_keys (
            id SERIAL PRIMARY KEY,
            exam_id INTEGER,
            title TEXT,
            text_content TEXT,
            image_filename TEXT
        );
        CREATE TABLE IF NOT EXISTS teachers (
            id SERIAL PRIMARY KEY,
            name TEXT,
            subject TEXT
        );
        CREATE TABLE IF NOT EXISTS schedules (
            id SERIAL PRIMARY KEY,
            grade TEXT,
            branch TEXT,
            day TEXT,
            period INTEGER,
            subject TEXT,
            teacher TEXT
        );
        CREATE TABLE IF NOT EXISTS global_settings (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        CREATE TABLE IF NOT EXISTS schedule_metadata (
            grade TEXT,
            branch TEXT,
            last_update TEXT,
            PRIMARY KEY (grade, branch)
        );
        '''
        if is_pg:
            # PG specific schema fixes
            schema = schema.replace('SERIAL PRIMARY KEY if NOT EXISTS id', 'SERIAL PRIMARY KEY')
            schema = schema.replace('INTEGER', 'INT')
            cur = conn.cursor()
            cur.execute(schema)
            cur.close()
        else:
            conn.executescript(schema.replace('SERIAL PRIMARY KEY if NOT EXISTS id', 'INTEGER PRIMARY KEY AUTOINCREMENT').replace('SERIAL PRIMARY KEY', 'INTEGER PRIMARY KEY AUTOINCREMENT').replace('TIMESTAMP', 'DATETIME'))

        for k, v in [('class_of_the_week', ''), ('honor_board', ''), ('flash_message', ''), ('flash_active', '0')]:
            db_query(conn, 'INSERT OR IGNORE INTO global_settings (key, value) VALUES (?, ?)', (k, v))
        
        # Alter columns if sqlite
        if not is_pg:
            try: conn.execute("ALTER TABLE users ADD COLUMN grade TEXT")
            except: pass
            try: conn.execute("ALTER TABLE users ADD COLUMN branch TEXT")
            except: pass
            try: conn.execute("ALTER TABLE exam_keys ADD COLUMN image_filename TEXT")
            except: pass
        
        conn.close()
    except Exception as e:
        print("DB Healing Error:", e)

    import webbrowser
    from threading import Timer
    Timer(1.5, lambda: webbrowser.open("http://127.0.0.1:8000")).start()
    
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(('8.8.8.8', 80)); local_ip = s.getsockname()[0]
    except: local_ip = '127.0.0.1'
    finally: s.close()
    
    print(f"\n=========================================")
    print(f"NETO SİSTEMİ TÜM NETWORKTE AKTİF!")
    print(f"Diğer bilgisayarlardan erişim için: http://{local_ip}:8000")
    print(f"=========================================\n")

    try:
        from waitress import serve
        serve(app, host='0.0.0.0', port=8000)
    except ImportError:
        app.run(host='0.0.0.0', port=8000, debug=False)
