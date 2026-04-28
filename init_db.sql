-- 1. Users Table
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. Document Registry (For fast "List all" queries)
CREATE TABLE IF NOT EXISTS user_documents (
    id SERIAL PRIMARY KEY,
    user_id INTEGER REFERENCES users(id),
    filename VARCHAR(255) NOT NULL,
    file_hash VARCHAR(64) NOT NULL,
    source_type VARCHAR(50) DEFAULT 'Unknown',
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 3. LangGraph Checkpoints (PostgresSaver will handle this table creation usually, 
-- but we ensure the DB is ready)
