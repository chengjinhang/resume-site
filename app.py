from flask import Flask, request, jsonify
import pymysql
import redis
import bcrypt
import uuid
import os
import time
from werkzeug.utils import secure_filename

app = Flask(__name__, static_folder='frontend', static_url_path='')
# 让接口直接返回中文，而不是 \uXXXX 转义码（终端、日志、截图里都能直接读）
app.json.ensure_ascii = False
app.config['UPLOAD_FOLDER'] = os.path.join(app.static_folder, 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# ----------------- 连接配置 (支持Docker环境变量) -----------------
DB_CONFIG = {
    'host': os.getenv('DB_HOST', '127.0.0.1'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', 'root'),
    'database': os.getenv('DB_NAME', 'exam_db'),
    'charset': 'utf8mb4'
}
def get_db():
    return pymysql.connect(**DB_CONFIG)

r = redis.Redis(
    host=os.getenv('REDIS_HOST', '127.0.0.1'), 
    port=int(os.getenv('REDIS_PORT', 6380)), 
    decode_responses=True
)

# ----------------- 登录失败限制（安全措施：防暴力破解） -----------------
MAX_LOGIN_FAIL = 5          # 允许连续失败次数
LOGIN_LOCK_SECONDS = 300    # 锁定时长（秒）

# ----------------- API：登录 -----------------
@app.route('/api/login', methods=['POST'])
def login():
    data = request.json or {}
    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    fail_key = f"login:fail:{username}"

    # 1. 先看这个账号是否已被锁定
    try:
        fails = int(r.get(fail_key) or 0)
    except (TypeError, ValueError):
        fails = 0

    if fails >= MAX_LOGIN_FAIL:
        ttl = r.ttl(fail_key)
        minutes = max(ttl, 0) // 60 + 1
        return jsonify({"error": f"密码错误次数过多，账号已锁定，请 {minutes} 分钟后再试"}), 429

    # 2. 校验账号密码
    conn = get_db()
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute("SELECT * FROM admins WHERE username=%s", (username,))
        user = cursor.fetchone()
    conn.close()

    ok = False
    if user and password:
        try:
            ok = bcrypt.checkpw(password.encode('utf-8'), user['password_hash'].encode('utf-8'))
        except ValueError:
            ok = False

    # 3. 成功：清空失败计数，发 Token 存进 Redis
    if ok:
        r.delete(fail_key)
        token = str(uuid.uuid4())
        r.setex(f"token:{token}", 7200, user['username'])
        return jsonify({"token": token, "message": "登录成功"})

    # 4. 失败：累加计数（第一次失败时设置过期时间）
    fails = r.incr(fail_key)
    if fails == 1:
        r.expire(fail_key, LOGIN_LOCK_SECONDS)
    left = MAX_LOGIN_FAIL - fails

    if left <= 0:
        return jsonify({"error": "密码错误次数过多，账号已锁定 5 分钟"}), 429
    return jsonify({"error": f"用户名或密码错误，还可尝试 {left} 次"}), 401

# ----------------- API：获取主页数据 -----------------
@app.route('/api/profile', methods=['GET'])
def get_profile():
    conn = get_db()
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute("SELECT * FROM profiles WHERE id=1")
        profile = cursor.fetchone()
        cursor.execute("SELECT * FROM projects WHERE profile_id=1")
        projects = cursor.fetchall()
    conn.close()
    
    if profile:
        profile['projects'] = projects
        return jsonify(profile)
    return jsonify({"error": "未找到数据"}), 404

# ----------------- API：修改数据 -----------------
@app.route('/api/profile', methods=['POST'])
def update_profile():
    token = request.headers.get('Authorization')
    if not token or not r.exists(f"token:{token}"):
        return jsonify({'error': '未登录或登录已过期'}), 403

    new_data = request.json
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute("""
            UPDATE profiles SET name=%s, age=%s, phone=%s, email=%s, advantage=%s, skills=%s, experience=%s, education=%s,
            advantage_img=%s, skills_img=%s, experience_img=%s, education_img=%s WHERE id=1
        """, (new_data.get('name'), new_data.get('age'), new_data.get('phone'), new_data.get('email'),
              new_data.get('advantage'), new_data.get('skills'), new_data.get('experience'), new_data.get('education'),
              new_data.get('advantage_img'), new_data.get('skills_img'), new_data.get('experience_img'), new_data.get('education_img')))
    conn.commit()
    conn.close()
    return jsonify({'message': '保存成功'})

# ----------------- 鉴权：从 Authorization 头取 Token 去 Redis 校验 -----------------
def check_token():
    token = (request.headers.get('Authorization') or '').strip()
    if not token:
        return None
    return r.get(f"token:{token}")

# ----------------- API：项目经历 列表（分页 + 关键字搜索） -----------------
@app.route('/api/projects', methods=['GET'])
def list_projects():
    try:
        page = max(int(request.args.get('page', 1)), 1)
        size = min(max(int(request.args.get('page_size', 3)), 1), 50)
    except (TypeError, ValueError):
        page, size = 1, 3

    keyword = (request.args.get('keyword') or '').strip()

    where = " WHERE profile_id=%s"
    params = [1]
    if keyword:
        where += " AND (title LIKE %s OR tech_stack LIKE %s OR description LIKE %s)"
        like = f"%{keyword}%"
        params += [like, like, like]

    conn = get_db()
    with conn.cursor(pymysql.cursors.DictCursor) as cursor:
        cursor.execute("SELECT COUNT(*) AS total FROM projects" + where, params)
        total = cursor.fetchone()['total']
        offset = (page - 1) * size
        cursor.execute(
            "SELECT id,title,tech_stack,description,image_url FROM projects" + where
            + " ORDER BY id DESC LIMIT %s OFFSET %s", params + [size, offset])
        items = cursor.fetchall()
    conn.close()

    pages = max((total + size - 1) // size, 1)
    return jsonify({"items": items, "total": total, "page": page,
                    "page_size": size, "pages": pages})

# ----------------- API：项目经历 新增 -----------------
@app.route('/api/projects', methods=['POST'])
def create_project():
    if not check_token():
        return jsonify({"error": "未登录或登录已过期"}), 403
    d = request.json or {}
    title = (d.get('title') or '').strip()
    if not title:
        return jsonify({"error": "项目标题不能为空"}), 400
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute(
            "INSERT INTO projects (profile_id,title,tech_stack,description,image_url)"
            " VALUES (%s,%s,%s,%s,%s)",
            (1, title, d.get('tech_stack') or '',
             d.get('description') or '', d.get('image_url') or ''))
        new_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return jsonify({"message": "新增成功", "id": new_id}), 201

# ----------------- API：项目经历 修改 -----------------
@app.route('/api/projects/<int:pid>', methods=['PUT'])
def update_project(pid):
    if not check_token():
        return jsonify({"error": "未登录或登录已过期"}), 403
    d = request.json or {}
    title = (d.get('title') or '').strip()
    if not title:
        return jsonify({"error": "项目标题不能为空"}), 400

    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute("SELECT id FROM projects WHERE id=%s AND profile_id=%s", (pid, 1))
        if cursor.fetchone() is None:
            conn.close()
            return jsonify({"error": "记录不存在"}), 404
        cursor.execute(
            "UPDATE projects SET title=%s, tech_stack=%s, description=%s, image_url=%s"
            " WHERE id=%s AND profile_id=%s",
            (title, d.get('tech_stack') or '', d.get('description') or '',
             d.get('image_url') or '', pid, 1))
    conn.commit()
    conn.close()
    return jsonify({"message": "修改成功"})

# ----------------- API：项目经历 删除 -----------------
@app.route('/api/projects/<int:pid>', methods=['DELETE'])
def delete_project(pid):
    if not check_token():
        return jsonify({"error": "未登录或登录已过期"}), 403
    conn = get_db()
    with conn.cursor() as cursor:
        cursor.execute("DELETE FROM projects WHERE id=%s AND profile_id=%s", (pid, 1))
        affected = cursor.rowcount
    conn.commit()
    conn.close()
    if affected == 0:
        return jsonify({"error": "记录不存在"}), 404
    return jsonify({"message": "删除成功"})

# ----------------- API：退出登录 -----------------
@app.route('/api/logout', methods=['POST'])
def logout():
    token = request.headers.get('Authorization')
    if token:
        r.delete(f"token:{token}")
    return jsonify({'message': '已退出登录'})

# ----------------- API：图片上传 -----------------
@app.route('/api/upload_image', methods=['POST'])
def upload_image():
    if 'file' not in request.files: return jsonify({'error': '没有文件'}), 400
    file = request.files['file']
    if file.filename == '': return jsonify({'error': '未选择文件'}), 400
    if file:
        filename = secure_filename(file.filename)
        filename = f"{int(time.time())}_{filename}"
        filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
        file.save(filepath)
        return jsonify({'url': f'/uploads/{filename}'}), 200

@app.route('/')
def index():
    return app.send_static_file('index.html')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
