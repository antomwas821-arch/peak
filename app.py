from __future__ import annotations
import os, re, sqlite3, secrets, click
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from flask import Flask, jsonify, request, session, send_from_directory, abort
from werkzeug.security import generate_password_hash, check_password_hash
from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
DB_PATH = Path(os.environ.get('DATABASE_PATH', BASE / 'instance' / 'sunpeak.db'))
app = Flask(__name__, static_folder=None)
app.config.update(
    SECRET_KEY=os.environ.get('SECRET_KEY', 'CHANGE-THIS-BEFORE-DEPLOYMENT-' + secrets.token_urlsafe(24)),
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('COOKIE_SECURE', '0') == '1',
    PERMANENT_SESSION_LIFETIME=60*60*24*7, MAX_CONTENT_LENGTH=2*1024*1024,
)

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 phone TEXT DEFAULT '', password_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'customer',
 active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS products (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'Home',
 price_label TEXT NOT NULL DEFAULT 'Request a quote', price_amount REAL DEFAULT 0,
 description TEXT NOT NULL DEFAULT '', image_url TEXT DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS inquiries (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT NOT NULL, email TEXT NOT NULL,
 phone TEXT DEFAULT '', subject TEXT DEFAULT 'Website enquiry', message TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL,
 FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS consultations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, name TEXT NOT NULL, phone TEXT NOT NULL,
 application TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'new', created_at TEXT NOT NULL,
 FOREIGN KEY(user_id) REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS newsletter_subscribers (
 id INTEGER PRIMARY KEY AUTOINCREMENT, email TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
 id INTEGER PRIMARY KEY AUTOINCREMENT, sender_id INTEGER NOT NULL, recipient_id INTEGER,
 inquiry_id INTEGER, body TEXT NOT NULL, created_at TEXT NOT NULL, read_at TEXT,
 FOREIGN KEY(sender_id) REFERENCES users(id), FOREIGN KEY(recipient_id) REFERENCES users(id),
 FOREIGN KEY(inquiry_id) REFERENCES inquiries(id)
);
'''

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

DEFAULT_PRODUCTS = [
 ('Home Starter Solar Kit','Home','From KSh 85,000',85000,'A practical entry-level solar package for lighting, phone charging, television and other essential low-power appliances.','https://images.unsplash.com/photo-1509391366360-2e959784a276?auto=format&fit=crop&q=80&w=800'),
 ('Family Home Solar System','Home','Request a quote',185000,'A configurable hybrid solar system designed to support everyday household loads and provide backup during grid interruptions.','https://images.unsplash.com/photo-1508514177221-188b1cf16e9d?auto=format&fit=crop&q=80&w=800'),
 ('Business Solar Solution','Business','Custom quotation',420000,'Scalable solar power for shops, offices and small enterprises.','https://images.unsplash.com/photo-1497435334941-8c899ee9e8e9?auto=format&fit=crop&q=80&w=800'),
 ('Solar Water Pumping','Farm','Request a quote',260000,'Solar water pumping solutions for irrigation, livestock and domestic water supply.','https://images.unsplash.com/photo-1497435334941-8c899ee9e8e9?auto=format&fit=crop&q=80&w=800'),
 ('Solar Backup & Battery Upgrade','Home','Custom quotation',145000,'Add battery storage or upgrade an existing solar installation for improved backup.','https://images.unsplash.com/photo-1509391366360-2e959784a276?auto=format&fit=crop&q=80&w=800'),
 ('Solar Hot Water System','Home','Request a quote',95000,'Solar water heating options for households, guest houses and hospitality facilities.','https://images.unsplash.com/photo-1473341304170-971dccb5ac1e?auto=format&fit=crop&q=80&w=800'),
 ('Large Hybrid Solar System','Business','Custom quotation',650000,'A larger hybrid solar solution for high-demand homes, institutions and facilities.','https://images.unsplash.com/photo-1508514177221-188b1cf16e9d?auto=format&fit=crop&q=80&w=800'),
 ('Off-Grid Solar Package','Farm','Custom quotation',330000,'An off-grid solar system for locations with limited or no utility connection.','https://images.unsplash.com/photo-1497435334941-8c899ee9e8e9?auto=format&fit=crop&q=80&w=800')
]

def init_db():
    with db() as con:
        con.executescript(SCHEMA)
        if con.execute('SELECT COUNT(*) FROM products').fetchone()[0] == 0:
            con.executemany('INSERT INTO products(title,category,price_label,price_amount,description,image_url,created_at) VALUES(?,?,?,?,?,?,?)', [(*p, now()) for p in DEFAULT_PRODUCTS])

init_db()

@app.before_request
def prepare():
    if 'csrf' not in session: session['csrf'] = secrets.token_urlsafe(24)

@app.after_request
def security_headers(resp):
    resp.headers['X-Content-Type-Options'] = 'nosniff'
    resp.headers['X-Frame-Options'] = 'SAMEORIGIN'
    resp.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'
    resp.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
    return resp

def current_user():
    uid = session.get('user_id')
    if not uid: return None
    with db() as con: row = con.execute('SELECT id,name,email,phone,role,active FROM users WHERE id=?', (uid,)).fetchone()
    return dict(row) if row and row['active'] else None

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user(): return jsonify(error='Please sign in to continue.'), 401
        return fn(*args, **kwargs)
    return wrapper

def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user: return jsonify(error='Please sign in.'), 401
        if user['role'] != 'admin': return jsonify(error='Administrator access required.'), 403
        return fn(*args, **kwargs)
    return wrapper

@app.before_request
def csrf_guard():
    if request.method in ('POST','PUT','PATCH','DELETE') and request.path.startswith('/api/'):
        token = request.headers.get('X-CSRF-Token', '')
        if not token or not secrets.compare_digest(token, session.get('csrf','')):
            return jsonify(error='Security token expired. Refresh the page and try again.'), 400

def clean(value, limit=4000): return str(value or '').strip()[:limit]
def valid_email(value): return bool(re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value or ''))
def payload(): return request.get_json(silent=True) or {}

@app.get('/')
def home(): return send_from_directory(BASE, 'index.html')
@app.get('/portal')
def portal(): return send_from_directory(BASE, 'portal.html')
@app.get('/admin')
def admin_page(): return send_from_directory(BASE, 'admin.html')
@app.get('/<path:path>')
def assets(path):
    if path.startswith('api/'): abort(404)
    return send_from_directory(BASE, path)

@app.get('/api/csrf')
def csrf(): return jsonify(csrfToken=session['csrf'])
@app.get('/api/me')
def me(): return jsonify(user=current_user())

@app.post('/api/auth/register')
def register():
    data=payload(); name=clean(data.get('name'),100); email=clean(data.get('email'),180).lower(); phone=clean(data.get('phone'),40); password=str(data.get('password') or '')
    if len(name)<2 or not valid_email(email) or len(password)<10:
        return jsonify(error='Enter your name, a valid email and a password of at least 10 characters.'), 400
    try:
        with db() as con:
            cur=con.execute('INSERT INTO users(name,email,phone,password_hash,role,created_at) VALUES(?,?,?,?,?,?)',(name,email,phone,generate_password_hash(password),'customer',now()))
            uid=cur.lastrowid
        session.clear(); session['user_id']=uid; session['csrf']=secrets.token_urlsafe(24); session.permanent=True
        return jsonify(user=current_user(),csrfToken=session['csrf']), 201
    except sqlite3.IntegrityError: return jsonify(error='An account with this email already exists.'), 409

@app.post('/api/auth/login')
def auth_login():
    data=payload(); email=clean(data.get('email'),180).lower(); password=str(data.get('password') or '')
    with db() as con: row=con.execute('SELECT * FROM users WHERE email=? AND active=1',(email,)).fetchone()
    if not row or not check_password_hash(row['password_hash'],password): return jsonify(error='Incorrect email or password.'), 401
    session.clear(); session['user_id']=row['id']; session['csrf']=secrets.token_urlsafe(24); session.permanent=True
    return jsonify(user=current_user(),csrfToken=session['csrf'])

@app.post('/api/auth/logout')
@login_required
def logout(): session.clear(); return jsonify(ok=True)

@app.post('/api/inquiries')
def create_inquiry():
    data=payload(); user=current_user(); name=clean(data.get('name') or (user or {}).get('name'),100); email=clean(data.get('email') or (user or {}).get('email'),180).lower(); phone=clean(data.get('phone') or (user or {}).get('phone'),40); message=clean(data.get('message'),4000); subject=clean(data.get('subject') or 'Website enquiry',160)
    if len(name)<2 or not valid_email(email) or len(message)<5: return jsonify(error='Please provide your name, valid email and a message.'),400
    with db() as con: cur=con.execute('INSERT INTO inquiries(user_id,name,email,phone,subject,message,created_at) VALUES(?,?,?,?,?,?,?)',((user or {}).get('id'),name,email,phone,subject,message,now())); iid=cur.lastrowid
    return jsonify(ok=True,id=iid,message='Your enquiry has been received. Our team will get back to you.'),201

@app.post('/api/consultations')
def consultation():
    data=payload(); user=current_user(); name=clean(data.get('name') or (user or {}).get('name'),100); phone=clean(data.get('phone') or (user or {}).get('phone'),40); application=clean(data.get('application'),100)
    if len(name)<2 or len(phone)<7: return jsonify(error='Please enter your name and a valid phone number.'),400
    with db() as con: cur=con.execute('INSERT INTO consultations(user_id,name,phone,application,created_at) VALUES(?,?,?,?,?)',((user or {}).get('id'),name,phone,application,now())); cid=cur.lastrowid
    return jsonify(ok=True,id=cid,message='Your consultation request has been received.'),201

@app.post('/api/newsletter')
def newsletter():
    email=clean(payload().get('email'),180).lower()
    if not valid_email(email): return jsonify(error='Enter a valid email address.'),400
    try:
        with db() as con: con.execute('INSERT INTO newsletter_subscribers(email,created_at) VALUES(?,?)',(email,now()))
    except sqlite3.IntegrityError: return jsonify(ok=True,message='This email is already subscribed.')
    return jsonify(ok=True,message='You have been subscribed successfully.'),201

@app.get('/api/products')
def products():
    with db() as con: rows=con.execute('SELECT id,title,category,price_label,price_amount,description,image_url FROM products WHERE active=1 ORDER BY id').fetchall()
    return jsonify(products=[dict(r) for r in rows])

@app.get('/api/customer/inquiries')
@login_required
def customer_inquiries():
    user=current_user()
    with db() as con: rows=con.execute('SELECT id,subject,message,status,created_at FROM inquiries WHERE user_id=? ORDER BY id DESC',(user['id'],)).fetchall()
    return jsonify(inquiries=[dict(r) for r in rows])

@app.get('/api/customer/messages')
@login_required
def customer_messages():
    user=current_user()
    with db() as con: rows=con.execute('SELECT m.id,m.body,m.created_at,m.sender_id,u.name AS sender_name FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.sender_id=? OR m.recipient_id=? ORDER BY m.id',(user['id'],user['id'])).fetchall()
    return jsonify(messages=[dict(r) for r in rows])

@app.post('/api/customer/messages')
@login_required
def customer_send_message():
    user=current_user(); body=clean(payload().get('message'),3000)
    if len(body)<1: return jsonify(error='Write a message first.'),400
    with db() as con:
        admin=con.execute("SELECT id FROM users WHERE role='admin' AND active=1 ORDER BY id LIMIT 1").fetchone()
        if not admin: return jsonify(error='Customer support is not configured yet. Please use the contact form.'),503
        con.execute('INSERT INTO messages(sender_id,recipient_id,body,created_at) VALUES(?,?,?,?)',(user['id'],admin['id'],body,now()))
    return jsonify(ok=True,message='Message sent to SunPeak support.'),201

@app.get('/api/admin/overview')
@admin_required
def admin_overview():
    with db() as con:
        counts={k:con.execute(q).fetchone()[0] for k,q in {'customers':"SELECT COUNT(*) FROM users WHERE role='customer'",'inquiries':'SELECT COUNT(*) FROM inquiries','new_inquiries':"SELECT COUNT(*) FROM inquiries WHERE status='new'",'consultations':'SELECT COUNT(*) FROM consultations','subscribers':'SELECT COUNT(*) FROM newsletter_subscribers','products':'SELECT COUNT(*) FROM products'}.items()}
    return jsonify(counts=counts)

@app.get('/api/admin/inquiries')
@admin_required
def admin_inquiries():
    with db() as con: rows=con.execute('SELECT * FROM inquiries ORDER BY id DESC').fetchall()
    return jsonify(inquiries=[dict(r) for r in rows])

@app.patch('/api/admin/inquiries/<int:iid>')
@admin_required
def update_inquiry(iid):
    status=clean(payload().get('status'),20)
    if status not in ('new','in_progress','resolved'): return jsonify(error='Invalid status.'),400
    with db() as con: cur=con.execute('UPDATE inquiries SET status=? WHERE id=?',(status,iid))
    if not cur.rowcount: return jsonify(error='Enquiry not found.'),404
    return jsonify(ok=True)

@app.get('/api/admin/consultations')
@admin_required
def admin_consultations():
    with db() as con: rows=con.execute('SELECT * FROM consultations ORDER BY id DESC').fetchall()
    return jsonify(consultations=[dict(r) for r in rows])

@app.get('/api/admin/users')
@admin_required
def admin_users():
    with db() as con: rows=con.execute("SELECT id,name,email,phone,role,active,created_at FROM users ORDER BY id DESC").fetchall()
    return jsonify(users=[dict(r) for r in rows])

@app.get('/api/admin/products')
@admin_required
def admin_products():
    with db() as con: rows=con.execute('SELECT * FROM products ORDER BY id DESC').fetchall()
    return jsonify(products=[dict(r) for r in rows])

@app.post('/api/admin/products')
@admin_required
def add_product():
    d=payload(); title=clean(d.get('title'),140); category=clean(d.get('category'),60); description=clean(d.get('description'),3000); price=clean(d.get('price_label'),100); image=clean(d.get('image_url'),500)
    if not title: return jsonify(error='Product title is required.'),400
    with db() as con: cur=con.execute('INSERT INTO products(title,category,price_label,price_amount,description,image_url,created_at) VALUES(?,?,?,?,?,?,?)',(title,category or 'Home',price or 'Request a quote',float(d.get('price_amount') or 0),description,image,now()))
    return jsonify(ok=True,id=cur.lastrowid),201

@app.patch('/api/admin/products/<int:pid>')
@admin_required
def edit_product(pid):
    d=payload(); allowed={'title','category','price_label','description','image_url','active'}; fields={k:d[k] for k in allowed if k in d}
    if not fields: return jsonify(error='No fields supplied.'),400
    sql=', '.join(f'{k}=?' for k in fields)
    with db() as con: cur=con.execute(f'UPDATE products SET {sql} WHERE id=?',(*fields.values(),pid))
    if not cur.rowcount: return jsonify(error='Product not found.'),404
    return jsonify(ok=True)

@app.delete('/api/admin/products/<int:pid>')
@admin_required
def delete_product(pid):
    with db() as con: cur=con.execute('UPDATE products SET active=0 WHERE id=?',(pid,))
    if not cur.rowcount: return jsonify(error='Product not found.'),404
    return jsonify(ok=True)

@app.get('/api/admin/messages')
@admin_required
def admin_messages():
    with db() as con: rows=con.execute('SELECT m.*,s.name AS sender_name,s.email AS sender_email,s.role AS sender_role,r.name AS recipient_name FROM messages m JOIN users s ON s.id=m.sender_id LEFT JOIN users r ON r.id=m.recipient_id ORDER BY m.id DESC').fetchall()
    return jsonify(messages=[dict(r) for r in rows])

@app.post('/api/admin/messages/<int:uid>')
@admin_required
def admin_reply(uid):
    body=clean(payload().get('message'),3000); admin=current_user()
    if not body: return jsonify(error='Write a reply first.'),400
    with db() as con:
        target=con.execute('SELECT id FROM users WHERE id=? AND role="customer"',(uid,)).fetchone()
        if not target: return jsonify(error='Customer not found.'),404
        con.execute('INSERT INTO messages(sender_id,recipient_id,body,created_at) VALUES(?,?,?,?)',(admin['id'],uid,body,now()))
    return jsonify(ok=True),201

@app.cli.command('create-admin')
@click.option('--name', prompt=True)
@click.option('--email', prompt=True)
@click.option('--password', prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin(name,email,password):
    """Create the first administrator account."""
    init_db()
    email=email.strip().lower()
    if not valid_email(email) or len(password)<12: raise click.ClickException('Use a valid email and password of at least 12 characters.')
    try:
        with db() as con: con.execute('INSERT INTO users(name,email,password_hash,role,created_at) VALUES(?,?,?,?,?)',(name.strip(),email,generate_password_hash(password),'admin',now()))
        click.echo('Administrator created. Keep the credentials private.')
    except sqlite3.IntegrityError: raise click.ClickException('That email already has an account.')

@app.cli.command('init-db')
def init_db_command(): init_db(); click.echo(f'Database ready: {DB_PATH}')

if __name__ == '__main__':
    app.run(host='127.0.0.1',port=int(os.environ.get('PORT',5000)),debug=os.environ.get('FLASK_DEBUG')=='1')
