// Re-export types from main types file and add additional utility types
export type { Email, EmailThread, EmailReply, ShipmentSessionCreate } from '../types';

// Additional types specific to email management
export interface CustomCategory {
  id: number;
  name: string;
  description: string;
  keywords: string[];
  color: string;
  active: boolean;
}

