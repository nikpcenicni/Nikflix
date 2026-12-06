-- listmonk settings that git owns. The apply-settings init container
-- (deployment.yaml) runs this against listmonk's database before every
-- start, after `listmonk --install --upgrade`. listmonk reads its settings
-- from the database at start, and database settings win over LISTMONK_* env
-- vars, so this is the only way to set them declaratively.
--
-- Every key below is overwritten at each start: a change made in the
-- listmonk UI (Settings) to one of these keys is lost at the next restart.
-- Change it here instead. Keys not listed here (templates, appearance,
-- bounce settings, ...) stay as edited in the UI.
--
-- The values come from psql variables (-v name=value), set from env vars
-- in the init container. :'name' inserts a value as a quoted SQL literal.
\set ON_ERROR_STOP on

BEGIN;

INSERT INTO settings (key, value) VALUES
    ('app.site_name', to_jsonb('Nikflix'::text)),
    -- Public name (through Nginx Proxy Manager): unsubscribe, preference and
    -- "view in browser" links in every email use it, and so does the OIDC
    -- callback (<root_url>/auth/oidc).
    ('app.root_url', to_jsonb(:'root_url'::text)),
    ('app.from_email', to_jsonb(:'from_email'::text)),
    -- Subscribers come only from authentik (sync.py): no public sign-up
    -- form and no public archive.
    ('app.enable_public_subscription_page', 'false'),
    ('app.enable_public_archive', 'false'),
    ('app.check_updates', 'false'),
    -- Send slowly. Fastmail limits how many messages an account may send;
    -- at most 2 workers x 2 messages a second, and at most 300 messages in
    -- any hour. Raise these only if the user count needs it.
    ('app.concurrency', '2'),
    ('app.message_rate', '2'),
    ('app.message_sliding_window', 'true'),
    ('app.message_sliding_window_duration', '"1h"'),
    ('app.message_sliding_window_rate', '300'),
    -- No open/click tracking: the emails are announcements to our own users.
    ('privacy.disable_tracking', 'true'),
    ('privacy.individual_tracking', 'false'),
    ('privacy.unsubscribe_header', 'true'),
    -- "Unsubscribe from all" blocklists the subscriber, and sync.py never
    -- changes a blocklisted subscriber. "Wipe my data" is off: it deletes
    -- the subscriber, and the next sync would add them again.
    ('privacy.allow_blocklist', 'true'),
    ('privacy.allow_wipe', 'false'),
    -- Admin login with authentik. Only Lab Admins pass the "listmonk"
    -- application's policy in authentik, and listmonk creates their
    -- account at first login as Super Admin (role 1).
    ('security.oidc', jsonb_build_object(
        'enabled', true,
        'provider_name', 'Nikflix',
        'provider_url', :'oidc_provider_url'::text,
        'client_id', :'oidc_client_id'::text,
        'client_secret', :'oidc_client_secret'::text,
        'auto_create_users', true,
        'default_user_role_id', 1,
        'default_list_role_id', NULL
    )),
    -- Fastmail, the same account and app password as authentik's email.
    ('smtp', jsonb_build_array(jsonb_build_object(
        'uuid', '4d1f1b0e-6a52-4c39-9d0c-6c1f0b7f2a10',
        'name', 'fastmail',
        'enabled', true,
        'host', 'smtp.fastmail.com',
        'port', 587,
        'tls_type', 'STARTTLS',
        'tls_skip_verify', false,
        'auth_protocol', 'login',
        'username', :'smtp_username'::text,
        'password', :'smtp_password'::text,
        'hello_hostname', '',
        'max_conns', 2,
        'idle_timeout', '15s',
        'wait_timeout', '5s',
        'max_msg_retries', 2,
        'msg_retry_delay', '10s',
        'email_headers', '[]'::jsonb,
        'from_addresses', '[]'::jsonb
    )))
ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = NOW();

-- API user for the authentik sync CronJob (sync.py). listmonk stores an API
-- token as its SHA-256 hex digest, so the token in the listmonk Secret is
-- set here. Super Admin role (1), because the sync creates and deletes
-- lists and subscribers.
INSERT INTO users (username, password_login, password, email, name, type, user_role_id, status)
VALUES (
    :'api_user',
    false,
    encode(sha256(convert_to(:'api_token', 'UTF8')), 'hex'),
    :'api_user' || '@api',
    'authentik sync',
    'api',
    1,
    'enabled'
)
ON CONFLICT (username) DO UPDATE SET
    password = EXCLUDED.password,
    type = 'api',
    status = 'enabled',
    updated_at = NOW();

COMMIT;
