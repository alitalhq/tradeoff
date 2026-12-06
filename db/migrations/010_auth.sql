-- Server-side login sessions. Only the sha256 of the cookie token is stored, so a database leak
-- does not hand out live sessions. Logout deletes the row, which JWTs could not do.
CREATE TABLE user_session (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id     bigint      NOT NULL REFERENCES app_user (id) ON DELETE CASCADE,
    token_hash  bytea       NOT NULL UNIQUE CHECK (octet_length(token_hash) = 32),
    created_at  timestamptz NOT NULL DEFAULT now(),
    expires_at  timestamptz NOT NULL,
    CHECK (expires_at > created_at)
);

CREATE INDEX user_session_user_idx ON user_session (user_id);
