-- ============================================================
-- AuraGlow Beauty Parlour — Supabase Multi-Device Sync Schema
-- Run this ONCE in Supabase -> SQL Editor -> New Query -> Run
-- Free Tier compatible | Syncs across iPhone + Android devices
-- ============================================================

CREATE TABLE IF NOT EXISTS parlour_kv (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS employees (
  sync_id TEXT PRIMARY KEY,
  emp_code TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL,
  phone TEXT DEFAULT '',
  role TEXT NOT NULL,
  pin TEXT NOT NULL,
  is_active INTEGER DEFAULT 1,
  permissions_json TEXT NOT NULL,
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS customers (
  sync_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  phone TEXT NOT NULL,
  email TEXT DEFAULT '',
  dob TEXT DEFAULT '',
  anniversary TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS services (
  sync_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  price DOUBLE PRECISION NOT NULL DEFAULT 0,
  duration_mins INTEGER NOT NULL DEFAULT 30,
  description TEXT DEFAULT '',
  is_active INTEGER DEFAULT 1,
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS visits (
  sync_id TEXT PRIMARY KEY,
  bill_no TEXT UNIQUE NOT NULL,
  customer_sync_id TEXT,
  customer_name TEXT NOT NULL,
  customer_phone TEXT DEFAULT '',
  status TEXT NOT NULL DEFAULT 'waiting',
  subtotal DOUBLE PRECISION NOT NULL DEFAULT 0,
  discount_type TEXT NOT NULL DEFAULT 'none',
  discount_value DOUBLE PRECISION NOT NULL DEFAULT 0,
  discount_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
  total_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
  payment_mode TEXT,
  cash_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
  upi_amount DOUBLE PRECISION NOT NULL DEFAULT 0,
  upi_ref TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  whatsapp_sent INTEGER DEFAULT 0,
  items_json TEXT NOT NULL DEFAULT '[]',
  created_by TEXT DEFAULT '',
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  completed_at TEXT,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inventory_items (
  sync_id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  sku TEXT DEFAULT '',
  category TEXT NOT NULL,
  unit TEXT NOT NULL DEFAULT 'pcs',
  current_stock DOUBLE PRECISION NOT NULL DEFAULT 0,
  min_stock DOUBLE PRECISION NOT NULL DEFAULT 5,
  cost_price DOUBLE PRECISION NOT NULL DEFAULT 0,
  supplier TEXT DEFAULT '',
  is_dummy INTEGER DEFAULT 0,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inventory_logs (
  sync_id TEXT PRIMARY KEY,
  item_sync_id TEXT NOT NULL,
  item_name TEXT NOT NULL,
  type TEXT NOT NULL,
  quantity DOUBLE PRECISION NOT NULL,
  previous_stock DOUBLE PRECISION NOT NULL,
  new_stock DOUBLE PRECISION NOT NULL,
  staff_name TEXT DEFAULT '',
  reason TEXT DEFAULT '',
  unit_cost DOUBLE PRECISION NOT NULL DEFAULT 0,
  created_by TEXT DEFAULT '',
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS expenses (
  sync_id TEXT PRIMARY KEY,
  date TEXT NOT NULL,
  title TEXT NOT NULL,
  category TEXT NOT NULL,
  amount DOUBLE PRECISION NOT NULL DEFAULT 0,
  payment_mode TEXT NOT NULL DEFAULT 'cash_galla',
  notes TEXT DEFAULT '',
  created_by TEXT DEFAULT '',
  is_dummy INTEGER DEFAULT 0,
  created_at TEXT NOT NULL,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS daily_cash_drawer (
  sync_id TEXT PRIMARY KEY,
  date TEXT UNIQUE NOT NULL,
  employee_name TEXT NOT NULL,
  opening_cash DOUBLE PRECISION NOT NULL DEFAULT 0,
  cash_sales_system DOUBLE PRECISION NOT NULL DEFAULT 0,
  cash_expenses_galla DOUBLE PRECISION NOT NULL DEFAULT 0,
  closing_cash_returned DOUBLE PRECISION,
  expected_cash DOUBLE PRECISION NOT NULL DEFAULT 0,
  difference DOUBLE PRECISION,
  status TEXT NOT NULL DEFAULT 'open',
  notes TEXT DEFAULT '',
  opened_at TEXT NOT NULL,
  closed_at TEXT,
  is_dummy INTEGER DEFAULT 0,
  updated_at TIMESTAMPTZ DEFAULT NOW(),
  deleted INTEGER DEFAULT 0
);

-- Disable RLS for direct private parlour project key usage (app enforces Staff ID + PIN + RBAC)
ALTER TABLE parlour_kv DISABLE ROW LEVEL SECURITY;
ALTER TABLE employees DISABLE ROW LEVEL SECURITY;
ALTER TABLE customers DISABLE ROW LEVEL SECURITY;
ALTER TABLE services DISABLE ROW LEVEL SECURITY;
ALTER TABLE visits DISABLE ROW LEVEL SECURITY;
ALTER TABLE inventory_items DISABLE ROW LEVEL SECURITY;
ALTER TABLE inventory_logs DISABLE ROW LEVEL SECURITY;
ALTER TABLE expenses DISABLE ROW LEVEL SECURITY;
ALTER TABLE daily_cash_drawer DISABLE ROW LEVEL SECURITY;
