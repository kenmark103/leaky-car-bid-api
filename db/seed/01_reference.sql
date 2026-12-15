-- Additional reference data beyond what LeakeyBid_schema.sql seeds itself.
-- Seed rows are loaded by the owner with triggers bypassed (same as 02_bootstrap.sql).
SET session_replication_role = replica;

INSERT INTO lb.roles (id, code, name, description) VALUES
  (6, 'listing_clerk', 'Listing clerk', 'Creates and prepares listings, media and imports'),
  (7, 'gate_officer', 'Gate officer', 'Checks gate passes at the yard gate'),
  (8, 'supervisor', 'Supervisor', 'Reviews listings and approves exceptions'),
  (9, 'auditor', 'Auditor', 'Reads and verifies the audit trail')
ON CONFLICT DO NOTHING;

INSERT INTO lb.permissions (id, code, description, needs_second_approver) VALUES
  (20, 'staff.manage', 'Invite, list, assign roles and deactivate staff', false),
  (21, 'bidders.manage', 'Suspend, correct and close bidder accounts', false),
  (22, 'listings.create', 'Create and edit draft listings', false),
  (23, 'listings.review', 'Review submitted listings', false),
  (24, 'listings.publish', 'Publish reviewed listings', false),
  (25, 'listings.manage', 'Withdraw listings and manage reserve changes', false),
  (26, 'catalogue.manage', 'Manage makes, models and vehicles', false),
  (27, 'imports.manage', 'Upload and commit listing imports', false),
  (28, 'media.manage', 'Manage listing media, documents and condition items', false),
  (29, 'consignors.manage', 'Manage consignors and their terms', false),
  (30, 'auctions.manage', 'Create and run auctions', false),
  (31, 'lots.manage', 'Manage auction lots and reserve decisions', false),
  (32, 'bidding.control', 'Pause, resume and control live auctions', false),
  (33, 'deposits.view', 'View bidder deposits', false),
  (34, 'payments.view', 'View payments and reconciliation', false),
  (35, 'payments.confirm', 'Match and confirm bank transfers', false),
  (36, 'sales.view', 'View sales', false),
  (37, 'refunds.manage', 'Create and process refunds and forfeitures', false),
  (38, 'gate.issue', 'Issue, reissue and cancel gate passes', false),
  (39, 'gate.scan', 'Check gate passes at the gate', false),
  (40, 'yard.manage', 'Manage yards, hours, rules and closures', false),
  (41, 'bookings.manage', 'List, create and cancel viewing bookings', false),
  (42, 'settings.manage', 'Manage money-rule settings versions', false),
  (43, 'content.manage', 'Manage terms versions and FAQs', false),
  (44, 'statements.manage', 'Prepare and send consignor statements and payouts', false),
  (45, 'reports.view', 'View reports and exports', false),
  (46, 'audit.view', 'Read and verify the audit log', false),
  (47, 'notifications.manage', 'Manage notification templates', false),
  (48, 'approvals.request', 'Create approval requests', false),
  (49, 'approvals.view', 'View approval requests', false),
  (50, 'ops.run', 'Run scheduled operations manually', false),
  (51, 'data.requests.manage', 'Handle bidder data requests', false),
  (52, 'yard.media', 'Capture listing photos in the yard', false),
  (53, 'bidder.view', 'View bidder records', false)
ON CONFLICT DO NOTHING;

INSERT INTO lb.role_permissions (role_id, permission_id, granted_at) VALUES
  -- yard_clerk
  (1, 39, now()), (1, 41, now()), (1, 48, now()), (1, 49, now()), (1, 52, now()),
  -- auction_manager
  (2, 22, now()), (2, 23, now()), (2, 24, now()), (2, 25, now()), (2, 26, now()), (2, 27, now()),
  (2, 28, now()), (2, 29, now()), (2, 30, now()), (2, 31, now()), (2, 32, now()), (2, 40, now()),
  (2, 41, now()), (2, 45, now()), (2, 48, now()), (2, 49, now()), (2, 53, now()),
  -- finance
  (3, 21, now()), (3, 29, now()), (3, 33, now()), (3, 34, now()), (3, 35, now()), (3, 36, now()),
  (3, 37, now()), (3, 38, now()), (3, 42, now()), (3, 44, now()), (3, 45, now()), (3, 48, now()),
  (3, 49, now()), (3, 53, now()),
  -- legal
  (4, 43, now()), (4, 48, now()), (4, 49, now()),
  -- admin (everything new except auction creation and audit reading)
  (5, 20, now()), (5, 21, now()), (5, 22, now()), (5, 23, now()), (5, 24, now()), (5, 25, now()),
  (5, 26, now()), (5, 27, now()), (5, 28, now()), (5, 29, now()), (5, 31, now()), (5, 32, now()),
  (5, 33, now()), (5, 34, now()), (5, 35, now()), (5, 36, now()), (5, 37, now()), (5, 38, now()),
  (5, 40, now()), (5, 41, now()), (5, 42, now()), (5, 43, now()), (5, 44, now()), (5, 45, now()),
  (5, 47, now()), (5, 48, now()), (5, 49, now()), (5, 50, now()), (5, 51, now()), (5, 53, now()),
  -- listing_clerk
  (6, 22, now()), (6, 27, now()), (6, 28, now()), (6, 48, now()), (6, 49, now()),
  -- gate_officer
  (7, 39, now()), (7, 48, now()), (7, 49, now()),
  -- supervisor
  (8, 1, now()), (8, 7, now()), (8, 11, now()), (8, 12, now()), (8, 13, now()),
  (8, 23, now()), (8, 24, now()), (8, 45, now()), (8, 48, now()), (8, 49, now()),
  -- auditor
  (9, 46, now())
ON CONFLICT DO NOTHING;

INSERT INTO lb.settings_versions
  (id, version_no, status, effective_from, lots_per_deposit, mpesa_limit, premium_rate, vat_rate,
   first_payment_pct, first_payment_hours, balance_days, reminder_offsets_h, bank_deposit_lead_days, bidder_retention_years)
VALUES
  ('11111111-1111-1111-1111-111111111111', 1, 'in_force', CURRENT_DATE, 3, 150000.00, 10.00, 16.00,
   25.00, 24, 7, ARRAY[24, 6, 1], 2, 7)
ON CONFLICT DO NOTHING;

INSERT INTO lb.deposit_tiers (id, settings_version_id, tier_no, valuation_max, deposit_amount, methods) VALUES
  ('22222222-2222-2222-2222-222222222221', '11111111-1111-1111-1111-111111111111', 1, 500000.00, 25000.00, ARRAY['mpesa', 'bank']),
  ('22222222-2222-2222-2222-222222222222', '11111111-1111-1111-1111-111111111111', 2, 1500000.00, 50000.00, ARRAY['mpesa', 'bank']),
  ('22222222-2222-2222-2222-222222222223', '11111111-1111-1111-1111-111111111111', 3, NULL, 100000.00, ARRAY['mpesa', 'bank'])
ON CONFLICT DO NOTHING;

INSERT INTO lb.increment_bands (id, settings_version_id, from_amount, to_amount, increment) VALUES
  ('44444444-4444-4444-4444-444444444441', '11111111-1111-1111-1111-111111111111', 0.00, 100000.00, 1000.00),
  ('44444444-4444-4444-4444-444444444442', '11111111-1111-1111-1111-111111111111', 100000.00, 500000.00, 5000.00),
  ('44444444-4444-4444-4444-444444444443', '11111111-1111-1111-1111-111111111111', 500000.00, NULL, 10000.00)
ON CONFLICT DO NOTHING;

INSERT INTO lb.terms_versions
  (id, version_no, status, body_md, summary_for_bidders, effective_from, must_accept_before_bid, published_at)
VALUES
  ('33333333-3333-3333-3333-333333333331', 1, 'published',
   '# LeakeyBid terms of sale\n\nBids are binding. The buyer pays a 25% deposit within 24 hours and the balance within 7 days. Vehicle release requires full payment and a valid gate pass.',
   'Bids are binding; 25% in 24h, balance in 7 days.', DATE '2025-01-01', true, now())
ON CONFLICT DO NOTHING;

INSERT INTO lb.shot_types (code, label, required, sort_order, body_types) VALUES
  ('front_3_4', 'Front three-quarter', true, 1, NULL),
  ('rear_3_4', 'Rear three-quarter', true, 2, NULL),
  ('left_side', 'Left side', true, 3, NULL),
  ('right_side', 'Right side', true, 4, NULL),
  ('interior_dashboard', 'Interior / dashboard', true, 5, NULL),
  ('engine_bay', 'Engine bay', true, 6, NULL),
  ('vin_plate', 'VIN / chassis plate', true, 7, NULL),
  ('odometer', 'Odometer', false, 8, NULL),
  ('damage_closeup', 'Damage close-up', false, 9, NULL),
  ('boot', 'Boot / luggage', false, 10, NULL)
ON CONFLICT (code) DO NOTHING;

INSERT INTO lb.notification_templates (code, channel, subject, body) VALUES
  ('outbid', 'sms', NULL, 'You have been outbid on lot {{lot_number}}. Current bid KES {{amount}}.'),
  ('outbid_in_app', 'in_app', 'You were outbid', 'You have been outbid on lot {{lot_number}}. Current bid KES {{amount}}.'),
  ('won', 'sms', NULL, 'You won lot {{lot_number}} for KES {{amount}}. Pay 25% within 24 hours.'),
  ('won_in_app', 'in_app', 'You won a lot', 'You won lot {{lot_number}} for KES {{amount}}.'),
  ('payment_cleared', 'sms', NULL, 'Your payment of KES {{amount}} has cleared.'),
  ('payment_cleared_in_app', 'in_app', 'Payment cleared', 'Your payment of KES {{amount}} has cleared.'),
  ('refund_sent', 'sms', NULL, 'Your refund of KES {{amount}} has been sent.'),
  ('refund_sent_in_app', 'in_app', 'Refund sent', 'Your refund of KES {{amount}} has been sent.'),
  ('viewing_reminder', 'sms', NULL, 'Reminder: your yard viewing starts at {{starts_at}}.'),
  ('viewing_reminder_in_app', 'in_app', 'Viewing reminder', 'Your yard viewing starts at {{starts_at}}.')
ON CONFLICT (code) DO NOTHING;

RESET session_replication_role;
