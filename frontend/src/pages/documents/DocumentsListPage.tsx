import React, { useState, useEffect, useCallback, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Search,
  Filter,
  Upload,
  FileText,
  Eye,
  Trash2,
  AlertCircle,
  Loader2,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  X,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  SlidersHorizontal,
} from 'lucide-react';
import { DocumentItem } from '../../types/document';
import { Button } from '../../components/common/Button';
import { Badge } from '../../components/common/Badge';
import { EmptyState } from '../../components/common/EmptyState';
import { formatBytes, formatDate } from '../../utils/formatters';
import { documentService } from '../../services/documentService';
import { useAuth } from '../../context/AuthContext';

export const DocumentsListPage: React.FC = () => {
  const navigate = useNavigate();
  const { user, hasRole } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const canDelete = (doc: DocumentItem) =>
    hasRole(['ADMIN']) || (doc.uploader_id !== null && doc.uploader_id === user?.id);

  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(15);
  const [totalPages, setTotalPages] = useState(1);

  const [searchTerm, setSearchTerm] = useState('');
  const [appliedSearch, setAppliedSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<string>('ALL');
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [showAdvancedFilters, setShowAdvancedFilters] = useState(false);

  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  // Quick inline drag-and-drop state
  const [showDropzone, setShowDropzone] = useState(false);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadSuccessMessage, setUploadSuccessMessage] = useState<string | null>(null);

  const loadDocuments = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await documentService.getDocuments({
        page,
        page_size: pageSize,
        search: appliedSearch,
        status: statusFilter,
        document_type: typeFilter,
      });
      setDocuments(response.items);
      setTotal(response.total);
      setTotalPages(response.total_pages);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to retrieve documents from repository.';
      setError(msg);
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize, appliedSearch, statusFilter, typeFilter]);

  useEffect(() => {
    loadDocuments();
  }, [loadDocuments]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    setAppliedSearch(searchTerm.trim());
  };

  const resetFilters = () => {
    setSearchTerm('');
    setAppliedSearch('');
    setTypeFilter('ALL');
    setStatusFilter('ALL');
    setPage(1);
  };

  // Quick File Upload Handler
  const handleFilesChosen = async (files: FileList | null) => {
    if (!files || files.length === 0) return;
    setIsUploading(true);
    setError(null);
    try {
      for (let i = 0; i < files.length; i++) {
        await documentService.uploadDocument(files[i]);
      }
      setUploadSuccessMessage(`Successfully uploaded ${files.length} document(s).`);
      setShowDropzone(false);
      setTimeout(() => setUploadSuccessMessage(null), 4000);
      await loadDocuments();
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Upload failed. Please ensure file is valid PDF/image under 25MB.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleDelete = async (doc: DocumentItem) => {
    if (
      !window.confirm(
        `Are you sure you want to permanently delete '${doc.original_filename}'? This cannot be undone.`
      )
    ) {
      return;
    }

    setDeletingId(doc.id);
    try {
      await documentService.deleteDocument(doc.id);
      await loadDocuments();
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to delete document.';
      alert(msg);
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <div className="space-y-6 pb-12">
      {/* 1. Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-200 pb-5">
        <div>
          <h1 className="text-xl font-bold text-slate-900 tracking-tight">Documents</h1>
          <p className="text-xs text-slate-500 mt-1">
            Upload, classify, and extract data from enterprise invoices, purchase orders, and contracts.
          </p>
        </div>
        <div className="flex items-center space-x-2.5 shrink-0">
          <Button
            variant="outline"
            size="sm"
            leftIcon={<RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />}
            onClick={() => loadDocuments()}
            disabled={isLoading}
          >
            Refresh
          </Button>
          <Button
            variant="primary"
            size="sm"
            leftIcon={<Upload className="w-3.5 h-3.5" />}
            onClick={() => setShowDropzone(!showDropzone)}
          >
            {showDropzone ? 'Close Upload' : 'Upload Document'}
          </Button>
        </div>
      </div>

      {/* 2. Success Alert */}
      {uploadSuccessMessage && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-lg text-xs font-medium flex items-center space-x-2">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          <span>{uploadSuccessMessage}</span>
        </div>
      )}

      {/* 3. Inline Quick Drag-and-Drop Area (Expanded when user wants to upload) */}
      {showDropzone && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            handleFilesChosen(e.dataTransfer.files);
          }}
          className={`border-2 border-dashed rounded-xl p-8 text-center transition-colors ${
            isDragging
              ? 'border-brand-500 bg-brand-50/50'
              : 'border-slate-300 bg-white hover:border-slate-400'
          }`}
        >
          <input
            type="file"
            ref={fileInputRef}
            multiple
            accept=".pdf,.png,.jpg,.jpeg"
            className="hidden"
            onChange={(e) => handleFilesChosen(e.target.files)}
          />

          <div className="flex flex-col items-center justify-center space-y-2">
            <span className="p-3 rounded-full bg-slate-50 border border-slate-200 text-slate-600">
              <Upload className="w-6 h-6" />
            </span>
            <div className="text-xs font-semibold text-slate-900">
              {isUploading ? 'Uploading and indexing documents...' : 'Drag and drop documents here'}
            </div>
            <p className="text-[11px] text-slate-500 max-w-sm">
              Supports PDF, PNG, JPG/JPEG files up to 25 MB per document. Automatic OCR and document classification will trigger immediately.
            </p>

            <div className="pt-2">
              <Button
                variant="outline"
                size="sm"
                disabled={isUploading}
                onClick={() => fileInputRef.current?.click()}
              >
                {isUploading ? (
                  <span className="flex items-center space-x-2">
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    <span>Processing...</span>
                  </span>
                ) : (
                  'Browse Files'
                )}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* 4. Filter and Search Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-2xs space-y-3">
        <form
          onSubmit={handleSearchSubmit}
          className="flex flex-col md:flex-row gap-3 items-center justify-between"
        >
          <div className="relative w-full md:w-80">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="text"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Search filename or ID..."
              className="w-full pl-9 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-brand-500 focus:bg-white"
            />
          </div>

          <div className="flex items-center flex-wrap gap-2.5 w-full md:w-auto">
            {/* Type filter */}
            <select
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
              className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 text-slate-700 focus:bg-white"
            >
              <option value="ALL">All Document Types</option>
              <option value="invoice">Invoices</option>
              <option value="contract">Contracts</option>
              <option value="form">Forms</option>
            </select>

            {/* Status filter */}
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="text-xs border border-slate-200 rounded-lg px-2.5 py-1.5 bg-slate-50 text-slate-700 focus:bg-white"
            >
              <option value="ALL">All Statuses</option>
              <option value="UPLOADED">Uploaded</option>
              <option value="PROCESSING">Processing</option>
              <option value="PROCESSED">Processed</option>
              <option value="REVIEW_REQUIRED">Review Required</option>
              <option value="APPROVED">Approved</option>
              <option value="REJECTED">Rejected</option>
            </select>

            <Button variant="secondary" size="sm" type="submit">
              Filter
            </Button>

            <button
              type="button"
              onClick={() => setShowAdvancedFilters(!showAdvancedFilters)}
              className="p-1.5 text-slate-400 hover:text-slate-600 rounded-lg border border-slate-200"
              title="Toggle secondary options"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>
          </div>
        </form>

        {/* Secondary Options Expandable Section */}
        {showAdvancedFilters && (
          <div className="pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
            <div className="flex items-center space-x-3">
              <span>Quick presets:</span>
              <button
                type="button"
                onClick={() => {
                  setStatusFilter('REVIEW_REQUIRED');
                  setPage(1);
                }}
                className="hover:text-brand-600 underline font-medium"
              >
                Needs Review
              </button>
              <span>•</span>
              <button
                type="button"
                onClick={() => {
                  setTypeFilter('invoice');
                  setPage(1);
                }}
                className="hover:text-brand-600 underline font-medium"
              >
                Invoices Only
              </button>
              <span>•</span>
              <button
                type="button"
                onClick={() => {
                  setTypeFilter('contract');
                  setPage(1);
                }}
                className="hover:text-brand-600 underline font-medium"
              >
                Contracts Only
              </button>
            </div>

            {(appliedSearch || statusFilter !== 'ALL' || typeFilter !== 'ALL') && (
              <button
                type="button"
                onClick={resetFilters}
                className="text-rose-600 hover:underline font-medium"
              >
                Reset All Filters
              </button>
            )}
          </div>
        )}
      </div>

      {/* 5. Error Alert */}
      {error && (
        <div className="p-3.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* 6. Documents Table */}
      {isLoading ? (
        <div className="bg-white rounded-xl border border-slate-200 p-16 text-center flex flex-col items-center justify-center">
          <Loader2 className="w-8 h-8 text-brand-600 animate-spin mb-3" />
          <p className="text-xs text-slate-500 font-medium">Retrieving documents repository...</p>
        </div>
      ) : documents.length === 0 ? (
        <EmptyState
          icon={<FileText className="w-8 h-8 text-slate-300" />}
          title={appliedSearch || statusFilter !== 'ALL' || typeFilter !== 'ALL' ? 'No Matching Documents' : 'No Documents Found'}
          description={
            appliedSearch || statusFilter !== 'ALL' || typeFilter !== 'ALL'
              ? 'No documents matched the applied filter criteria. Try resetting filters to view all documents.'
              : 'Your workspace does not have any documents cataloged yet. Upload your first invoice, purchase order, or contract to get started.'
          }
          action={
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Upload className="w-3.5 h-3.5" />}
              onClick={() => setShowDropzone(true)}
            >
              Upload Document
            </Button>
          }
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-100 text-xs">
              <thead className="bg-slate-50/80 font-bold uppercase tracking-wider text-slate-500 text-[11px] border-b border-slate-200">
                <tr>
                  <th className="px-4 py-3 text-left">Filename & ID</th>
                  <th className="px-4 py-3 text-left">Document Type</th>
                  <th className="px-4 py-3 text-left">Processing Status</th>
                  <th className="px-4 py-3 text-left">File Size</th>
                  <th className="px-4 py-3 text-left">Uploaded</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((doc) => (
                  <tr
                    key={doc.id}
                    onClick={() => navigate(`/documents/${doc.id}`)}
                    className="hover:bg-slate-50/70 transition-colors cursor-pointer"
                  >
                    <td className="px-4 py-3.5 font-medium text-slate-900">
                      <div className="flex items-center space-x-2.5">
                        <FileText className="w-4 h-4 text-slate-400 shrink-0" />
                        <div className="min-w-0">
                          <p className="truncate max-w-xs font-semibold text-slate-800">
                            {doc.original_filename}
                          </p>
                          <span className="text-[10px] text-slate-400 font-mono">
                            {doc.document_id || `ID: ${doc.id}`}
                          </span>
                        </div>
                      </div>
                    </td>

                    <td className="px-4 py-3.5">
                      <span className="capitalize font-medium text-slate-700">
                        {doc.classification?.predicted_type || doc.file_type || 'Unclassified'}
                      </span>
                    </td>

                    <td className="px-4 py-3.5">
                      <span
                        className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider border ${
                          doc.status === 'PROCESSED' || doc.status === 'APPROVED'
                            ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                            : doc.status === 'REVIEW_REQUIRED'
                            ? 'bg-amber-50 text-amber-700 border-amber-200'
                            : doc.status === 'REJECTED'
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : 'bg-slate-100 text-slate-700 border-slate-200'
                        }`}
                      >
                        <span className="w-1.5 h-1.5 rounded-full bg-current mr-1.5 opacity-80" />
                        {doc.status.replace('_', ' ')}
                      </span>
                    </td>

                    <td className="px-4 py-3.5 font-mono text-slate-500">
                      {formatBytes(doc.file_size_bytes)}
                    </td>

                    <td className="px-4 py-3.5 font-mono text-slate-500">
                      {formatDate(doc.created_at)}
                    </td>

                    <td className="px-4 py-3.5 text-right space-x-2">
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          navigate(`/documents/${doc.id}`);
                        }}
                        className="px-2.5 py-1 rounded text-xs font-medium text-brand-600 hover:bg-brand-50 transition-colors"
                        title="View extraction details"
                      >
                        Inspect
                      </button>

                      {canDelete(doc) && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDelete(doc);
                          }}
                          disabled={deletingId === doc.id}
                          className="px-2 py-1 text-slate-400 hover:text-rose-600 hover:bg-rose-50 rounded transition-colors"
                          title="Delete document"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="px-4 py-3 border-t border-slate-200 bg-slate-50/50 flex items-center justify-between text-xs text-slate-500">
              <span>
                Showing {(page - 1) * pageSize + 1} to {Math.min(page * pageSize, total)} of {total} documents
              </span>
              <div className="flex items-center space-x-2">
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={page <= 1}
                >
                  <ChevronLeft className="w-3.5 h-3.5 mr-1" />
                  Previous
                </Button>
                <span className="font-mono text-slate-700 font-semibold px-2">
                  {page} / {totalPages}
                </span>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={page >= totalPages}
                >
                  Next
                  <ChevronRight className="w-3.5 h-3.5 ml-1" />
                </Button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

export default DocumentsListPage;
