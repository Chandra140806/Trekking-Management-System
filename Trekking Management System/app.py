from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
from datetime import datetime
from functools import wraps
from pathlib import Path

app = Flask(__name__)
app.secret_key = 'dev-secret-key'
app.config['DATABASE'] = Path(__file__).parent / 'trekking.db'


def get_db():
    conn = sqlite3.connect(app.config['DATABASE'])
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL,
        full_name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        status TEXT DEFAULT 'active',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS staff (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        full_name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        status TEXT DEFAULT 'pending',
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS treks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        location TEXT NOT NULL,
        difficulty TEXT NOT NULL,
        duration INTEGER NOT NULL,
        available_slots INTEGER NOT NULL,
        assigned_staff_id INTEGER,
        status TEXT NOT NULL DEFAULT 'pending',
        start_date TEXT,
        end_date TEXT,
        description TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY (assigned_staff_id) REFERENCES staff(id)
    );

    CREATE TABLE IF NOT EXISTS bookings (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        trek_id INTEGER NOT NULL,
        booking_date TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Booked',
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (trek_id) REFERENCES treks(id)
    );
    ''')
    conn.commit()
    conn.close()

    ensure_admin()


def ensure_admin():
    conn = get_db()
    admin = conn.execute('SELECT id FROM users WHERE username = ? AND role = ?', ('admin', 'admin')).fetchone()
    if not admin:
        conn.execute(
            'INSERT INTO users (username, password, role, full_name, email, phone, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            ('admin', 'admin123', 'admin', 'System Administrator', 'admin@trek.com', '0000000000', 'active', datetime.now().isoformat())
        )
        conn.commit()
    conn.close()


def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user_id' not in session or 'role' not in session:
                flash('Please log in first.', 'warning')
                return redirect(url_for('login'))
            if role and session['role'] != role:
                flash('Unauthorized access.', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return wrapper
    return decorator


@app.before_request
def before_request():
    if not app.config['DATABASE'].exists():
        init_db()


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        full_name = request.form['full_name'].strip()
        email = request.form['email'].strip()
        phone = request.form['phone'].strip()
        role = request.form['role']

        if role not in ('staff', 'user'):
            flash('Invalid role.', 'danger')
            return redirect(url_for('register'))

        conn = get_db()
        if role == 'staff':
            conn.execute('INSERT INTO staff (username, password, full_name, email, phone, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
                         (username, password, full_name, email, phone, 'pending', datetime.now().isoformat()))
        else:
            conn.execute('INSERT INTO users (username, password, role, full_name, email, phone, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
                         (username, password, 'user', full_name, email, phone, 'active', datetime.now().isoformat()))
        conn.commit()
        conn.close()
        flash('Registration successful. Please log in.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password']
        role = request.form['role']

        conn = get_db()
        if role == 'admin':
            user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ? AND role = ?', (username, password, 'admin')).fetchone()
            if user:
                session['user_id'] = user['id']
                session['role'] = 'admin'
                session['name'] = user['full_name']
                flash('Welcome Admin!', 'success')
                return redirect(url_for('admin_dashboard'))
        elif role == 'staff':
            staff = conn.execute('SELECT * FROM staff WHERE username = ? AND password = ?', (username, password)).fetchone()
            if staff and staff['status'] == 'approved':
                session['user_id'] = staff['id']
                session['role'] = 'staff'
                session['name'] = staff['full_name']
                flash('Welcome Staff!', 'success')
                return redirect(url_for('staff_dashboard'))
            elif staff:
                flash('Your staff account is pending approval.', 'warning')
                return redirect(url_for('login'))
        else:
            user = conn.execute('SELECT * FROM users WHERE username = ? AND password = ? AND role = ?', (username, password, 'user')).fetchone()
            if user:
                session['user_id'] = user['id']
                session['role'] = 'user'
                session['name'] = user['full_name']
                flash('Welcome Trekker!', 'success')
                return redirect(url_for('user_dashboard'))
        conn.close()
        flash('Invalid credentials.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('index'))


@app.route('/admin/dashboard')
@login_required(role='admin')
def admin_dashboard():
    conn = get_db()
    trek_count = conn.execute('SELECT COUNT(*) as c FROM treks').fetchone()['c']
    user_count = conn.execute('SELECT COUNT(*) as c FROM users WHERE role = ?', ('user',)).fetchone()['c']
    staff_count = conn.execute('SELECT COUNT(*) as c FROM staff').fetchone()['c']
    booking_count = conn.execute('SELECT COUNT(*) as c FROM bookings').fetchone()['c']
    pending_staff = conn.execute('SELECT * FROM staff WHERE status = ? ORDER BY id DESC', ('pending',)).fetchall()
    treks = conn.execute('SELECT t.*, s.full_name as staff_name FROM treks t LEFT JOIN staff s ON t.assigned_staff_id = s.id ORDER BY t.id DESC').fetchall()
    bookings = conn.execute('SELECT b.*, u.full_name as user_name, t.name as trek_name FROM bookings b JOIN users u ON b.user_id = u.id JOIN treks t ON b.trek_id = t.id ORDER BY b.id DESC').fetchall()
    conn.close()
    return render_template('admin/dashboard.html', trek_count=trek_count, user_count=user_count, staff_count=staff_count, booking_count=booking_count, pending_staff=pending_staff, treks=treks, bookings=bookings)


@app.route('/admin/trek/new', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_new_trek():
    if request.method == 'POST':
        conn = get_db()
        conn.execute('INSERT INTO treks (name, location, difficulty, duration, available_slots, assigned_staff_id, status, start_date, end_date, description, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', (
            request.form['name'], request.form['location'], request.form['difficulty'], request.form['duration'], request.form['available_slots'], request.form['assigned_staff_id'] or None, request.form['status'], request.form['start_date'], request.form['end_date'], request.form['description'], datetime.now().isoformat()
        ))
        conn.commit()
        conn.close()
        flash('Trek created.', 'success')
        return redirect(url_for('admin_dashboard'))
    conn = get_db()
    staff = conn.execute('SELECT * FROM staff WHERE status = ? ORDER BY full_name', ('approved',)).fetchall()
    conn.close()
    return render_template('admin/new_trek.html', staff=staff)


@app.route('/admin/trek/<int:trek_id>/edit', methods=['GET', 'POST'])
@login_required(role='admin')
def admin_edit_trek(trek_id):
    conn = get_db()
    trek = conn.execute('SELECT * FROM treks WHERE id = ?', (trek_id,)).fetchone()
    if request.method == 'POST':
        conn.execute('UPDATE treks SET name=?, location=?, difficulty=?, duration=?, available_slots=?, assigned_staff_id=?, status=?, start_date=?, end_date=?, description=? WHERE id=?', (
            request.form['name'], request.form['location'], request.form['difficulty'], request.form['duration'], request.form['available_slots'], request.form['assigned_staff_id'] or None, request.form['status'], request.form['start_date'], request.form['end_date'], request.form['description'], trek_id
        ))
        conn.commit()
        conn.close()
        flash('Trek updated.', 'success')
        return redirect(url_for('admin_dashboard'))
    staff = conn.execute('SELECT * FROM staff WHERE status = ? ORDER BY full_name', ('approved',)).fetchall()
    conn.close()
    return render_template('admin/edit_trek.html', trek=trek, staff=staff)


@app.route('/admin/trek/<int:trek_id>/delete', methods=['POST'])
@login_required(role='admin')
def admin_delete_trek(trek_id):
    conn = get_db()
    conn.execute('DELETE FROM bookings WHERE trek_id = ?', (trek_id,))
    conn.execute('DELETE FROM treks WHERE id = ?', (trek_id,))
    conn.commit()
    conn.close()
    flash('Trek deleted.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/staff/approve/<int:staff_id>', methods=['POST'])
@login_required(role='admin')
def admin_approve_staff(staff_id):
    conn = get_db()
    conn.execute('UPDATE staff SET status = ? WHERE id = ?', ('approved', staff_id))
    conn.commit()
    conn.close()
    flash('Staff approved.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/staff/blacklist/<int:staff_id>', methods=['POST'])
@login_required(role='admin')
def admin_blacklist_staff(staff_id):
    conn = get_db()
    conn.execute('UPDATE staff SET status = ? WHERE id = ?', ('blacklisted', staff_id))
    conn.commit()
    conn.close()
    flash('Staff blacklisted.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/user/blacklist/<int:user_id>', methods=['POST'])
@login_required(role='admin')
def admin_blacklist_user(user_id):
    conn = get_db()
    conn.execute('UPDATE users SET status = ? WHERE id = ?', ('blacklisted', user_id))
    conn.commit()
    conn.close()
    flash('User blacklisted.', 'success')
    return redirect(url_for('admin_dashboard'))


@app.route('/admin/search')
@login_required(role='admin')
def admin_search():
    q = request.args.get('q', '').strip()
    conn = get_db()
    users = conn.execute('SELECT * FROM users WHERE full_name LIKE ? OR username LIKE ? OR CAST(id AS TEXT) LIKE ?', ('%' + q + '%', '%' + q + '%', '%' + q + '%')).fetchall() if q else []
    staff = conn.execute('SELECT * FROM staff WHERE full_name LIKE ? OR username LIKE ? OR CAST(id AS TEXT) LIKE ?', ('%' + q + '%', '%' + q + '%', '%' + q + '%')).fetchall() if q else []
    treks = conn.execute('SELECT * FROM treks WHERE name LIKE ? OR location LIKE ? OR CAST(id AS TEXT) LIKE ?', ('%' + q + '%', '%' + q + '%', '%' + q + '%')).fetchall() if q else []
    conn.close()
    return render_template('admin/search.html', users=users, staff=staff, treks=treks, q=q)


@app.route('/staff/dashboard')
@login_required(role='staff')
def staff_dashboard():
    conn = get_db()
    staff_id = session['user_id']
    treks = conn.execute('SELECT * FROM treks WHERE assigned_staff_id = ? ORDER BY id DESC', (staff_id,)).fetchall()
    counts = {}
    for trek in treks:
        counts[trek['id']] = conn.execute('SELECT COUNT(*) as c FROM bookings WHERE trek_id = ?', (trek['id'],)).fetchone()['c']
    conn.close()
    return render_template('staff/dashboard.html', treks=treks, counts=counts)


@app.route('/staff/trek/<int:trek_id>/update', methods=['GET', 'POST'])
@login_required(role='staff')
def staff_update_trek(trek_id):
    conn = get_db()
    trek = conn.execute('SELECT * FROM treks WHERE id = ? AND assigned_staff_id = ?', (trek_id, session['user_id'])).fetchone()
    if not trek:
        conn.close()
        flash('You can only manage assigned treks.', 'danger')
        return redirect(url_for('staff_dashboard'))
    if request.method == 'POST':
        conn.execute('UPDATE treks SET available_slots=?, status=? WHERE id=?', (request.form['available_slots'], request.form['status'], trek_id))
        conn.commit()
        conn.close()
        flash('Trek updated.', 'success')
        return redirect(url_for('staff_dashboard'))
    conn.close()
    return render_template('staff/update_trek.html', trek=trek)


@app.route('/staff/trek/<int:trek_id>/participants')
@login_required(role='staff')
def staff_participants(trek_id):
    conn = get_db()
    trek = conn.execute('SELECT * FROM treks WHERE id = ? AND assigned_staff_id = ?', (trek_id, session['user_id'])).fetchone()
    if not trek:
        conn.close()
        flash('You can only view assigned treks.', 'danger')
        return redirect(url_for('staff_dashboard'))
    participants = conn.execute('SELECT b.*, u.full_name, u.email FROM bookings b JOIN users u ON b.user_id = u.id WHERE b.trek_id = ? ORDER BY b.id DESC', (trek_id,)).fetchall()
    conn.close()
    return render_template('staff/participants.html', trek=trek, participants=participants)


@app.route('/user/dashboard')
@login_required(role='user')
def user_dashboard():
    conn = get_db()
    treks = conn.execute('SELECT * FROM treks WHERE status = ? ORDER BY start_date', ('Open',)).fetchall()
    bookings = conn.execute('SELECT b.*, t.name as trek_name, t.status as trek_status FROM bookings b JOIN treks t ON b.trek_id = t.id WHERE b.user_id = ? ORDER BY b.id DESC', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('user/dashboard.html', treks=treks, bookings=bookings)


@app.route('/user/search')
@login_required(role='user')
def user_search():
    q = request.args.get('q', '').strip()
    difficulty = request.args.get('difficulty', '')
    location = request.args.get('location', '')
    conn = get_db()
    query = 'SELECT * FROM treks WHERE status = ?'
    params = ['Open']
    if q:
        query += ' AND (name LIKE ? OR location LIKE ?)' 
        params.extend(['%' + q + '%', '%' + q + '%'])
    if difficulty:
        query += ' AND difficulty = ?'
        params.append(difficulty)
    if location:
        query += ' AND location LIKE ?'
        params.append('%' + location + '%')
    treks = conn.execute(query, params).fetchall()
    conn.close()
    return render_template('user/search.html', treks=treks, q=q, difficulty=difficulty, location=location)


@app.route('/user/book/<int:trek_id>', methods=['POST'])
@login_required(role='user')
def book_trek(trek_id):
    conn = get_db()
    user = conn.execute('SELECT status FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    if user and user['status'] == 'blacklisted':
        conn.close()
        flash('Your account is blacklisted.', 'danger')
        return redirect(url_for('user_dashboard'))
    trek = conn.execute('SELECT * FROM treks WHERE id = ?', (trek_id,)).fetchone()
    if not trek or trek['status'] != 'Open':
        conn.close()
        flash('This trek is not available for booking.', 'danger')
        return redirect(url_for('user_dashboard'))
    if trek['available_slots'] <= 0:
        conn.close()
        flash('No slots available.', 'danger')
        return redirect(url_for('user_dashboard'))
    existing = conn.execute('SELECT * FROM bookings WHERE user_id = ? AND trek_id = ?', (session['user_id'], trek_id)).fetchone()
    if existing:
        conn.close()
        flash('You already booked this trek.', 'warning')
        return redirect(url_for('user_dashboard'))
    conn.execute('INSERT INTO bookings (user_id, trek_id, booking_date, status) VALUES (?, ?, ?, ?)', (session['user_id'], trek_id, datetime.now().isoformat(), 'Booked'))
    conn.execute('UPDATE treks SET available_slots = available_slots - 1 WHERE id = ?', (trek_id,))
    conn.commit()
    conn.close()
    flash('Trek booked successfully.', 'success')
    return redirect(url_for('user_dashboard'))


@app.route('/user/profile', methods=['GET', 'POST'])
@login_required(role='user')
def user_profile():
    conn = get_db()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (session['user_id'],)).fetchone()
    if request.method == 'POST':
        conn.execute('UPDATE users SET full_name=?, email=?, phone=? WHERE id=?', (request.form['full_name'], request.form['email'], request.form['phone'], session['user_id']))
        conn.commit()
        conn.close()
        flash('Profile updated.', 'success')
        return redirect(url_for('user_dashboard'))
    conn.close()
    return render_template('user/profile.html', user=user)


@app.route('/user/history')
@login_required(role='user')
def user_history():
    conn = get_db()
    bookings = conn.execute('SELECT b.*, t.name as trek_name, t.location, t.difficulty, t.start_date FROM bookings b JOIN treks t ON b.trek_id = t.id WHERE b.user_id = ? ORDER BY b.id DESC', (session['user_id'],)).fetchall()
    conn.close()
    return render_template('user/history.html', bookings=bookings)


if __name__ == '__main__':
    init_db()
    app.run(debug=True)
