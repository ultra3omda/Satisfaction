export type Role = 'super_admin' | 'admin' | 'chef_dept';

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: Role;
  department_code: string | null;
  is_active: boolean;
  last_login: string | null;
  created_at: string;
}

export interface Client {
  id: string;
  name: string;
  name_normalized: string;
  account_manager: string | null;
  source_systems: string[];
  active: boolean;
  created_at: string;
}

export interface Contract {
  id: string;
  client_id: string;
  external_ref: string;
  contract_type: string;
  contract_type_norm: string;
  department_code: string | null;
  status: 'New' | 'In Progress' | 'To Renew' | 'Closed';
  start_date: string | null;
  expiration_date: string | null;
  source_system: 'BD_Client' | 'RUN_SERVICES';
  active: boolean;
}

export interface SurveyTemplate {
  id: string;
  code: string;
  label: string;
  description: string | null;
  language: 'fr' | 'en';
  department_code: string | null;
  google_form_id: string;
  google_form_url: string;
  token_entry_id: string;
  active: boolean;
  created_at: string;
}

export interface Decision {
  id: string;
  contract_id: string;
  template_id: string;
  frequency: 'oneshot' | 'yearly' | 'quarterly' | 'custom_rrule';
  next_send_at: string | null;
  status: 'pending' | 'active' | 'paused' | 'done' | 'unsendable';
  reason_code: string | null;
  last_send_at: string | null;
  created_at: string;
}

export interface Cycle {
  id: string;
  decision_id: string;
  cycle_label: string;
  started_at: string;
  closed_at: string | null;
  total_invited: number;
  total_opened: number;
  total_responded: number;
}

export interface CycleKPIs {
  total_invited: number;
  total_sent: number;
  total_opened: number;
  total_responded: number;
  open_rate: number;
  response_rate: number;
  avg_score: number | null;
}

export interface Invitation {
  id: string;
  cycle_id: string;
  contact_id: string;
  template_id: string;
  contract_id: string | null;
  status: 'queued' | 'sent' | 'opened' | 'responded' | 'expired' | 'bounced' | 'unsubscribed' | 'error';
  sent_at: string | null;
  opened_at: string | null;
  open_count: number;
  responded_at: string | null;
}

export interface IngestionRun {
  id: string;
  source_label: string;
  file_name: string;
  rows_total: number;
  rows_new: number;
  rows_updated: number;
  errors: string[];
  summary: Record<string, number>;
  started_at: string;
  finished_at: string | null;
}
