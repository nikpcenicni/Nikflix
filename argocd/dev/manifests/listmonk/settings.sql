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

-- Nikflix branding files (templates/, mounted next to this file).
\set tpl_campaign `cat /settings/campaign.html`
\set public_css `cat /settings/public.css`

BEGIN;

INSERT INTO settings (key, value) VALUES
    ('app.site_name', to_jsonb('Nikflix'::text)),
    -- Nikflix wordmark and favicon on the public pages (unsubscribe,
    -- preferences), served by authentik's public branding assets.
    ('app.logo_url', '"https://auth.nikflix.ca/static/dist/assets/nikflix/logo.svg"'),
    ('app.favicon_url', '"https://auth.nikflix.ca/static/dist/assets/nikflix/favicon.svg"'),
    ('appearance.public.custom_css', to_jsonb(:'public_css'::text)),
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

-- The "Nikflix" campaign template (templates/campaign.html): the same look
-- as the Nikflix account emails from authentik. It is the default for new
-- campaigns. Templates have no unique name, so update by name, then insert
-- if it is missing. Edits to this template in the UI are lost at restart;
-- other templates stay as they are.
UPDATE templates SET body = :'tpl_campaign', subject = '{{ .Campaign.Subject }}', updated_at = NOW()
    WHERE name = 'Nikflix' AND type = 'campaign';
INSERT INTO templates (name, type, subject, body)
    SELECT 'Nikflix', 'campaign', '{{ .Campaign.Subject }}', :'tpl_campaign'
    WHERE NOT EXISTS (SELECT 1 FROM templates WHERE name = 'Nikflix' AND type = 'campaign');
UPDATE templates SET is_default = false WHERE is_default AND NOT (name = 'Nikflix' AND type = 'campaign');
UPDATE templates SET is_default = true WHERE name = 'Nikflix' AND type = 'campaign';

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

-- No public lists: the public subscription page is off (above), and
-- listmonk's sample "Opt-in list" would still be listed at
-- /api/public/lists. Lists from the authentik sync are private.
UPDATE lists SET type = 'private' WHERE type = 'public';

COMMIT;
