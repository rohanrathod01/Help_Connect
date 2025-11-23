-- HelpConnect Database Schema (SQLite) - Version 10 (Added document_url)
-- Includes 3NF structure and a single trigger for rating update.

-- --------------------------------------------------------
-- 1. Table: profiles
-- --------------------------------------------------------
DROP TABLE IF EXISTS profiles;
CREATE TABLE profiles (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL, 
    role TEXT NOT NULL, -- 'client', 'helper', or 'admin'
    full_name TEXT NOT NULL,
    phone TEXT,
    city TEXT NOT NULL,
    state TEXT,
    description TEXT,
    skills TEXT,
    hourly_rate REAL,
    rating REAL DEFAULT 0.0,
    reviews_count INTEGER DEFAULT 0,
    member_since INTEGER,
    avatar_url TEXT,
    is_verified INTEGER DEFAULT 0, -- 0 for pending, 1 for verified, -1 for rejected
    document_url TEXT, -- NEW FIELD: Link to verification document (mocked)
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- --------------------------------------------------------
-- 2. Table: availabilities
-- --------------------------------------------------------
DROP TABLE IF EXISTS availabilities;
CREATE TABLE availabilities (
    id TEXT PRIMARY KEY,
    helper_id TEXT NOT NULL,
    days TEXT NOT NULL,
    start_time TEXT NOT NULL,
    end_time TEXT NOT NULL,
    note TEXT,
    FOREIGN KEY (helper_id) REFERENCES profiles(id)
);

-- --------------------------------------------------------
-- 3. Table: jobs
-- --------------------------------------------------------
DROP TABLE IF EXISTS jobs;
CREATE TABLE jobs (
    id TEXT PRIMARY KEY,
    client_id TEXT NOT NULL,
    helper_id TEXT NOT NULL,
    scheduled_date TEXT NOT NULL,
    scheduled_start TEXT NOT NULL,
    scheduled_end TEXT NOT NULL,
    agreed_hourly_rate REAL,
    total_amount REAL,
    status TEXT NOT NULL, -- 'requested', 'accepted', 'completed', 'cancelled', 'rejected', 'done_by_client'
    details TEXT,
    address TEXT,
    special_instructions TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (client_id) REFERENCES profiles(id),
    FOREIGN KEY (helper_id) REFERENCES profiles(id)
);

-- --------------------------------------------------------
-- 4. Table: reviews
-- --------------------------------------------------------
DROP TABLE IF EXISTS reviews;
CREATE TABLE reviews (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL,
    reviewee_id TEXT NOT NULL,
    rating INTEGER NOT NULL,
    comment TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (job_id) REFERENCES jobs(id),
    FOREIGN KEY (reviewer_id) REFERENCES profiles(id),
    FOREIGN KEY (reviewee_id) REFERENCES profiles(id)
);

-- --------------------------------------------------------
-- 5. Table: user_logs
-- --------------------------------------------------------
DROP TABLE IF EXISTS user_logs;
CREATE TABLE user_logs (
    log_id TEXT PRIMARY KEY,
    user_id TEXT,
    action TEXT NOT NULL, -- e.g., 'LOGIN_SUCCESS', 'JOB_CANCELLED', 'HELPER_VERIFIED'
    details TEXT,
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- --------------------------------------------------------
-- TRIGGER IMPLEMENTATION (Only keeping the Rating Update)
-- --------------------------------------------------------

-- Trigger 1: Data Integrity (Update Helper's Rating - AFTER INSERT)
CREATE TRIGGER update_helper_rating_after_insert
AFTER INSERT ON reviews
FOR EACH ROW
BEGIN
    -- Recalculate the average rating and count for the helper (reviewee)
    UPDATE profiles
    SET 
        rating = (
            SELECT AVG(rating) 
            FROM reviews 
            WHERE reviewee_id = NEW.reviewee_id
        ),
        reviews_count = (
            SELECT COUNT(id)
            FROM reviews
            WHERE reviewee_id = NEW.reviewee_id
        )
    WHERE id = NEW.reviewee_id;
END;


-- --------------------------------------------------------
-- Sample Data Insertion 
-- --------------------------------------------------------
-- Using a mock document URL for helpers
INSERT INTO profiles (id, email, password_hash, role, full_name, city, state, description, skills, hourly_rate, rating, reviews_count, member_since, phone, is_verified, document_url) VALUES
('adm1', 'admin@helpconnect.com', 'mock_hash', 'admin', 'HelpConnect Admin', 'Mumbai', 'Maharashtra', 'System Administrator', 'Management', NULL, 0.0, 0, 2023, '+910000000000', 1, NULL), 
('h1', 'priya@example.com', 'mock_hash', 'helper', 'Priya Sharma', 'Mumbai', 'Maharashtra', 'Experienced...', 'Cleaning,Cooking,Childcare', 200.00, 4.8, 24, 2020, '+919876543210', 1, 'https://placehold.co/300x200/505050/ffffff?text=Priya+ID'),
('h2', 'seema@example.com', 'mock_hash', 'helper', 'Seema Patel', 'Mumbai', 'Maharashtra', 'Specialized...', 'Cooking,Cleaning', 250.00, 4.9, 31, 2019, '+919876543211', 1, 'https://placehold.co/300x200/505050/ffffff?text=Seema+ID'),
('h3', 'anita@example.com', 'mock_hash', 'helper', 'Anita Das', 'Pune', 'Maharashtra', 'Good with baby care...', 'Baby Care,Cleaning', 200.00, 4.7, 18, 2021, '+919876543212', 1, 'https://placehold.co/300x200/505050/ffffff?text=Anita+ID'),
('c1', 'client1@example.com', 'mock_hash', 'client', 'Swati Verma', 'Mumbai', 'Maharashtra', 'Software Engineer...', 'General', NULL, NULL, NULL, 2023, '+919876543213', 1, NULL),
('c2', 'client2@example.com', 'mock_hash', 'client', 'Rohan Mehra', 'Pune', 'Maharashtra', 'Need help...', 'General', NULL, NULL, NULL, 2024, '+919876543214', 1, NULL),
('h4', 'unverified@example.com', 'mock_hash', 'helper', 'Unverified Helper', 'Mumbai', 'Maharashtra', 'Waiting for verification', 'General', 150.00, 0.0, 0, 2025, '+917777777777', 0, 'https://placehold.co/300x200/FF0000/ffffff?text=PENDING+DOC'); -- Pending Helper

INSERT INTO availabilities (id, helper_id, days, start_time, end_time, note) VALUES
('a1', 'h1', 'Mon,Tue,Wed,Thu,Fri', '09:00', '17:00', 'Available on weekdays'),
('a2', 'h1', 'Sat', '10:00', '14:00', 'Weekend availability'),
('a3', 'h2', 'Mon,Tue,Wed,Thu,Fri', '10:00', '15:00', 'Morning to afternoon'),
('a4', 'h3', 'Mon,Wed,Fri,Sat', '08:00', '16:00', 'Flexible hours available');

INSERT INTO jobs (id, client_id, helper_id, scheduled_date, scheduled_start, scheduled_end, agreed_hourly_rate, total_amount, status, details, address, special_instructions) VALUES
('j1', 'c1', 'h1', '2025-10-28', '09:00', '12:00', 200.00, 600.00, 'completed', 'Standard house cleaning and kitchen maintenance.', 'A-101, Sunshine Apartments, Bandra West, Mumbai', 'Please bring your own cleaning supplies'),
('j2', 'c1', 'h2', '2025-11-05', '10:00', '13:00', 250.00, 750.00, 'accepted', 'Cooking for small family gathering - 4 people.', 'B-205, Green Valley, Andheri East, Mumbai', 'Vegetarian meals only please'),
('j3', 'c2', 'h3', '2025-11-10', '14:00', '17:00', 200.00, 600.00, 'requested', 'Baby sitting for 3-year old child.', 'C-304, Royal Homes, Kothrud, Pune', 'Child has peanut allergy');

INSERT INTO reviews (id, job_id, reviewer_id, reviewee_id, rating, comment) VALUES
('r1', 'j1', 'c1', 'h1', 5, 'Very polite and hardworking helper! Highly recommended. The house was spotless after her work.');

INSERT INTO user_logs (log_id, user_id, action, details) VALUES
(LOWER(HEX(RANDOMBLOB(16))), 'c1', 'DEMO_START', 'System initialized for DBS review. Logged one completed job and review.');


-- --------------------------------------------------------
-- Indexes (for performance)
-- --------------------------------------------------------
CREATE INDEX idx_profiles_city ON profiles (city);
CREATE INDEX idx_profiles_role ON profiles (role);
CREATE INDEX idx_profiles_email ON profiles (email);
CREATE INDEX idx_jobs_status ON jobs (status);
CREATE INDEX idx_jobs_helper_id ON jobs (helper_id);
CREATE INDEX idx_jobs_client_id ON jobs (client_id);