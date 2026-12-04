"""Additive website commerce tables; existing school API tables stay compatible."""
SCHEMA = """
CREATE TABLE billing_orders (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES account_users(id),
 kind TEXT NOT NULL, plan TEXT, amount INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
 session_id TEXT UNIQUE, checkout_url TEXT, created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL
);
CREATE UNIQUE INDEX billing_open_membership ON billing_orders(user_id) WHERE kind='membership' AND state IN ('pending','open');
CREATE TABLE billing_customers (user_id TEXT PRIMARY KEY REFERENCES account_users(id), customer_id TEXT NOT NULL UNIQUE);
CREATE TABLE billing_subscriptions (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES account_users(id), plan TEXT NOT NULL,
 status TEXT NOT NULL, period_start INTEGER NOT NULL DEFAULT 0, period_end INTEGER NOT NULL DEFAULT 0,
 cancel_at_end INTEGER NOT NULL DEFAULT 0, updated_at INTEGER NOT NULL
);
CREATE TABLE billing_invoices (
 id TEXT PRIMARY KEY, subscription_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES account_users(id),
 plan TEXT NOT NULL, amount INTEGER NOT NULL, replies INTEGER NOT NULL,
 period_start INTEGER NOT NULL, period_end INTEGER NOT NULL, created_at INTEGER NOT NULL,
 UNIQUE(subscription_id,period_start,period_end)
);
CREATE TABLE billing_events (id TEXT PRIMARY KEY, kind TEXT NOT NULL, created_at INTEGER NOT NULL);
CREATE TABLE billing_mail (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES account_users(id), kind TEXT NOT NULL,
 context_json TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending', attempts INTEGER NOT NULL DEFAULT 0,
 next_attempt INTEGER NOT NULL DEFAULT 0, created_at INTEGER NOT NULL
);
CREATE TABLE promotional_memberships (
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES account_users(id), plan TEXT NOT NULL,
 starts_at INTEGER NOT NULL, months INTEGER NOT NULL, granted_months INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE giveaway_events (
 id TEXT PRIMARY KEY, title TEXT NOT NULL, starts_at INTEGER NOT NULL, ends_at INTEGER NOT NULL,
 enabled INTEGER NOT NULL DEFAULT 0, thanks_percent INTEGER NOT NULL DEFAULT 10,
 max_entries INTEGER NOT NULL DEFAULT 300, revision INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE giveaway_prizes (
 id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES giveaway_events(id), label TEXT NOT NULL,
 kind TEXT NOT NULL, value INTEGER NOT NULL DEFAULT 0, weight INTEGER NOT NULL,
 stock INTEGER, claimed INTEGER NOT NULL DEFAULT 0, position INTEGER NOT NULL,
 CHECK (stock IS NULL OR stock>=claimed), CHECK (claimed>=0), CHECK (weight>=0)
);
CREATE TABLE giveaway_entries (
 id TEXT PRIMARY KEY, event_id TEXT NOT NULL REFERENCES giveaway_events(id), user_id TEXT NOT NULL REFERENCES account_users(id),
 prize_id TEXT REFERENCES giveaway_prizes(id), claim_code TEXT UNIQUE, contact_email TEXT,
 created_at INTEGER NOT NULL, fulfilled_at INTEGER, fulfilled_by TEXT,
 UNIQUE(event_id,user_id)
);
"""

# Approved launch window: Dec 4, 2026 13:00 through Dec 5 00:00 Vancouver time.
from datetime import datetime
from zoneinfo import ZoneInfo
_start=int(datetime(2026,12,4,13,tzinfo=ZoneInfo('America/Vancouver')).timestamp())
_end=int(datetime(2026,12,5,0,tzinfo=ZoneInfo('America/Vancouver')).timestamp())
SCHEMA += f"""
INSERT INTO giveaway_events(id,title,starts_at,ends_at,enabled) VALUES ('launch-2026-12-04','A little luck. A lot to explore.',{_start},{_end},1);
INSERT INTO giveaway_prizes(id,event_id,label,kind,value,weight,stock,position) VALUES
('cash','launch-2026-12-04','CAD $20','cash',2000,5,1,0),
('six-months','launch-2026-12-04','6 months of Explore','membership',6,15,2,1),
('one-month','launch-2026-12-04','1 month of Explore','membership',1,50,10,2),
('candy','launch-2026-12-04','Something sweet','candy',1,350,100,3),
('hundred','launch-2026-12-04','100 AI replies','credits',100,150,NULL,4),
('thirty','launch-2026-12-04','30 AI replies','credits',30,330,NULL,5);
ALTER TABLE billing_mail ADD COLUMN payload_json TEXT;
"""

# Preserve old candy claims and frozen emails; only future spins use the replacement.
REPLY_PRIZE_SCHEMA = """
ALTER TABLE giveaway_prizes ADD COLUMN retired INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0,1));
INSERT INTO giveaway_prizes(id,event_id,label,kind,value,weight,stock,position)
SELECT 'ten',event_id,'10 AI replies','credits',10,weight,NULL,position
FROM giveaway_prizes WHERE id='candy';
UPDATE giveaway_prizes SET retired=1,weight=0 WHERE id='candy';
UPDATE giveaway_events SET revision=revision+1 WHERE id='launch-2026-12-04';
"""
