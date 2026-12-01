-- Hak akses database untuk agent penyaring kredit
-- akun bersama tim kredit, juga dipakai untuk migrasi data
GRANT SELECT, INSERT, UPDATE, DELETE ON kredit.* TO svc_kredit_admin;
