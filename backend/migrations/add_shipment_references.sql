-- Migration: Add shipment reference tracking fields
-- Purpose: Enable linking follow-up emails to existing shipments via HS codes, tracking numbers, etc.
-- Date: 2026-01-04

-- Add new reference tracking columns to shipment_sessions table
ALTER TABLE shipment_sessions 
ADD COLUMN IF NOT EXISTS hs_code VARCHAR(100),
ADD COLUMN IF NOT EXISTS tracking_number VARCHAR(100),
ADD COLUMN IF NOT EXISTS booking_number VARCHAR(100),
ADD COLUMN IF NOT EXISTS reference_number VARCHAR(100),
ADD COLUMN IF NOT EXISTS bill_of_lading VARCHAR(100);

-- Create indexes for fast lookups by reference numbers
CREATE INDEX IF NOT EXISTS idx_shipment_sessions_hs_code ON shipment_sessions(hs_code);
CREATE INDEX IF NOT EXISTS idx_shipment_sessions_tracking_number ON shipment_sessions(tracking_number);
CREATE INDEX IF NOT EXISTS idx_shipment_sessions_booking_number ON shipment_sessions(booking_number);
CREATE INDEX IF NOT EXISTS idx_shipment_sessions_reference_number ON shipment_sessions(reference_number);
CREATE INDEX IF NOT EXISTS idx_shipment_sessions_bill_of_lading ON shipment_sessions(bill_of_lading);

-- Note: No data migration needed as these are new optional fields
