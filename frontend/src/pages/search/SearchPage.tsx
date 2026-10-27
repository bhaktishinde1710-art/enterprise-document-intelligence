import React, { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Filter,
  FileText,
  FileSpreadsheet,
  FileCheck,
  Calendar,
  DollarSign,
  ArrowUpDown,
  ExternalLink,
  RotateCcw,
  ShieldAlert,
  ChevronLeft,
  ChevronRight,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Building2,
  User,
  SlidersHorizontal,
  X,
  Loader2,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { EmptyState } from '../../components/common/EmptyState';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { searchDocuments, getSearchFacets } from '../../services/searchService';
import { SearchRequest, SearchResponse, SearchResultItem, SearchFacetsResponse } from '../../types/search';

export const SearchPage: React.FC = () => {
  const navigate = useNavigate();

  // Search parameters
  const [query, setQuery] = useState('');
  const [docType, setDocType] = useState('all');
  const [status, setStatus] = useState('all');
  const [reviewStatus, setReviewStatus] = useState('all');
  const [vendorName, setVendorName] = useState('');
  const [counterparty, setCounterparty] = useState('');
  const [currency, setCurrency] = useState('all');
  const [minAmount, setMinAmount] = useState('');
  const [maxAmount, setMaxAmount] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [hasPiiOnly, setHasPiiOnly] = useState(false);
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  // UI States
  const [isAdvancedOpen, setIsAdvancedOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [facetsLoading, setFacetsLoading] = useState(false);
  const [results, setResults] = useState<SearchResponse | null>(null);
  const [facets, setFacets] = useState<SearchFacetsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Fetch Facets
  const fetchFacets = useCallback(async () => {
    try {
      setFacetsLoading(true);
      const data = await getSearchFacets();
      setFacets(data);
    } catch (err: any) {
      console.error('Failed to load search facets:', err);
    } finally {
      setFacetsLoading(false);
    }
  }, []);

  // Execute Search
  const executeSearch = useCallback(
    async (currentPage = page) => {
      try {
        setLoading(true);
        setError(null);

        const params: SearchRequest = {
          q: query.trim() || undefined,
          page: currentPage,
          page_size: pageSize,
          sort_by: sortBy,
          sort_order: sortOrder,
        };

        if (docType !== 'all') params.document_type = docType;
        if (status !== 'all') params.status = status;
        if (reviewStatus !== 'all') params.review_status = reviewStatus;
        if (vendorName.trim()) params.vendor_name = vendorName.trim();
        if (counterparty.trim()) params.counterparty = counterparty.trim();
        if (currency !== 'all') params.currency = currency;
        if (minAmount && !isNaN(Number(minAmount))) params.min_amount = Number(minAmount);
        if (maxAmount && !isNaN(Number(maxAmount))) params.max_amount = Number(maxAmount);
        if (dateFrom) params.date_from = dateFrom;
        if (dateTo) params.date_to = dateTo;
        if (hasPiiOnly) params.has_pii = true;

        const data = await searchDocuments(params);
        setResults(data);
      } catch (err: any) {
        console.error('Search error:', err);
        setError(err.response?.data?.error?.message || err.message || 'Failed to execute search');
      } finally {
        setLoading(false);
      }
    },
    [
      query,
      docType,
      status,
      reviewStatus,
      vendorName,
      counterparty,
      currency,
      minAmount,
      maxAmount,
      dateFrom,
      dateTo,
      hasPiiOnly,
      sortBy,
      sortOrder,
      page,
      pageSize,
    ]
  );

  useEffect(() => {
    fetchFacets();
    executeSearch(1);
  }, []);

  const handleFormSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    executeSearch(1);
  };

  const handleResetFilters = () => {
    setQuery('');
    setDocType('all');
    setStatus('all');
    setReviewStatus('all');
    setVendorName('');
    setCounterparty('');
    setCurrency('all');
    setMinAmount('');
    setMaxAmount('');
    setDateFrom('');
    setDateTo('');
    setHasPiiOnly(false);
    setSortBy('created_at');
    setSortOrder('desc');
    setPage(1);
    // Execute reset search
    searchDocuments({ page: 1, page_size: pageSize, sort_by: 'created_at', sort_order: 'desc' })
      .then((data) => setResults(data))
      .catch((err) => console.error(err));
  };

  const toggleSortOrder = () => {
    const nextOrder = sortOrder === 'asc' ? 'desc' : 'asc';
    setSortOrder(nextOrder);
    setPage(1);
  };

  const handlePageChange = (newPage: number) => {
    if (!results || newPage < 1 || newPage > results.total_pages) return;
    setPage(newPage);
    executeSearch(newPage);
  };

  // Helper: document type icon & badge
  const renderDocTypeBadge = (type: string) => {
    const lower = (type || '').toLowerCase();
    switch (lower) {
      case 'invoice':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <FileSpreadsheet className="w-3.5 h-3.5" />
            Invoice
          </span>
        );
      case 'contract':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-semibold bg-indigo-50 text-indigo-700 border border-indigo-200">
            <FileText className="w-3.5 h-3.5" />
            Contract
          </span>
        );
      case 'form':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            <FileCheck className="w-3.5 h-3.5" />
            Form
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-semibold bg-slate-100 text-slate-700 border border-slate-200">
            <FileText className="w-3.5 h-3.5" />
            {type || 'Unknown'}
          </span>
        );
    }
  };

  const renderReviewStatusBadge = (revStatus?: string | null) => {
    if (!revStatus) return null;
    switch (revStatus.toUpperCase()) {
      case 'PENDING':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-100 text-amber-800">
            <Clock className="w-3 h-3" />
            Review Pending
          </span>
        );
      case 'IN_REVIEW':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-sky-100 text-sky-800">
            <AlertTriangle className="w-3 h-3" />
            In Review
          </span>
        );
      case 'APPROVED':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800">
            <CheckCircle2 className="w-3 h-3" />
            Approved
          </span>
        );
      case 'REJECTED':
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-rose-100 text-rose-800">
            <AlertTriangle className="w-3 h-3" />
            Rejected
          </span>
        );
      default:
        return null;
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 tracking-tight">Enterprise Document Search</h1>
          <p className="text-sm text-slate-500 mt-1">
            Database-backed multi-modal full-text search across invoices, contracts, forms, OCR text, and review queues.
          </p>
        </div>

        {/* Facet quick stats */}
        {facets && (
          <div className="flex items-center gap-2 flex-wrap text-xs">
            <span className="px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 font-medium">
              Total Docs: <strong className="text-slate-900">{facets.total_documents}</strong>
            </span>
            {facets.document_types?.invoice !== undefined && (
              <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                Invoices: <strong>{facets.document_types.invoice}</strong>
              </span>
            )}
            {facets.document_types?.contract !== undefined && (
              <span className="px-2.5 py-1 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200">
                Contracts: <strong>{facets.document_types.contract}</strong>
              </span>
            )}
            {facets.document_types?.form !== undefined && (
              <span className="px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 border border-amber-200">
                Forms: <strong>{facets.document_types.form}</strong>
              </span>
            )}
          </div>
        )}
      </div>

      {/* Main Search Bar & Quick Controls */}
      <Card>
        <form onSubmit={handleFormSubmit} className="space-y-4">
          <div className="flex flex-col sm:flex-row gap-2">
            <div className="relative flex-1">
              <Search className="w-5 h-5 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search keywords, filenames, vendors, parties, OCR snippets, invoice line items..."
                className="w-full pl-11 pr-10 py-2.5 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-brand-500 focus:border-brand-500 bg-white"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery('')}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </div>

            <Button type="submit" variant="primary" disabled={loading} className="shrink-0">
              {loading ? <Loader2 className="w-4 h-4 mr-2 animate-spin" /> : <Search className="w-4 h-4 mr-2" />}
              Search
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={() => setIsAdvancedOpen(!isAdvancedOpen)}
              className="shrink-0 flex items-center gap-1.5"
            >
              <SlidersHorizontal className="w-4 h-4" />
              {isAdvancedOpen ? 'Hide Filters' : 'Filters'}
            </Button>

            <Button
              type="button"
              variant="outline"
              onClick={handleResetFilters}
              title="Reset all filters"
              className="shrink-0"
            >
              <RotateCcw className="w-4 h-4" />
            </Button>
          </div>

          {/* Quick Filter Row */}
          <div className="flex flex-wrap items-center gap-3 pt-2 text-xs border-t border-slate-100">
            <div className="flex items-center gap-1.5 text-slate-500 font-medium">
              <Filter className="w-3.5 h-3.5" />
              <span>Category:</span>
            </div>
            {['all', 'invoice', 'contract', 'form'].map((typeKey) => (
              <button
                key={typeKey}
                type="button"
                onClick={() => {
                  setDocType(typeKey);
                  setPage(1);
                }}
                className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                  docType === typeKey
                    ? 'bg-brand-600 text-white shadow-sm'
                    : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                }`}
              >
                {typeKey === 'all' ? 'All Types' : typeKey.charAt(0).toUpperCase() + typeKey.slice(1) + 's'}
              </button>
            ))}

            <div className="h-4 w-px bg-slate-200 mx-1 hidden sm:block" />

            <div className="flex items-center gap-1.5 text-slate-500 font-medium">
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>PII:</span>
            </div>
            <button
              type="button"
              onClick={() => {
                setHasPiiOnly(!hasPiiOnly);
                setPage(1);
              }}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                hasPiiOnly
                  ? 'bg-rose-600 text-white shadow-sm'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {hasPiiOnly ? '✓ PII Detected Only' : 'Include All'}
            </button>
          </div>

          {/* Advanced Multi-Attribute Filters Drawer */}
          {isAdvancedOpen && (
            <div className="pt-4 border-t border-slate-200 grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-4 text-xs">
              {/* Document Status */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Processing Status</label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                >
                  <option value="all">All Statuses</option>
                  <option value="PROCESSED">PROCESSED</option>
                  <option value="REVIEW_REQUIRED">REVIEW_REQUIRED</option>
                  <option value="APPROVED">APPROVED</option>
                  <option value="REJECTED">REJECTED</option>
                  <option value="FAILED">FAILED</option>
                </select>
              </div>

              {/* Review Queue Status */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Review Queue Status</label>
                <select
                  value={reviewStatus}
                  onChange={(e) => setReviewStatus(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                >
                  <option value="all">All Review States</option>
                  <option value="PENDING">PENDING</option>
                  <option value="IN_REVIEW">IN_REVIEW</option>
                  <option value="APPROVED">APPROVED</option>
                  <option value="REJECTED">REJECTED</option>
                </select>
              </div>

              {/* Vendor Filter */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Vendor Name (Invoices)</label>
                <input
                  type="text"
                  value={vendorName}
                  onChange={(e) => setVendorName(e.target.value)}
                  placeholder="e.g. Acme Corp"
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>

              {/* Counterparty / Person */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Party / Person / Applicant</label>
                <input
                  type="text"
                  value={counterparty}
                  onChange={(e) => setCounterparty(e.target.value)}
                  placeholder="e.g. Wayne Tech, John Doe"
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>

              {/* Currency */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Currency</label>
                <select
                  value={currency}
                  onChange={(e) => setCurrency(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                >
                  <option value="all">All Currencies</option>
                  {facets?.currencies?.map((curr) => (
                    <option key={curr} value={curr}>
                      {curr}
                    </option>
                  ))}
                  {(!facets?.currencies || facets.currencies.length === 0) && (
                    <>
                      <option value="USD">USD</option>
                      <option value="INR">INR</option>
                      <option value="EUR">EUR</option>
                      <option value="GBP">GBP</option>
                    </>
                  )}
                </select>
              </div>

              {/* Min Amount */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Min Amount</label>
                <input
                  type="number"
                  value={minAmount}
                  onChange={(e) => setMinAmount(e.target.value)}
                  placeholder="0.00"
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>

              {/* Max Amount */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Max Amount</label>
                <input
                  type="number"
                  value={maxAmount}
                  onChange={(e) => setMaxAmount(e.target.value)}
                  placeholder="50000.00"
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>

              {/* Date From */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Date From</label>
                <input
                  type="date"
                  value={dateFrom}
                  onChange={(e) => setDateFrom(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>

              {/* Date To */}
              <div>
                <label className="block text-slate-600 font-semibold mb-1">Date To</label>
                <input
                  type="date"
                  value={dateTo}
                  onChange={(e) => setDateTo(e.target.value)}
                  className="w-full px-2.5 py-2 border border-slate-300 rounded-lg bg-white focus:ring-1 focus:ring-brand-500"
                />
              </div>
            </div>
          )}
        </form>
      </Card>

      {/* Search Header Bar (Results Count, Sorting, Execution Speed) */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 text-xs text-slate-600">
        <div className="flex items-center gap-2">
          <span>
            Showing <strong className="text-slate-900">{results?.total ?? 0}</strong> document{results?.total === 1 ? '' : 's'}
          </span>
          {results?.search_latency_ms !== undefined && (
            <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-500 font-mono">
              ⚡ {results.search_latency_ms}ms
            </span>
          )}
        </div>

        {/* Sorting Controls */}
        <div className="flex items-center gap-2">
          <span className="text-slate-500 font-medium">Sort By:</span>
          <select
            value={sortBy}
            onChange={(e) => {
              setSortBy(e.target.value);
              setPage(1);
            }}
            className="px-2.5 py-1.5 border border-slate-300 rounded-lg bg-white font-medium focus:ring-1 focus:ring-brand-500"
          >
            <option value="created_at">Upload Date</option>
            <option value="amount">Monetary Amount</option>
            <option value="original_filename">Filename</option>
            <option value="confidence">Confidence Score</option>
            <option value="date">Business Date</option>
          </select>

          <button
            type="button"
            onClick={toggleSortOrder}
            className="p-1.5 border border-slate-300 rounded-lg bg-white hover:bg-slate-50 text-slate-700 flex items-center gap-1 font-medium"
            title={`Toggle order: currently ${sortOrder.toUpperCase()}`}
          >
            <ArrowUpDown className="w-3.5 h-3.5" />
            <span className="uppercase text-[10px]">{sortOrder}</span>
          </button>
        </div>
      </div>

      {/* Error Banner */}
      {error && (
        <div className="p-4 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center gap-2">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Loading State */}
      {loading && (
        <div className="py-16 flex flex-col items-center justify-center space-y-3">
          <LoadingSpinner size="lg" />
          <p className="text-sm text-slate-500 font-medium">Executing multi-modal document search...</p>
        </div>
      )}

      {/* Empty State */}
      {!loading && results && results.items.length === 0 && (
        <EmptyState
          title="No documents matched your criteria"
          description={
            query
              ? `No documents found matching "${query}". Try adjusting keywords, removing filters, or clearing amount bounds.`
              : 'No documents match the selected filters. Click Reset to view all accessible documents.'
          }
          action={
            <Button variant="outline" size="sm" onClick={handleResetFilters}>
              Reset Filters
            </Button>
          }
        />
      )}

      {/* Results List */}
      {!loading && results && results.items.length > 0 && (
        <div className="space-y-3">
          {results.items.map((item: SearchResultItem) => (
            <Card
              key={item.id}
              className="hover:border-brand-300 hover:shadow-md transition-all cursor-pointer border border-slate-200"
              onClick={() => navigate(`/documents/${item.document_id}`)}
            >
              <div className="space-y-2.5">
                {/* Header Row: Type, Title, Badges */}
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    {renderDocTypeBadge(item.document_type)}
                    <h3 className="text-sm font-bold text-slate-900 hover:text-brand-600 transition-colors flex items-center gap-1.5">
                      {item.original_filename}
                      <ExternalLink className="w-3.5 h-3.5 text-slate-400" />
                    </h3>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap text-xs">
                    <Badge variant="status" statusValue={item.status}>
                      {item.status}
                    </Badge>
                    {renderReviewStatusBadge(item.review_status)}
                    {item.has_pii && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-rose-50 text-rose-700 border border-rose-200">
                        <ShieldAlert className="w-3 h-3" />
                        PII Detected
                      </span>
                    )}
                  </div>
                </div>

                {/* Matched Fields Tags */}
                {item.matched_fields && item.matched_fields.length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap text-[11px]">
                    <span className="text-slate-400 font-medium">Matched in:</span>
                    {item.matched_fields.map((mf, idx) => (
                      <span
                        key={idx}
                        className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-medium"
                      >
                        {mf}
                      </span>
                    ))}
                  </div>
                )}

                {/* Contextual Snippet */}
                {item.snippet && (
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200/80 text-xs text-slate-700 leading-relaxed font-mono">
                    <span className="text-slate-400 mr-1.5">“</span>
                    {item.snippet}
                    <span className="text-slate-400 ml-1.5">”</span>
                  </div>
                )}

                {/* Domain Business Stats Row */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-1 text-xs text-slate-600 border-t border-slate-100">
                  {/* Amount */}
                  {item.amount !== null && item.amount !== undefined && (
                    <div className="flex items-center gap-1.5">
                      <DollarSign className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                      <span>
                        Amount:{' '}
                        <strong className="text-slate-900">
                          {item.currency || ''} {Number(item.amount).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}
                        </strong>
                      </span>
                    </div>
                  )}

                  {/* Vendor / Counterparty / Person */}
                  {(item.vendor_name || item.contract_title || item.person_name || item.organization_name) && (
                    <div className="flex items-center gap-1.5 truncate">
                      {item.person_name ? (
                        <User className="w-3.5 h-3.5 text-sky-600 shrink-0" />
                      ) : (
                        <Building2 className="w-3.5 h-3.5 text-indigo-600 shrink-0" />
                      )}
                      <span className="truncate">
                        Entity:{' '}
                        <strong className="text-slate-900 truncate">
                          {item.vendor_name || item.contract_title || item.person_name || item.organization_name}
                        </strong>
                      </span>
                    </div>
                  )}

                  {/* Business or Due Date */}
                  {(item.business_date || item.due_date || item.expiration_date) && (
                    <div className="flex items-center gap-1.5">
                      <Calendar className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                      <span>
                        Date:{' '}
                        <strong className="text-slate-900">
                          {item.due_date || item.business_date || item.expiration_date}
                        </strong>
                      </span>
                    </div>
                  )}

                  {/* Confidence */}
                  {item.confidence !== null && item.confidence !== undefined && (
                    <div className="flex items-center gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-brand-600 shrink-0" />
                      <span>
                        Confidence:{' '}
                        <strong className="text-slate-900">
                          {(item.confidence * 100).toFixed(1)}%
                        </strong>
                      </span>
                    </div>
                  )}
                </div>
              </div>
            </Card>
          ))}
        </div>
      )}

      {/* Pagination Footer */}
      {!loading && results && results.total_pages > 1 && (
        <div className="flex items-center justify-between pt-4 border-t border-slate-200 text-xs">
          <p className="text-slate-500">
            Page <strong className="text-slate-900">{results.page}</strong> of{' '}
            <strong className="text-slate-900">{results.total_pages}</strong> ({results.total} items)
          </p>

          <div className="flex items-center gap-1.5">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => handlePageChange(page - 1)}
              className="flex items-center gap-1"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              Previous
            </Button>

            {Array.from({ length: results.total_pages }, (_, i) => i + 1)
              .filter((p) => p === 1 || p === results.total_pages || Math.abs(p - page) <= 1)
              .map((p, idx, arr) => {
                const showEllipsis = idx > 0 && p - arr[idx - 1] > 1;
                return (
                  <React.Fragment key={p}>
                    {showEllipsis && <span className="px-1 text-slate-400">...</span>}
                    <button
                      type="button"
                      onClick={() => handlePageChange(p)}
                      className={`w-7 h-7 rounded text-xs font-medium transition-colors ${
                        page === p
                          ? 'bg-brand-600 text-white'
                          : 'bg-white border border-slate-300 text-slate-700 hover:bg-slate-50'
                      }`}
                    >
                      {p}
                    </button>
                  </React.Fragment>
                );
              })}

            <Button
              variant="outline"
              size="sm"
              disabled={page >= results.total_pages}
              onClick={() => handlePageChange(page + 1)}
              className="flex items-center gap-1"
            >
              Next
              <ChevronRight className="w-3.5 h-3.5" />
            </Button>
          </div>
        </div>
      )}
    </div>
  );
};
export default SearchPage;
