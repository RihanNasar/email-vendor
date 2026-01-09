/**
 * Utility functions for freight forwarding/customs clearance job data transformation
 * Handles mapping between legacy ShipmentSession and new ClearanceJob terminology
 */

import type { ClearanceJob, ShipmentSession } from '../types';

/**
 * Maps legacy package fields to cargo fields
 */
export function mapLegacyToCargo(data: any): Partial<ClearanceJob> {
  const mapped: any = { ...data };
  
  // Map package fields to cargo fields
  if (data.package_description && !data.cargo_description) {
    mapped.cargo_description = data.package_description;
  }
  if (data.package_weight && !data.cargo_weight) {
    mapped.cargo_weight = data.package_weight;
  }
  if (data.package_dimensions && !data.cargo_dimensions) {
    mapped.cargo_dimensions = data.package_dimensions;
  }
  if (data.package_value && !data.cargo_value) {
    mapped.cargo_value = data.package_value;
  }
  
  // Map date fields
  if (data.pickup_date && !data.shipment_date) {
    mapped.shipment_date = data.pickup_date;
  }
  if (data.delivery_date && !data.estimated_arrival_date) {
    mapped.estimated_arrival_date = data.delivery_date;
  }
  
  return mapped;
}

/**
 * Maps cargo fields back to legacy package fields for components that expect old format
 */
export function mapCargoToLegacy(job: ClearanceJob): ShipmentSession {
  return {
    ...job,
    package_description: job.cargo_description,
    package_weight: job.cargo_weight,
    package_dimensions: job.cargo_dimensions,
    package_value: job.cargo_value,
    pickup_date: job.shipment_date,
    delivery_date: job.estimated_arrival_date,
  };
}

/**
 * Maps legacy status to new JobStatus
 */
export function mapLegacyStatus(status: string): string {
  const statusMap: Record<string, string> = {
    'incomplete': 'draft',
    'pending_info': 'documentation_pending',
    'complete': 'delivered',
    'pending': 'documentation_pending',
    'in_progress': 'in_transit',
    'completed': 'delivered',
    'assigned': 'submitted',
  };
  
  return statusMap[status] || status;
}

/**
 * Maps new JobStatus to legacy status for display
 */
export function mapNewToLegacyStatus(status: string): string {
  const statusMap: Record<string, string> = {
    'draft': 'incomplete',
    'documentation_pending': 'pending',
    'submitted': 'assigned',
    'in_transit': 'in_progress',
    'customs_processing': 'in_progress',
    'customs_hold': 'pending',
    'cleared': 'in_progress',
    'released': 'in_progress',
    'delivered': 'complete',
    'cancelled': 'cancelled',
  };
  
  return statusMap[status] || status;
}

/**
 * Get display-friendly status text for freight forwarding workflow
 */
export function getJobStatusDisplay(status: string): string {
  const displayMap: Record<string, string> = {
    'draft': 'Draft',
    'documentation_pending': 'Awaiting Documentation',
    'submitted': 'Submitted',
    'in_transit': 'In Transit',
    'customs_processing': 'Customs Processing',
    'customs_hold': 'Customs Hold',
    'cleared': 'Customs Cleared',
    'released': 'Released',
    'delivered': 'Delivered',
    'cancelled': 'Cancelled',
    // Legacy fallbacks
    'incomplete': 'Incomplete',
    'pending_info': 'Pending Info',
    'complete': 'Complete',
    'pending': 'Pending',
    'in_progress': 'In Progress',
    'completed': 'Completed',
  };
  
  return displayMap[status] || status.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
}

/**
 * Get status badge color based on job status
 */
export function getJobStatusColor(status: string): string {
  const colorMap: Record<string, string> = {
    'draft': 'gray',
    'documentation_pending': 'yellow',
    'submitted': 'blue',
    'in_transit': 'blue',
    'customs_processing': 'purple',
    'customs_hold': 'red',
    'cleared': 'green',
    'released': 'green',
    'delivered': 'green',
    'cancelled': 'red',
    // Legacy
    'incomplete': 'yellow',
    'pending_info': 'yellow',
    'complete': 'green',
    'pending': 'yellow',
    'in_progress': 'blue',
    'completed': 'green',
  };
  
  return colorMap[status] || 'gray';
}

/**
 * Get transport mode icon/emoji
 */
export function getTransportModeIcon(mode?: string): string {
  if (!mode) return '';
  
  const iconMap: Record<string, string> = {
    'Air': '',
    'Sea': '',
    'Road': '',
    'Rail': '',
    'Ocean': '',
  };
  
  return iconMap[mode] || '';
}

/**
 * Format incoterm with full name
 */
export function formatIncoterm(incoterm?: string): string {
  if (!incoterm) return '';
  
  const incotermMap: Record<string, string> = {
    'EXW': 'EXW (Ex Works)',
    'FOB': 'FOB (Free On Board)',
    'CIF': 'CIF (Cost, Insurance & Freight)',
    'DDP': 'DDP (Delivered Duty Paid)',
    'DDU': 'DDU (Delivered Duty Unpaid)',
    'DAP': 'DAP (Delivered At Place)',
    'FCA': 'FCA (Free Carrier)',
    'CPT': 'CPT (Carriage Paid To)',
    'CIP': 'CIP (Carriage and Insurance Paid)',
  };
  
  return incotermMap[incoterm.toUpperCase()] || incoterm;
}

/**
 * Check if job has all required fields for freight forwarding
 */
export function isJobComplete(job: ClearanceJob): boolean {
  const requiredFields = [
    'cargo_description',
    'sender_city',
    'sender_country',
    'recipient_city',
    'recipient_country',
  ];
  
  return requiredFields.every(field => {
    const value = (job as any)[field];
    return value && value.trim().length > 0;
  });
}

/**
 * Get missing required fields
 */
export function getMissingFields(job: ClearanceJob): string[] {
  const requiredFields = [
    { key: 'cargo_description', label: 'Cargo Description' },
    { key: 'sender_city', label: 'Origin City' },
    { key: 'sender_country', label: 'Origin Country' },
    { key: 'recipient_city', label: 'Destination City' },
    { key: 'recipient_country', label: 'Destination Country' },
  ];
  
  return requiredFields
    .filter(field => {
      const value = (job as any)[field.key];
      return !value || value.trim().length === 0;
    })
    .map(field => field.label);
}

/**
 * Format job route display (Origin → Destination)
 */
export function formatJobRoute(job: ClearanceJob): string {
  const origin = [job.sender_city, job.sender_country].filter(Boolean).join(', ');
  const destination = [job.recipient_city, job.recipient_country].filter(Boolean).join(', ');
  
  if (!origin && !destination) return 'Route not specified';
  if (!origin) return `→ ${destination}`;
  if (!destination) return `${origin} →`;
  
  return `${origin} → ${destination}`;
}
