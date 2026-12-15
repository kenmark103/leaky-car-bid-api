\set ON_ERROR_STOP on

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lb_app_login') THEN CREATE ROLE lb_app_login LOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lb_backoffice_login') THEN CREATE ROLE lb_backoffice_login LOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lb_worker_login') THEN CREATE ROLE lb_worker_login LOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lb_reporting_login') THEN CREATE ROLE lb_reporting_login LOGIN; END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'lb_auditor_login') THEN CREATE ROLE lb_auditor_login LOGIN; END IF;
END $$;

ALTER ROLE lb_app_login WITH LOGIN PASSWORD :'lb_app_password';
ALTER ROLE lb_backoffice_login WITH LOGIN PASSWORD :'lb_backoffice_password';
ALTER ROLE lb_worker_login WITH LOGIN PASSWORD :'lb_worker_password';
ALTER ROLE lb_reporting_login WITH LOGIN PASSWORD :'lb_reporting_password';
ALTER ROLE lb_auditor_login WITH LOGIN PASSWORD :'lb_auditor_password';

GRANT leakeybid_app TO lb_app_login;
GRANT leakeybid_backoffice TO lb_backoffice_login;
GRANT leakeybid_worker TO lb_worker_login;
GRANT leakeybid_reporting TO lb_reporting_login;
GRANT leakeybid_auditor TO lb_auditor_login;
