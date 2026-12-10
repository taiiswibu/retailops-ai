CREATE SCHEMA IF NOT EXISTS auth;
CREATE TABLE IF NOT EXISTS auth.users (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    username text NOT NULL UNIQUE CHECK (username ~ '^[a-z0-9][a-z0-9._-]{2,63}$'),
    display_name text NOT NULL CHECK (length(trim(display_name)) BETWEEN 1 AND 120),
    role text NOT NULL CHECK (role IN ('admin','manager')),
    password_salt bytea NOT NULL,
    password_hash bytea NOT NULL,
    password_scheme text NOT NULL DEFAULT 'scrypt-131072-8-1',
    active boolean NOT NULL DEFAULT true,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS auth.sessions (
    token_hash bytea PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES auth.users(id),
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS staff_sessions_user ON auth.sessions(user_id);
CREATE TABLE IF NOT EXISTS auth.rate_limits (
    bucket text PRIMARY KEY, window_start timestamptz NOT NULL, attempts integer NOT NULL
);
CREATE TABLE IF NOT EXISTS auth.audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    actor text NOT NULL, action text NOT NULL, subject_id uuid REFERENCES auth.users(id),
    created_at timestamptz NOT NULL DEFAULT now()
);
