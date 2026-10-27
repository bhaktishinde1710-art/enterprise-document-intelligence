export interface SearchRequest {
  q?: string;
  query?: string;
  document_type?: string;
  status?: string;
  review_status?: string;
  vendor_name?: string;
  counterparty?: string;
  person_name?: string;
  has_pii?: boolean;
  pii_status?: string;
  is_overdue?: boolean;
  is_expired?: boolean;
  min_amount?: number;
  max_amount?: number;
  currency?: string;
  min_confidence?: number;
  max_confidence?: number;
  created_from?: string;
  created_to?: string;
  date_from?: string;
  date_to?: string;
  due_date_from?: string;
  due_date_to?: string;
  expiration_from?: string;
  expiration_to?: string;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: 'asc' | 'desc';
}

export interface SearchResultItem {
  id: number;
  document_id: string;
  original_filename: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  status: string;
  document_type: string;
  confidence?: number | null;
  created_at: string;
  uploader_id?: number | null;
  has_pii: boolean;
  pii_status?: string | null;
  matched_fields: string[];
  snippet?: string | null;
  link_url: string;
  
  // Direct business fields
  vendor_name?: string | null;
  customer_name?: string | null;
  contract_title?: string | null;
  parties?: string | null;
  person_name?: string | null;
  organization_name?: string | null;
  amount?: number | null;
  currency?: string | null;
  business_date?: string | null;
  due_date?: string | null;
  expiration_date?: string | null;
  review_status?: string | null;

  domain_data: Record<string, any>;
}

export interface SearchResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: SearchResultItem[];
  query?: string | null;
  applied_filters: Record<string, any>;
  search_latency_ms: number;
}

export interface SearchFacetsResponse {
  total_documents: number;
  document_types: Record<string, number>;
  statuses: Record<string, number>;
  currencies: string[];
  min_amount?: number | null;
  max_amount?: number | null;
  amount_range?: {
    min?: number | null;
    max?: number | null;
  };
}
