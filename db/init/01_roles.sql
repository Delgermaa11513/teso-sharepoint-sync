-- Роли для PostgREST (read-API над витринами gold).
-- PostgREST логинится как authenticator, затем переключается на роль из JWT (claim "role").

-- authenticator: технический логин. Пароль ДОЛЖЕН совпадать с AUTHENTICATOR_PASSWORD в .env
create role authenticator noinherit login password 'teso_auth_dev_2026';

-- web_anon: анонимный доступ (без токена). Минимальные права.
create role web_anon nologin;
grant web_anon to authenticator;

-- app_user: аутентифицированный потребитель (агенты/BI/PowerApps).
create role app_user nologin;
grant app_user to authenticator;
