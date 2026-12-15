-- Development bootstrap: two active administrators so second-person approvals can be exercised.
-- Role assignment triggers are bypassed only for these seed rows.
SET session_replication_role = replica;

INSERT INTO lb.staff_users (id, full_name, email, mobile_e164, status, activated_at) VALUES
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1', 'LeakeyBid Admin', 'admin@leakeybid.test', '+254700000001', 'active', now()),
  ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa2', 'LeakeyBid Admin Two', 'admin2@leakeybid.test', '+254700000002', 'active', now())
ON CONFLICT (email) DO NOTHING;

INSERT INTO lb.staff_roles (id, staff_id, role_id, reason, granted_by, granted_at)
SELECT gen_random_uuid(), s.id, 5, 'bootstrap', s.id, now()
  FROM lb.staff_users s
 WHERE s.email IN ('admin@leakeybid.test', 'admin2@leakeybid.test')
   AND NOT EXISTS (SELECT 1 FROM lb.staff_roles sr WHERE sr.staff_id = s.id AND sr.role_id = 5);

RESET session_replication_role;
