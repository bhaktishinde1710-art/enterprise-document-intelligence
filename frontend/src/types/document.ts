export type DocumentStatus =
  | 'UPLOADED'
  | 'OCR_PROCESSING'
  | 'OCR_COMPLETED'
  | 'OCR_FAILED'
  | 'CLASSIFICATION_PROCESSING'
  | 'CLASSIFIED'
  | 'CLASSIFICATION_REVIEW_REQUIRED'
  | 'CLASSIFICATION_FAILED'
  | 'LAYOUT_PROCESSING'
  | 'LAYOUT_COMPLETED'
  | 'LAYOUT_FAILED'
  | 'EXTRACTION_PROCESSING'
  | 'EXTRACTION_COMPLETED'
  | 'EXTRACTION_FAILED'
  | 'PROCESSING'
  | 'PROCESSED'
  | 'REVIEW_REQUIRED'
  | 'APPROVED'
  | 'REJECTED'
  | 'FAILED';

export type DocumentType = 'invoice' | 'contract' | 'form' | 'unknown';

export interface ClassificationResponse {
  id?: number;
  document_id: number;
  predicted_class: 'INVOICE' | 'CONTRACT' | 'FORM' | 'UNKNOWN' | string;
  predicted_type: DocumentType;
  confidence: number;
  probabilities: Record<string, number>;
  model_name: string;
  model_version: string;
  status: 'CLASSIFIED' | 'REVIEW_REQUIRED' | 'FAILED' | string;
  is_overridden?: boolean;
  override_type?: string | null;
  inference_time_ms?: number | null;
  created_at?: string;
}

export interface DocumentItem {
  id: number;
  document_id: string;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  status: DocumentStatus;
  uploader_id?: number | null;
  ocr_page_count: number;
  ocr_confidence?: number | null;
  ocr_raw_text?: string | null;
  ocr_processing_time_ms?: number | null;
  processing_latency_ms?: number | null;
  created_at: string;
  updated_at?: string | null;
  classification?: ClassificationResponse | null;
  has_pii?: boolean;
  pii_detected_count?: number;
  pii_status?: string | null;
  redacted_file_path?: string | null;
  redaction_verified?: boolean;
}

export interface DocumentListResponse {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface OCRTextElement {
  text: string;
  confidence: number;
  bbox: number[];
  polygon?: number[][];
  page: number;
}

export interface OCRPageResult {
  page_number: number;
  width: number;
  height: number;
  elements: OCRTextElement[];
  page_text: string;
  average_confidence: number;
  processing_time_ms: number;
}

export interface OCRDocumentResult {
  document_id: string;
  status: string;
  full_text: string;
  page_count: number;
  average_confidence: number;
  processing_time_ms: number;
  ocr_engine: string;
  ocr_engine_version: string;
  pages: OCRPageResult[];
  elements_count: number;
  characters_count: number;
  pages_succeeded: number;
  pages_failed: number;
  error_message?: string | null;
  created_at: string;
}

export interface ExtractedFieldItem {
  id: number;
  document_id: number;
  field_name: string;
  field_value?: string | null;
  raw_value?: string | null;
  data_type: string;
  confidence: number;
  page_number: number;
  bounding_box?: string | null;
  is_corrected: boolean;
  corrected_value?: string | null;
  created_at: string;
}

export interface InvoiceDetailsItem {
  id: number;
  document_id: number;
  invoice_number?: string | null;
  vendor_name?: string | null;
  vendor_address?: string | null;
  customer_name?: string | null;
  invoice_date?: string | null;
  due_date?: string | null;
  subtotal?: number | null;
  tax_amount?: number | null;
  total_amount?: number | null;
  currency: string;
  payment_terms?: string | null;
  is_overdue: boolean;
  line_items: Array<{
    id: number;
    line_number: number;
    description: string;
    quantity: number;
    unit_price?: number | null;
    line_total?: number | null;
    tax_rate?: number | null;
  }>;
}

export interface ContractDetailsItem {
  id: number;
  document_id: number;
  contract_title?: string | null;
  parties?: string | null;
  effective_date?: string | null;
  expiration_date?: string | null;
  renewal_date?: string | null;
  notice_period_days?: number | null;
  payment_terms?: string | null;
  termination_terms?: string | null;
  governing_law?: string | null;
  contract_summary?: string | null;
  is_expired: boolean;
  clauses: Array<{
    id: number;
    clause_type: string;
    clause_text: string;
    confidence?: number | null;
    requires_human_attention: boolean;
    risk_level: string;
  }>;
}

export interface FormDetailsItem {
  id: number;
  document_id: number;
  form_name?: string | null;
  person_name?: string | null;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  field_count: number;
  missing_field_count: number;
  raw_form_data?: string | null;
  missing_fields?: string | null;
}

export interface ValidationResultItem {
  id?: number;
  rule_id: string;
  validation_type: string;
  field_name?: string | null;
  affected_fields: string[];
  status: 'PASS' | 'WARNING' | 'REVIEW_REQUIRED' | 'ERROR';
  severity: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL' | string;
  message: string;
  observed_value?: string | null;
  expected_value?: string | null;
  evidence?: string | null;
  rule_set_version: string;
  requires_review: boolean;
  created_at?: string;
}

export interface ValidationRun {
  run_id: string;
  document_id: string;
  document_type: string;
  overall_status: 'PASS' | 'WARNING' | 'REVIEW_REQUIRED' | 'ERROR';
  rule_set_version: string;
  total_rules: number;
  passed_rules: number;
  warning_rules: number;
  review_required_rules: number;
  error_rules: number;
  requires_review: boolean;
  results: ValidationResultItem[];
  created_at: string;
}

export interface ValidationHistoryResponse {
  document_id: string;
  total_runs: number;
  runs: ValidationRun[];
}

export interface NormalizedBBox {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  nx1: number;
  ny1: number;
  nx2: number;
  ny2: number;
  width: number;
  height: number;
  center_x: number;
  center_y: number;
  page_position: string;
}

export interface LayoutElement {
  id: string;
  page_number: number;
  element_type: string;
  detection_type: string;
  text: string;
  confidence: number;
  bbox: number[];
  normalized_bbox: NormalizedBBox;
  reading_order: number;
  parent_id?: string | null;
  metadata?: Record<string, any>;
}

export interface TableCell {
  row_index: number;
  col_index: number;
  text: string;
  bbox: number[];
  confidence: number;
}

export interface TableRow {
  row_index: number;
  cells: TableCell[];
  bbox: number[];
}

export interface TableRegion {
  id: string;
  page_number: number;
  bbox: number[];
  normalized_bbox: NormalizedBBox;
  rows_count: number;
  cols_count: number;
  headers: string[];
  rows: TableRow[];
  confidence: number;
  detection_type: string;
}

export interface KeyValuePair {
  id: string;
  page_number: number;
  key_text: string;
  value_text: string;
  key_bbox: number[];
  value_bbox: number[];
  combined_bbox: number[];
  confidence: number;
  direction: string;
  detection_type: string;
}

export interface DocumentZoning {
  document_type: string;
  zones: Record<string, string[]>;
  description: string;
}

export interface PageLayout {
  page_number: number;
  width: number;
  height: number;
  elements: LayoutElement[];
  reading_order_elements: LayoutElement[];
  tables: TableRegion[];
  key_values: KeyValuePair[];
  zoning?: DocumentZoning | null;
}

export interface DocumentLayoutResponse {
  document_id: string;
  status: string;
  page_count: number;
  total_elements: number;
  total_tables: number;
  total_key_values: number;
  reading_order_strategy: string;
  layout_approach: string;
  processing_time_ms: number;
  pages: PageLayout[];
  summary?: Record<string, any>;
  created_at: string;
}

export interface ExtractedField {
  id: number;
  document_id: number;
  field_name: string;
  field_value?: string | null;
  raw_value?: string | null;
  data_type: string;
  confidence: number;
  page_number: number;
  bounding_box?: string | null;
  is_corrected: boolean;
  corrected_value?: string | null;
  created_at: string;
}

export interface InvoiceLineItem {
  id: number;
  invoice_id: number;
  line_number: number;
  description: string;
  quantity: number;
  unit_price?: number | null;
  line_total?: number | null;
  tax_rate?: number | null;
  confidence?: number;
}

export interface InvoiceDetails {
  id: number;
  document_id: number;
  invoice_number?: string | null;
  vendor_name?: string | null;
  vendor_address?: string | null;
  customer_name?: string | null;
  customer_address?: string | null;
  invoice_date?: string | null;
  due_date?: string | null;
  subtotal?: number | null;
  tax_amount?: number | null;
  total_amount?: number | null;
  currency: string;
  payment_terms?: string | null;
  is_overdue: boolean;
  line_items: InvoiceLineItem[];
}

export interface InvoiceExtractionResponse {
  document_id: string;
  status: string;
  invoice_details?: InvoiceDetails | null;
  line_items: InvoiceLineItem[];
  extracted_fields: ExtractedField[];
  field_confidence: Record<string, number>;
  overall_confidence: number;
  requires_review: boolean;
  review_reasons: string[];
  extraction_latency_ms: number;
  created_at: string;
}

export interface ContractPartyItem {
  name: string;
  role?: string | null;
  raw_text?: string | null;
  confidence: number;
}

export interface ContractClause {
  id: number;
  contract_id: number;
  clause_type: string;
  clause_text: string;
  confidence: number;
  requires_human_attention: boolean;
  risk_level: string;
  page_number: number;
  bounding_box?: string | null;
  source_method: string;
}

export interface ContractDetails {
  id: number;
  document_id: number;
  contract_title?: string | null;
  contract_type?: string | null;
  contract_number?: string | null;
  parties?: Record<string, any>[] | null;
  effective_date?: string | null;
  expiration_date?: string | null;
  renewal_date?: string | null;
  notice_period?: string | null;
  notice_period_days?: number | null;
  governing_law?: string | null;
  jurisdiction?: string | null;
  contract_value?: number | null;
  currency: string;
  payment_terms?: string | null;
  payment_frequency?: string | null;
  termination_terms?: string | null;
  confidentiality_terms?: string | null;
  liability_terms?: string | null;
  indemnification_terms?: string | null;
  intellectual_property_terms?: string | null;
  data_protection_terms?: string | null;
  dispute_resolution_terms?: string | null;
  renewal_terms?: string | null;
  signature_status?: string | null;
  contract_summary?: string | null;
  is_expired: boolean;
  clauses: ContractClause[];
}

export interface ContractExtractionResponse {
  document_id: string;
  status: string;
  contract_details?: ContractDetails | null;
  clauses: ContractClause[];
  extracted_fields: ExtractedField[];
  parties_detail: ContractPartyItem[];
  field_confidence: Record<string, number>;
  overall_confidence: number;
  requires_review: boolean;
  review_reasons: string[];
  missing_fields: string[];
  extraction_warnings: string[];
  extraction_latency_ms: number;
  created_at: string;
}

export interface FormFieldItem {
  id?: number;
  field_label: string;
  field_value?: string | null;
  raw_value?: string | null;
  field_type: string;
  is_required: boolean;
  completion_status: string;
  confidence: number;
  page_number: number;
  bounding_box?: number[] | null;
  extraction_method: string;
}

export interface FormDetails {
  id: number;
  document_id: number;
  form_name?: string | null;
  form_type?: string | null;
  form_number?: string | null;
  organization_name?: string | null;
  form_date?: string | null;
  submission_deadline?: string | null;
  reference_number?: string | null;
  person_name?: string | null;
  email?: string | null;
  phone?: string | null;
  address?: string | null;
  department?: string | null;
  designation?: string | null;
  field_count: number;
  missing_field_count: number;
  completion_status: string;
  overall_confidence: number;
  dates?: string | null;
  raw_form_data?: string | null;
  missing_fields: string[];
  unreadable_fields: string[];
  unmapped_fields: string[];
  extraction_warnings: string[];
  fields: FormFieldItem[];
}

export interface FormExtractionResponse {
  document_id: string;
  status: string;
  form_details?: FormDetails | null;
  structured_fields: FormFieldItem[];
  extracted_fields: ExtractedField[];
  field_confidence: Record<string, number>;
  overall_confidence: number;
  completion_status: string;
  requires_review: boolean;
  review_reasons: string[];
  missing_fields: string[];
  unreadable_fields: string[];
  unmapped_fields: string[];
  extraction_warnings: string[];
  extraction_latency_ms: number;
  created_at: string;
}

export type PIIType =
  | 'NAME'
  | 'EMAIL'
  | 'PHONE'
  | 'ADDRESS'
  | 'ID_NUMBER'
  | 'FINANCIAL'
  | 'OTHER';

export type PIIStatus =
  | 'DETECTED'
  | 'UNCERTAIN'
  | 'REVIEWED'
  | 'CONFIRMED'
  | 'FALSE_POSITIVE';

export type PIIDetectionMethod =
  | 'PATTERN'
  | 'REGEX'
  | 'PROVENANCE'
  | 'LAYOUT'
  | 'HEURISTIC';

export interface PIIDetectionItem {
  id: number;
  document_id: number;
  pii_type: PIIType;
  original_text: string;
  redacted_text: string;
  mask_preview: string;
  confidence: number;
  status: PIIStatus;
  detection_method: PIIDetectionMethod;
  field_name?: string | null;
  page_number: number;
  bounding_box?: number[] | null;
  is_redacted: boolean;
  reviewed_by_id?: number | null;
  reviewed_at?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at?: string | null;
}

export interface PIIDetectionListResponse {
  document_id: string;
  has_pii: boolean;
  total_detections: number;
  by_type: Record<string, number>;
  items: PIIDetectionItem[];
}

export interface PIIRedactedResponse {
  document_id: string;
  redacted_filename: string;
  download_url: string;
  total_redactions: number;
  is_fully_redacted: boolean;
  warnings: string[];
  generated_at: string;
}

export interface PIISanitizedPreviewResponse {
  document_id: string;
  sanitized_text: string;
  total_redactions: number;
  by_type: Record<string, number>;
}
