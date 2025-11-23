import sqlite3
import json
import uuid
import re 
from flask import Flask, jsonify, request, g, render_template
from contextlib import closing
from flask_cors import CORS 
from datetime import datetime

# --- Configuration ---
DATABASE = 'helpconnect.db'
app = Flask(__name__)
CORS(app) 
app.config['DEBUG'] = True 

# --- Database Helper Functions ---

def connect_db():
    """Connects to the specific database."""
    rv = sqlite3.connect(DATABASE)
    rv.row_factory = sqlite3.Row
    return rv

def get_db():
    """Opens a new database connection if there is none yet for the current application context."""
    if not hasattr(g, 'sqlite_db'):
        g.sqlite_db = connect_db()
    return g.sqlite_db

@app.teardown_appcontext
def close_db(error):
    """Closes the database connection at the end of the request."""
    if hasattr(g, 'sqlite_db'):
        g.sqlite_db.close()

def init_db():
    """Initializes the database from the schema.sql file."""
    with app.app_context():
        db = get_db()
        try:
            with app.open_resource('schema.sql', mode='r') as f:
                db.cursor().executescript(f.read())
            db.commit()
            print("Database initialized successfully.")
        except IOError:
            print("ERROR: schema.sql not found. Cannot initialize database.")

def log_action(user_id, action, details):
    """Inserts an action into the user_logs table for manual logging."""
    db = get_db()
    log_id = str(uuid.uuid4())
    try:
        db.execute("""
            INSERT INTO user_logs (log_id, user_id, action, details)
            VALUES (?, ?, ?, ?)
        """, (log_id, user_id, action, details))
        db.commit()
    except Exception as e:
        app.logger.error(f"Error logging action: {e}")

# --- Helper Data Cleaning/Standardization Logic (Moved from Trigger) ---
def clean_profile_data(data):
    """Standardizes phone, state, and city data for consistency."""
    phone = data.get('phone')
    city = data.get('city')
    role = data.get('role')

    if phone:
        # 1. Phone Number Formatting: Clean up spaces/dashes and add '+91' if missing
        cleaned_phone = re.sub(r'[\s-]', '', phone)
        if not cleaned_phone.startswith('+91'):
            data['phone'] = '+91' + cleaned_phone
        else:
            data['phone'] = cleaned_phone

    # 2. State Enforcement: Force state to 'Maharashtra'
    data['state'] = 'Maharashtra'

    # 3. City Enforcement (For Helpers Only): If helper city is outside supported area, force to 'Mumbai'
    if role == 'helper' and city and city.lower() not in ['mumbai', 'pune']:
        data['city'] = 'Mumbai'

    # 4. Set default member_since year if NULL
    if data.get('member_since') is None:
        data['member_since'] = datetime.now().year
    
    # 5. Add default is_verified (0=Pending, 1=Verified, -1=Rejected)
    if 'is_verified' not in data:
        data['is_verified'] = 0 
    
    # 6. Default document URL (mocking file upload)
    if 'document_url' not in data:
        data['document_url'] = 'https://placehold.co/300x200/505050/ffffff?text=Document+Placeholder'

    return data

# --- Serve HTML Pages (Added Admin Dashboard) ---

@app.route('/')
def home():
    return render_template('home.html')

@app.route('/login')
def login_page():
    return render_template('login.html')

@app.route('/register')
def register_page():
    return render_template('register.html')

@app.route('/search')
def search_page():
    return render_template('search.html')

@app.route('/client-dashboard')
def client_dashboard():
    return render_template('client-dashboard.html')

@app.route('/helper-dashboard')
def helper_dashboard():
    return render_template('helper-dashboard.html')

@app.route('/admin-dashboard') # NEW ROUTE
def admin_dashboard():
    return render_template('admin-dashboard.html')

@app.route('/helper-profile/<helper_id>')
def helper_profile_page(helper_id):
    user_id = request.args.get('viewer_id', 'ANONYMOUS') 
    log_action(user_id, 'PROFILE_VIEWED', f"Viewer: {user_id} viewed helper: {helper_id}")
    return render_template('helper-profile.html', helper_id=helper_id)

@app.route('/book-service/<helper_id>')
def book_service_page(helper_id):
    return render_template('book-service.html', helper_id=helper_id)

# --- Authentication Endpoints ---

@app.route('/api/register', methods=['POST'])
def register_user():
    data = request.json
    required_fields = ['email', 'password', 'full_name', 'city', 'role']
    
    if not all(field in data for field in required_fields):
        return jsonify({"error": "Missing required registration fields."}), 400
    
    db = get_db()
    try:
        if db.execute('SELECT id FROM profiles WHERE email = ?', (data['email'],)).fetchone():
            log_action(None, 'REGISTER_FAILED', f"Attempted email already exists: {data['email']}")
            return jsonify({"error": "User with this email already exists."}), 409

        new_id = str(uuid.uuid4()) 
        mock_password_hash = "mock_hash" 

        skills = data.get('skills', 'General')
        hourly_rate = data.get('hourly_rate', None) if data['role'] == 'helper' else None
        
        # Set default verification status and document URL (if helper)
        if data['role'] in ['admin', 'client']:
            data['is_verified'] = 1 # Auto-verify admin/client
        else:
            data['is_verified'] = 0 # Pending for helper
            
        data['id'] = new_id
        data['password_hash'] = mock_password_hash
        data['skills'] = skills
        data['hourly_rate'] = hourly_rate
            
        cleaned_data = clean_profile_data(data)

        db.execute("""
            INSERT INTO profiles (id, email, password_hash, role, full_name, city, state, description, skills, hourly_rate, member_since, phone, is_verified, document_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            cleaned_data['id'], cleaned_data['email'], cleaned_data['password_hash'], cleaned_data['role'], cleaned_data['full_name'], 
            cleaned_data['city'], cleaned_data['state'], cleaned_data.get('description'), cleaned_data['skills'], cleaned_data['hourly_rate'], 
            cleaned_data['member_since'], cleaned_data.get('phone'), cleaned_data['is_verified'], cleaned_data['document_url']
        ))
        db.commit()
        
        log_action(new_id, 'REGISTER_SUCCESS', f"New user registered: {data['full_name']} as {data['role']}")
        
        return jsonify({
            "message": "Registration successful! If you registered as a helper, your account is pending admin verification.",
            "user_id": new_id,
            "role": data['role'],
            "is_verified": cleaned_data['is_verified']
        }), 201
    except Exception as e:
        app.logger.error(f"Registration failed: {e}")
        return jsonify({"error": "Database error during registration."}), 500

@app.route('/api/login', methods=['POST'])
def login_user():
    data = request.json
    email = data.get('email')
    password = data.get('password')
        
    db = get_db()
    # Also fetch is_verified status for helper checks
    user = db.execute('SELECT id, role, password_hash, full_name, is_verified FROM profiles WHERE email = ?', (email,)).fetchone()
    
    if not user:
        log_action(None, 'LOGIN_FAILED', f"User not found for attempted email: {email}")
        return jsonify({"error": "Invalid email or password."}), 401
        
    if user['password_hash'] == 'mock_hash' and password == 'password':
        
        # Check verification status only for helpers
        if user['role'] == 'helper' and user['is_verified'] == 0:
            log_action(user['id'], 'LOGIN_BLOCKED', f"Pending helper login attempt: {email}")
            return jsonify({"error": "Your helper account is pending verification by the admin."}), 403
        
        if user['role'] == 'helper' and user['is_verified'] == -1:
            log_action(user['id'], 'LOGIN_BLOCKED', f"Rejected helper login attempt: {email}")
            return jsonify({"error": "Your helper account registration was rejected by the admin. Please contact support."}), 403

        log_action(user['id'], 'LOGIN_SUCCESS', f"User: {user['full_name']} logged in.")
        return jsonify({
            "message": "Login successful!",
            "user_id": user['id'],
            "full_name": user['full_name'],
            "role": user['role']
        }), 200
    else:
        log_action(user['id'], 'LOGIN_FAILED', f"Incorrect password for user: {email}")
        return jsonify({"error": "Invalid email or password."}), 401

# --- Admin Endpoints ---

@app.route('/api/admin/unverified_helpers', methods=['GET'])
def get_unverified_helpers():
    """Fetches helper profiles that are pending verification (is_verified = 0)."""
    db = get_db()
    try:
        # Fetch document_url for admin review
        cur = db.execute("SELECT id, full_name, email, city, skills, created_at, document_url, description FROM profiles WHERE role = 'helper' AND is_verified = 0 ORDER BY created_at ASC")
        unverified_list = [dict(row) for row in cur.fetchall()]
        return jsonify(unverified_list)
    except Exception as e:
        app.logger.error(f"Error fetching unverified helpers: {e}")
        return jsonify({"error": "Could not retrieve unverified helper data."}), 500


@app.route('/api/admin/verify_helper/<string:helper_id>', methods=['PUT'])
def verify_helper(helper_id):
    """
    Updates the is_verified status for a helper. 
    Status: 1 = Verified (Accept), -1 = Rejected (Reject)
    """
    data = request.json
    status = data.get('status') # Expects 'accept' or 'reject'
    
    if status == 'accept':
        new_status_value = 1
        log_action_text = 'HELPER_VERIFIED_ACCEPTED'
    elif status == 'reject':
        new_status_value = -1
        log_action_text = 'HELPER_VERIFIED_REJECTED'
    else:
        return jsonify({"error": "Invalid verification status action."}), 400
        
    db = get_db()
    try:
        # Use a cursor to execute and check rowcount
        cursor = db.cursor()
        cursor.execute("UPDATE profiles SET is_verified = ? WHERE id = ? AND role = 'helper'", (new_status_value, helper_id))
        
        # Check if any row was updated (FIX for 'sqlite3.Connection' object has no attribute 'rowcount')
        if cursor.rowcount == 0:
            return jsonify({"error": "Helper not found or not a pending helper role."}), 404
        
        db.commit()
        log_action('ADMIN', log_action_text, f"Helper {helper_id} was {status}ed.")
        return jsonify({"message": f"Helper {helper_id} {status}ed successfully."}), 200
    except Exception as e:
        app.logger.error(f"Error verifying helper: {e}")
        return jsonify({"error": "Database error during verification."}), 500


# --- Data Endpoints (Filtered for Verified Helpers) ---

@app.route('/api/helpers', methods=['GET'])
def get_helpers():
    db = get_db()
    city = request.args.get('city', '').strip()
    skill = request.args.get('skill', '').strip()
    
    # Filtered: only show verified helpers (is_verified = 1)
    query_parts = ["SELECT * FROM profiles WHERE role = 'helper' AND is_verified = 1"]
    params = []
    
    if city:
        query_parts.append(" AND city LIKE ?")
        params.append(f'%{city}%')
    
    if skill:
        query_parts.append(" AND skills LIKE ?")
        params.append(f'%{skill}%')
        
    query_parts.append(" ORDER BY rating DESC, reviews_count DESC")
    final_query = " ".join(query_parts)
    
    try:
        cur = db.execute(final_query, params)
        helpers_list = [dict(row) for row in cur.fetchall()]
        return jsonify(helpers_list)

    except Exception as e:
        app.logger.error(f"Error fetching helpers: {e}")
        return jsonify({"error": "Could not retrieve helper data."}), 500

@app.route('/api/profile/<string:profile_id>', methods=['GET'])
def get_profile(profile_id):
    db = get_db()
    profile = db.execute('SELECT * FROM profiles WHERE id = ?', (profile_id,)).fetchone()
    
    if not profile:
        return jsonify({"error": "Profile not found"}), 404
        
    profile_dict = dict(profile)
    
    if profile_dict['role'] == 'helper':
        avail_cur = db.execute('SELECT days, start_time, end_time FROM availabilities WHERE helper_id = ?', (profile_id,))
        profile_dict['availabilities'] = [dict(row) for row in avail_cur.fetchall()]
        
        review_cur = db.execute('SELECT r.rating, r.comment, r.created_at, p.full_name AS reviewer_name FROM reviews r JOIN profiles p ON r.reviewer_id = p.id WHERE r.reviewee_id = ? ORDER BY r.created_at DESC', (profile_id,))
        profile_dict['reviews'] = [dict(row) for row in review_cur.fetchall()]
    
    return jsonify(profile_dict)

@app.route('/api/jobs', methods=['POST'])
def create_job():
    data = request.json
    required_fields = ['client_id', 'helper_id', 'scheduled_date', 'scheduled_start', 'scheduled_end', 'details']
    
    if not all(field in data for field in required_fields):
        return jsonify({"error": "Missing required job details."}), 400
        
    db = get_db()
    try:
        job_id = str(uuid.uuid4())
        hourly_rate = data.get('agreed_hourly_rate', 200.00)
        # Simple duration calculation assumes same day
        time_format = '%H:%M'
        start_time = datetime.strptime(data['scheduled_start'], time_format)
        end_time = datetime.strptime(data['scheduled_end'], time_format)

        # Handle crossing midnight if needed, but for simplicity we assume same day booking
        if end_time <= start_time:
            return jsonify({"error": "Scheduled end time must be after start time on the same day."}), 400

        total_seconds = (end_time - start_time).seconds
        total_hours = total_seconds / 3600
        total_amount = hourly_rate * total_hours

        db.execute("""
            INSERT INTO jobs (id, client_id, helper_id, scheduled_date, scheduled_start, scheduled_end, 
                            agreed_hourly_rate, total_amount, status, details, address, special_instructions)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            job_id, data['client_id'], data['helper_id'], data['scheduled_date'], 
            data['scheduled_start'], data['scheduled_end'], hourly_rate, total_amount, 
            'requested', data['details'], data.get('address'), data.get('special_instructions')
        ))
        db.commit()
        
        log_action(data['client_id'], 'JOB_REQUESTED', f"Client {data['client_id']} requested job {job_id} with Helper {data['helper_id']}")
        
        return jsonify({
            "message": "Job request submitted successfully! Pending helper acceptance.", 
            "job_id": job_id
        }), 201
    except Exception as e:
        app.logger.error(f"Job creation failed: {e}")
        return jsonify({"error": "Database error during job creation."}), 500

@app.route('/api/jobs/helper/<string:helper_id>', methods=['GET'])
def get_helper_jobs(helper_id):
    db = get_db()
    try:
        query = """
            SELECT 
                j.id, j.scheduled_date, j.scheduled_start, j.scheduled_end, j.details, j.status,
                j.agreed_hourly_rate, j.total_amount, j.address, j.special_instructions, j.created_at,
                p.full_name AS client_name, p.city, p.phone, p.email AS client_email
            FROM jobs j
            JOIN profiles p ON j.client_id = p.id
            WHERE j.helper_id = ?
            ORDER BY j.created_at DESC, 
                CASE j.status 
                    WHEN 'requested' THEN 1
                    WHEN 'accepted' THEN 2
                    WHEN 'done_by_client' THEN 3
                    WHEN 'completed' THEN 4
                    ELSE 5
                END, j.created_at DESC
        """
        cur = db.execute(query, (helper_id,))
        jobs_list = [dict(row) for row in cur.fetchall()]
        return jsonify(jobs_list)
    except Exception as e:
        app.logger.error(f"Error fetching helper jobs: {e}")
        return jsonify({"error": "Could not retrieve jobs."}), 500

@app.route('/api/jobs/client/<string:client_id>', methods=['GET'])
def get_client_jobs(client_id):
    db = get_db()
    try:
        query = """
            SELECT 
                j.id, j.scheduled_date, j.scheduled_start, j.scheduled_end, j.details, j.status,
                j.agreed_hourly_rate, j.total_amount, j.address, j.special_instructions, j.created_at,
                p.full_name AS helper_name, p.city, p.phone, p.email AS helper_email, p.skills
            FROM jobs j
            JOIN profiles p ON j.helper_id = p.id
            WHERE j.client_id = ?
            ORDER BY j.created_at DESC, 
                CASE j.status 
                    WHEN 'requested' THEN 1
                    WHEN 'accepted' THEN 2
                    WHEN 'done_by_client' THEN 3
                    WHEN 'completed' THEN 4
                    ELSE 5
                END, j.created_at DESC
        """
        cur = db.execute(query, (client_id,))
        jobs_list = [dict(row) for row in cur.fetchall()]
        return jsonify(jobs_list)
    except Exception as e:
        app.logger.error(f"Error fetching client jobs: {e}")
        return jsonify({"error": "Could not retrieve jobs."}), 500

@app.route('/api/jobs/<string:job_id>/status', methods=['PUT'])
def update_job_status(job_id):
    """Updates the status of a specific job."""
    data = request.json
    new_status = data.get('status')
    
    valid_statuses = ['accepted', 'rejected', 'completed', 'cancelled', 'done_by_client']
    if new_status not in valid_statuses:
        return jsonify({"error": "Invalid status value."}), 400
        
    db = get_db()
    try:
        # Manual Logging for key status changes 
        if new_status in ['cancelled', 'rejected', 'done_by_client', 'completed']:
            job = db.execute("SELECT client_id FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if job:
                log_action(job['client_id'], 'JOB_STATUS_UPDATE', f"Job ID: {job_id} Status changed to {new_status}")
            
        db.execute("UPDATE jobs SET status = ? WHERE id = ?", (new_status, job_id))
        db.commit()
        return jsonify({"message": f"Job {job_id} status updated to {new_status}"}), 200
    except Exception as e:
        app.logger.error(f"Error updating job status: {e}")
        return jsonify({"error": "Database error during status update."}), 500

@app.route('/api/logs', methods=['GET'])
def get_logs():
    """Fetches the 20 most recent log entries."""
    db = get_db()
    try:
        cur = db.execute('SELECT * FROM user_logs ORDER BY timestamp DESC LIMIT 20')
        logs = [dict(row) for row in cur.fetchall()]
        return jsonify(logs)
    except Exception as e:
        app.logger.error(f"Error fetching logs: {e}")
        return jsonify({"error": "Could not retrieve logs."}), 500


# --- Initialization and Run ---
if __name__ == '__main__':
    init_db()
    app.run(host='0.0.0.0', port=5000, debug=True)