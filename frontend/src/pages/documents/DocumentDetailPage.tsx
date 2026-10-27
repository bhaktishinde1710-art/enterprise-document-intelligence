import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  FileText,
  Shield,
  Clock,
  Download,
  Trash2,
  AlertCircle,
  Loader2,
  HardDrive,
  Calendar,
  CheckCircle,
  Play,
  Copy,
  Check,
  Cpu,
  Layers,
  Sparkles,
  Tag,
  AlertTriangle,
  LayoutGrid,
  Table as TableIcon,
  ListOrdered,
  Hash,
  MapPin,
  Compass,
  Maximize2,
  Receipt,
  DollarSign,
  CreditCard,
  Scale,
  ScrollText,
  Users,
  FileSignature,
  ShieldCheck,
  CheckSquare,
  History,
  Eye,
  EyeOff,
  Lock,
  UserCheck,
  ShieldAlert,
} from 'lucide-react';
import { Card } from '../../components/common/Card';
import { Badge } from '../../components/common/Badge';
import { Button } from '../../components/common/Button';
import { useAuth } from '../../context/AuthContext';
import { documentService } from '../../services/documentService';
import {
  DocumentItem,
  OCRDocumentResult,
  ClassificationResponse,
  DocumentLayoutResponse,
  LayoutElement,
  TableRegion,
  KeyValuePair,
  InvoiceExtractionResponse,
  ContractExtractionResponse,
  FormExtractionResponse,
  ValidationRun,
  ValidationResultItem,
  PIIDetectionListResponse,
  PIIDetectionItem,
  PIIRedactedResponse,
  PIISanitizedPreviewResponse,
} from '../../types/document';

import { formatBytes, formatDate } from '../../utils/formatters';

export const DocumentDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { user, hasRole } = useAuth();

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isDownloading, setIsDownloading] = useState(false);
  const [isDeleting, setIsDeleting] = useState(false);

  // OCR specific states
  const [ocrResult, setOcrResult] = useState<OCRDocumentResult | null>(null);
  const [isOCRRunning, setIsOCRRunning] = useState(false);
  const [ocrError, setOcrError] = useState<string | null>(null);
  const [selectedPage, setSelectedPage] = useState(1);
  const [activeTab, setActiveTab] = useState<'text' | 'elements'>('text');
  const [copiedText, setCopiedText] = useState(false);

  // Classification specific states
  const [classificationResult, setClassificationResult] = useState<ClassificationResponse | null>(null);
  const [isClassifying, setIsClassifying] = useState(false);
  const [classificationError, setClassificationError] = useState<string | null>(null);

  // Layout specific states
  const [layoutResult, setLayoutResult] = useState<DocumentLayoutResponse | null>(null);
  const [isLayoutRunning, setIsLayoutRunning] = useState(false);
  const [layoutError, setLayoutError] = useState<string | null>(null);
  const [layoutActiveTab, setLayoutActiveTab] = useState<'visual' | 'keyvalues' | 'tables' | 'reading_order' | 'zoning'>('visual');
  const [selectedLayoutElement, setSelectedLayoutElement] = useState<LayoutElement | null>(null);

  // Invoice Extraction specific states
  const [extractionResult, setExtractionResult] = useState<InvoiceExtractionResponse | null>(null);
  const [isExtracting, setIsExtracting] = useState(false);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  const [extractionTab, setExtractionTab] = useState<'overview' | 'line_items' | 'fields'>('overview');

  // Contract Extraction specific states
  const [contractResult, setContractResult] = useState<ContractExtractionResponse | null>(null);
  const [isContractExtracting, setIsContractExtracting] = useState(false);
  const [contractError, setContractError] = useState<string | null>(null);
  const [contractTab, setContractTab] = useState<'overview' | 'clauses' | 'fields'>('overview');

  // Form Extraction specific states (Phase 11)
  const [formResult, setFormResult] = useState<FormExtractionResponse | null>(null);
  const [isFormExtracting, setIsFormExtracting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formTab, setFormTab] = useState<'overview' | 'fields' | 'provenance'>('overview');

  // Validation specific states (Phase 12)
  const [validationResult, setValidationResult] = useState<ValidationRun | null>(null);
  const [isValidating, setIsValidating] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const [validationFilter, setValidationFilter] = useState<'ALL' | 'ERROR' | 'WARNING' | 'REVIEW_REQUIRED' | 'PASS'>('ALL');
  const [validationHistory, setValidationHistory] = useState<ValidationRun[]>([]);
  const [showValidationHistory, setShowValidationHistory] = useState(false);

  // PII & Redaction specific states (Phase 14)
  const [piiResult, setPiiResult] = useState<PIIDetectionListResponse | null>(null);
  const [isDetectingPII, setIsDetectingPII] = useState(false);
  const [isRedacting, setIsRedacting] = useState(false);
  const [piiError, setPiiError] = useState<string | null>(null);
  const [redactedResult, setRedactedResult] = useState<PIIRedactedResponse | null>(null);
  const [sanitizedPreview, setSanitizedPreview] = useState<string | null>(null);
  const [showSanitizedText, setShowSanitizedText] = useState(false);
  const [piiTabFilter, setPiiTabFilter] = useState<string>('ALL');

  useEffect(() => {
    if (!id) return;
    const fetchDoc = async () => {
      setIsLoading(true);
      setError(null);
      try {
        const data = await documentService.getDocumentById(id);
        setDoc(data);

        // If document has completed OCR or has extracted text, attempt to fetch OCR details
        if (
          data.status === 'OCR_COMPLETED' ||
          data.status === 'LAYOUT_COMPLETED' ||
          data.status === 'CLASSIFIED' ||
          data.status === 'CLASSIFICATION_REVIEW_REQUIRED' ||
          data.ocr_raw_text
        ) {
          try {
            const ocr = await documentService.getDocumentOCR(id);
            setOcrResult(ocr);
          } catch (ocrErr) {
            // OCR record might not exist or failed
          }
        }

        // Fetch layout if document has completed layout or OCR
        if (
          data.status === 'LAYOUT_COMPLETED' ||
          data.status === 'CLASSIFIED' ||
          data.status === 'CLASSIFICATION_REVIEW_REQUIRED' ||
          data.status === 'OCR_COMPLETED' ||
          data.ocr_raw_text
        ) {
          try {
            const layout = await documentService.getDocumentLayout(id);
            setLayoutResult(layout);
          } catch (lErr) {
            // Not analyzed yet
          }
        }

        // Fetch classification if document is classified or has classification record
        if (
          data.status === 'CLASSIFIED' ||
          data.status === 'CLASSIFICATION_REVIEW_REQUIRED' ||
          data.classification
        ) {
          try {
            const classification = await documentService.getDocumentClassification(id);
            setClassificationResult(classification);
          } catch (cErr) {
            // Not classified yet
          }
        }

        // Fetch extraction if document has completed extraction or is an invoice
        if (
          data.status === 'EXTRACTION_COMPLETED' ||
          data.status === 'EXTRACTION_PROCESSING' ||
          data.status === 'REVIEW_REQUIRED' ||
          data.status === 'PROCESSED'
        ) {
          try {
            const extraction = await documentService.getDocumentExtraction(id);
            setExtractionResult(extraction);
          } catch (eErr) {
            // Not extracted yet
          }

          try {
            const contract = await documentService.getDocumentContract(id);
            setContractResult(contract);
          } catch (cErr) {
            // Not a contract or not extracted yet
          }

          try {
            const form = await documentService.getDocumentForm(id);
            setFormResult(form);
          } catch (fErr) {
            // Not a form or not extracted yet
          }

          try {
            const val = await documentService.getDocumentValidation(id);
            setValidationResult(val);
          } catch (vErr) {
            // Not validated yet
          }

          try {
            const pii = await documentService.getPIIDetections(id);
            setPiiResult(pii);
          } catch (pErr) {
            // Not detected yet
          }
        }
      } catch (err: any) {
        const msg =
          err.response?.data?.error?.message ||
          err.response?.data?.detail ||
          'Failed to load document details.';
        setError(msg);
      } finally {
        setIsLoading(false);
      }
    };
    fetchDoc();
  }, [id]);

  const handleExtractInvoice = async () => {
    if (!doc) return;
    setIsExtracting(true);
    setExtractionError(null);
    try {
      const res = await documentService.extractInvoice(doc.id);
      setExtractionResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to extract invoice information from document.';
      setExtractionError(msg);
    } finally {
      setIsExtracting(false);
    }
  };

  const handleExtractContract = async () => {
    if (!doc) return;
    setIsContractExtracting(true);
    setContractError(null);
    try {
      const res = await documentService.extractContract(doc.id);
      setContractResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to extract contract intelligence from document.';
      setContractError(msg);
    } finally {
      setIsContractExtracting(false);
    }
  };

  const handleExtractForm = async () => {
    if (!doc) return;
    setIsFormExtracting(true);
    setFormError(null);
    try {
      const res = await documentService.extractForm(doc.id);
      setFormResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to extract form information from document.';
      setFormError(msg);
    } finally {
      setIsFormExtracting(false);
    }
  };

  const handleValidateDocument = async () => {
    if (!doc) return;
    setIsValidating(true);
    setValidationError(null);
    try {
      const res = await documentService.validateDocument(doc.id);
      setValidationResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to execute cross-document validation.';
      setValidationError(msg);
    } finally {
      setIsValidating(false);
    }
  };

  const handleToggleValidationHistory = async () => {
    if (!doc) return;
    if (!showValidationHistory && validationHistory.length === 0) {
      try {
        const hist = await documentService.getDocumentValidationHistory(doc.id);
        setValidationHistory(hist.runs);
      } catch (err) {
        // ignore
      }
    }
    setShowValidationHistory(!showValidationHistory);
  };


  const handleRunLayout = async () => {
    if (!doc) return;
    setIsLayoutRunning(true);
    setLayoutError(null);
    try {
      const res = await documentService.runDocumentLayout(doc.id);
      setLayoutResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to execute layout analysis on document.';
      setLayoutError(msg);
    } finally {
      setIsLayoutRunning(false);
    }
  };

  const handleRunOCR = async () => {
    if (!doc) return;
    setIsOCRRunning(true);
    setOcrError(null);
    try {
      const result = await documentService.runDocumentOCR(doc.id);
      setOcrResult(result);
      // Refresh document metadata
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to execute OCR on document.';
      setOcrError(msg);
    } finally {
      setIsOCRRunning(false);
    }
  };

  const handleClassify = async () => {
    if (!doc) return;
    setIsClassifying(true);
    setClassificationError(null);
    try {
      const result = await documentService.classifyDocument(doc.id);
      setClassificationResult(result);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      const msg =
        err.response?.data?.error?.message ||
        err.response?.data?.detail ||
        'Failed to execute document classification.';
      setClassificationError(msg);
    } finally {
      setIsClassifying(false);
    }
  };

  const handleCopyText = (text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedText(true);
    setTimeout(() => setCopiedText(false), 2000);
  };

  const handleDownload = async () => {
    if (!doc) return;
    setIsDownloading(true);
    try {
      const blob = await documentService.getDocumentFileBlob(doc.id);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = doc.original_filename;
      document.body.appendChild(a);
      a.click();
      window.URL.revokeObjectURL(url);
      document.body.removeChild(a);
    } catch (err: any) {
      alert('Failed to download document file.');
    } finally {
      setIsDownloading(false);
    }
  };

  const handleDelete = async () => {
    if (!doc) return;
    if (
      !window.confirm(
        `Are you sure you want to permanently delete '${doc.original_filename}'?`
      )
    ) {
      return;
    }

    setIsDeleting(true);
    try {
      await documentService.deleteDocument(doc.id);
      navigate('/documents');
    } catch (err: any) {
      alert('Failed to delete document.');
      setIsDeleting(false);
    }
  };

  const handleDetectPII = async () => {
    if (!doc) return;
    setIsDetectingPII(true);
    setPiiError(null);
    try {
      const res = await documentService.detectPII(doc.id);
      setPiiResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      setPiiError(err?.response?.data?.detail || 'Failed to execute PII detection.');
    } finally {
      setIsDetectingPII(false);
    }
  };

  const handleGenerateRedaction = async () => {
    if (!doc) return;
    setIsRedacting(true);
    setPiiError(null);
    try {
      const res = await documentService.generateRedactedArtifact(doc.id);
      setRedactedResult(res);
      const updatedDoc = await documentService.getDocumentById(doc.id);
      setDoc(updatedDoc);
    } catch (err: any) {
      setPiiError(err?.response?.data?.detail || 'Failed to generate redacted output.');
    } finally {
      setIsRedacting(false);
    }
  };

  const handleToggleSanitizedPreview = async () => {
    if (!doc) return;
    if (showSanitizedText) {
      setShowSanitizedText(false);
      return;
    }
    try {
      const prev = await documentService.getPIIPreview(doc.id);
      setSanitizedPreview(prev.sanitized_text);
      setShowSanitizedText(true);
    } catch (err: any) {
      setPiiError(err?.response?.data?.detail || 'Failed to fetch sanitized text preview.');
    }
  };

  const handleTogglePIIStatus = async (item: PIIDetectionItem) => {
    if (!doc) return;
    try {
      const newStatus = item.status === 'FALSE_POSITIVE' ? 'CONFIRMED' : 'FALSE_POSITIVE';
      const updated = await documentService.updatePIIDetection(doc.id, item.id, {
        status: newStatus,
        notes: newStatus === 'FALSE_POSITIVE' ? 'Marked as false positive' : 'Confirmed by reviewer',
      });
      if (piiResult) {
        setPiiResult({
          ...piiResult,
          items: piiResult.items.map((i) => (i.id === item.id ? updated : i)),
        });
      }
    } catch (err: any) {
      setPiiError('Failed to update detection status.');
    }
  };

  const handleDownloadRedacted = async () => {
    if (!doc) return;
    try {
      const blob = await documentService.downloadRedactedFile(doc.id);
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `redacted_${doc.original_filename}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err: any) {
      alert('Failed to download redacted artifact.');
    }
  };

  const canDelete =
    doc && (hasRole(['ADMIN']) || (doc.uploader_id !== null && doc.uploader_id === user?.id));

  if (isLoading) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-16 text-center flex flex-col items-center justify-center">
        <Loader2 className="w-8 h-8 text-brand-600 animate-spin mb-3" />
        <p className="text-xs text-slate-500 font-medium">Loading document details...</p>
      </div>
    );
  }

  if (error || !doc) {
    return (
      <div className="space-y-4">
        <Button
          variant="outline"
          size="sm"
          leftIcon={<ArrowLeft className="w-4 h-4" />}
          onClick={() => navigate('/documents')}
        >
          Back to Documents
        </Button>
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2.5">
          <AlertCircle className="w-5 h-5 text-rose-600 shrink-0" />
          <span>{error || 'Document not found or inaccessible.'}</span>
        </div>
      </div>
    );
  }

  const currentPageResult = ocrResult?.pages.find((p) => p.page_number === selectedPage);
  const currentLayoutPage = layoutResult?.pages.find((p) => p.page_number === selectedPage) || layoutResult?.pages[0];

  return (
    <div className="space-y-6">
      {/* Top back navigation & action header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center space-x-3">
          <Button
            variant="outline"
            size="sm"
            leftIcon={<ArrowLeft className="w-4 h-4" />}
            onClick={() => navigate('/documents')}
          >
            Back
          </Button>
          <div>
            <div className="flex items-center space-x-2">
              <h1 className="text-lg font-bold text-slate-900">{doc.original_filename}</h1>
              <Badge statusValue={doc.status}>{doc.status}</Badge>
            </div>
            <p className="text-xs text-slate-500 font-mono mt-0.5">ID: {doc.document_id}</p>
          </div>
        </div>

        <div className="flex items-center space-x-2">
          <Button
            variant="secondary"
            size="sm"
            isLoading={isOCRRunning}
            leftIcon={<Play className="w-3.5 h-3.5 text-brand-600" />}
            onClick={handleRunOCR}
            className="border-brand-200 bg-brand-50 text-brand-700 hover:bg-brand-100"
          >
            {ocrResult ? 'Re-run OCR' : 'Run OCR'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isLayoutRunning}
            disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
            leftIcon={<LayoutGrid className="w-3.5 h-3.5 text-emerald-600" />}
            onClick={handleRunLayout}
            className="border-emerald-200 bg-emerald-50 text-emerald-700 hover:bg-emerald-100 disabled:opacity-50"
          >
            {layoutResult ? 'Re-analyze Layout' : 'Analyze Layout'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isClassifying}
            disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
            leftIcon={<Sparkles className="w-3.5 h-3.5 text-indigo-600" />}
            onClick={handleClassify}
            className="border-indigo-200 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
          >
            {classificationResult ? 'Re-classify' : 'Classify'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isExtracting}
            disabled={
              (!classificationResult || classificationResult.predicted_class !== 'INVOICE') &&
              doc.status !== 'EXTRACTION_COMPLETED' &&
              doc.status !== 'EXTRACTION_PROCESSING'
            }
            leftIcon={<Receipt className="w-3.5 h-3.5 text-blue-600" />}
            onClick={handleExtractInvoice}
            className="border-blue-200 bg-blue-50 text-blue-700 hover:bg-blue-100 disabled:opacity-50"
          >
            {extractionResult ? 'Re-extract Invoice' : 'Extract Invoice'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isContractExtracting}
            disabled={
              (!classificationResult || classificationResult.predicted_class !== 'CONTRACT') &&
              !contractResult
            }
            leftIcon={<Scale className="w-3.5 h-3.5 text-purple-600" />}
            onClick={handleExtractContract}
            className="border-purple-200 bg-purple-50 text-purple-700 hover:bg-purple-100 disabled:opacity-50"
          >
            {contractResult ? 'Re-extract Contract' : 'Extract Contract'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isFormExtracting}
            disabled={
              (!classificationResult || classificationResult.predicted_class !== 'FORM') &&
              !formResult
            }
            leftIcon={<FileText className="w-3.5 h-3.5 text-teal-600" />}
            onClick={handleExtractForm}
            className="border-teal-200 bg-teal-50 text-teal-700 hover:bg-teal-100 disabled:opacity-50"
          >
            {formResult ? 'Re-extract Form' : 'Extract Form'}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            isLoading={isDetectingPII}
            disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
            leftIcon={<ShieldAlert className="w-3.5 h-3.5 text-rose-600" />}
            onClick={handleDetectPII}
            className="border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100 disabled:opacity-50"
          >
            {piiResult ? 'Re-scan PII' : 'Scan PII'}
          </Button>
          <Button
            variant="primary"
            size="sm"
            isLoading={isDownloading}
            leftIcon={<Download className="w-3.5 h-3.5" />}
            onClick={handleDownload}
          >
            Download File
          </Button>
          {canDelete && (
            <Button
              variant="danger"
              size="sm"
              isLoading={isDeleting}
              leftIcon={<Trash2 className="w-3.5 h-3.5" />}
              onClick={handleDelete}
            >
              Delete
            </Button>
          )}
        </div>
      </div>

      {/* Main Grid Layout */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* LEFT SIDE: Original Document Card (5 cols) */}
        <div className="lg:col-span-5 space-y-4">
          <Card title="Stored File Information" subtitle="Physical storage & integrity details">
            <div className="space-y-4">
              <div className="bg-slate-50 rounded-xl border border-slate-200 p-6 flex flex-col items-center justify-center text-center">
                <div className="w-14 h-14 rounded-2xl bg-brand-50 text-brand-600 flex items-center justify-center mb-3 shadow-sm border border-brand-100">
                  <FileText className="w-7 h-7" />
                </div>
                <p className="text-sm font-bold text-slate-800 break-all">{doc.original_filename}</p>
                <p className="text-xs text-slate-500 font-mono mt-1">{doc.file_type}</p>

                <div className="mt-4 pt-4 border-t border-slate-200/60 w-full flex items-center justify-around text-xs text-slate-600">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">File Size</span>
                    <span className="font-semibold text-slate-800">{formatBytes(doc.file_size_bytes)}</span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Page Count</span>
                    <span className="font-semibold text-slate-800">{doc.ocr_page_count || 1}</span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Status</span>
                    <span className="font-semibold text-brand-600">{doc.status}</span>
                  </div>
                </div>
              </div>

              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-slate-500 flex items-center">
                    <Calendar className="w-3.5 h-3.5 mr-1.5 text-slate-400" />
                    Uploaded At
                  </span>
                  <span className="font-medium text-slate-800">{formatDate(doc.created_at)}</span>
                </div>
                <div className="flex items-center justify-between p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                  <span className="text-slate-500 flex items-center">
                    <HardDrive className="w-3.5 h-3.5 mr-1.5 text-slate-400" />
                    Storage Backend
                  </span>
                  <span className="font-mono text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded text-[11px] font-semibold border border-emerald-200">
                    Local / Protected
                  </span>
                </div>
              </div>
            </div>
          </Card>

          {/* Pipeline Lifecycle Card */}
          <Card
            title="Processing Pipeline Lifecycle"
            subtitle="Current status across intelligence phases"
          >
            <div className="space-y-3">
              <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-lg text-xs text-emerald-800 flex items-start space-x-3">
                <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <p className="font-semibold">Stage 1: Upload & Storage</p>
                  <p className="text-[11px] text-emerald-700 mt-0.5">
                    Binary verified against signature magic bytes and SHA-256 integrity hash.
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  doc.status === 'OCR_COMPLETED' || doc.ocr_raw_text
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : isOCRRunning
                    ? 'bg-brand-50 border-brand-200 text-brand-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {doc.status === 'OCR_COMPLETED' || doc.ocr_raw_text ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : isOCRRunning ? (
                  <Loader2 className="w-4 h-4 text-brand-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 2: OCR & Text Extraction (Phase 6)</p>
                  <p className="text-[11px] mt-0.5">
                    {doc.ocr_raw_text || doc.status === 'OCR_COMPLETED'
                      ? `Extracted by PaddleOCR (${(
                          (doc.ocr_confidence || 0) * 100
                        ).toFixed(1)}% avg confidence, ${doc.ocr_processing_time_ms || 0}ms)`
                      : isOCRRunning
                      ? 'PaddleOCR inference currently running...'
                      : 'Ready for OCR optical character recognition and bounding box mapping.'}
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  layoutResult?.status === 'LAYOUT_COMPLETED' || doc.status === 'LAYOUT_COMPLETED'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : isLayoutRunning
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {layoutResult?.status === 'LAYOUT_COMPLETED' || doc.status === 'LAYOUT_COMPLETED' ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : isLayoutRunning ? (
                  <Loader2 className="w-4 h-4 text-emerald-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 3: Document Layout Analysis (Phase 8)</p>
                  <p className="text-[11px] mt-0.5">
                    {layoutResult
                      ? `Reconstructed reading order (${layoutResult.total_elements} elements, ${layoutResult.total_tables} tables, ${layoutResult.total_key_values} KVs, ${layoutResult.processing_time_ms}ms)`
                      : isLayoutRunning
                      ? 'Reconstructing spatial layout and reading order...'
                      : 'Spatial geometry, table detection, key-value mapping, and structural zoning.'}
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  classificationResult?.status === 'CLASSIFIED' || doc.status === 'CLASSIFIED'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : classificationResult?.status === 'REVIEW_REQUIRED' || doc.status === 'CLASSIFICATION_REVIEW_REQUIRED'
                    ? 'bg-amber-50 border-amber-200 text-amber-800'
                    : isClassifying
                    ? 'bg-indigo-50 border-indigo-200 text-indigo-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {classificationResult?.status === 'CLASSIFIED' || doc.status === 'CLASSIFIED' ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : classificationResult?.status === 'REVIEW_REQUIRED' || doc.status === 'CLASSIFICATION_REVIEW_REQUIRED' ? (
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                ) : isClassifying ? (
                  <Loader2 className="w-4 h-4 text-indigo-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 4: AI Document Classification (Phase 7)</p>
                  <p className="text-[11px] mt-0.5">
                    {classificationResult
                      ? `Classified as ${classificationResult.predicted_class} (${(
                          classificationResult.confidence * 100
                        ).toFixed(1)}% confidence, ${classificationResult.inference_time_ms || 0}ms)`
                      : isClassifying
                      ? 'ML classifier inference running...'
                      : 'Invoice vs. Contract vs. Form categorization with calibrated probabilities.'}
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  extractionResult?.requires_review || doc.status === 'REVIEW_REQUIRED'
                    ? 'bg-amber-50 border-amber-200 text-amber-800'
                    : extractionResult || doc.status === 'EXTRACTION_COMPLETED'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : isExtracting
                    ? 'bg-blue-50 border-blue-200 text-blue-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {extractionResult?.requires_review || doc.status === 'REVIEW_REQUIRED' ? (
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                ) : extractionResult || doc.status === 'EXTRACTION_COMPLETED' ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : isExtracting ? (
                  <Loader2 className="w-4 h-4 text-blue-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 5: Invoice Extraction (Phase 9)</p>
                  <p className="text-[11px] mt-0.5">
                    {extractionResult
                      ? `Extracted ${extractionResult.line_items.length} line items (${(
                          extractionResult.overall_confidence * 100
                        ).toFixed(1)}% overall confidence, ${extractionResult.extraction_latency_ms || 0}ms)`
                      : isExtracting
                      ? 'Invoice information extraction running...'
                      : 'Structured invoice data extraction, line items table, and confidence scoring.'}
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  validationResult?.overall_status === 'PASS'
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : validationResult?.overall_status === 'ERROR'
                    ? 'bg-rose-50 border-rose-200 text-rose-800'
                    : validationResult?.overall_status === 'WARNING' || validationResult?.overall_status === 'REVIEW_REQUIRED'
                    ? 'bg-amber-50 border-amber-200 text-amber-800'
                    : isValidating
                    ? 'bg-blue-50 border-blue-200 text-blue-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {validationResult?.overall_status === 'PASS' ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : validationResult?.overall_status === 'ERROR' ? (
                  <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                ) : validationResult?.overall_status === 'WARNING' || validationResult?.overall_status === 'REVIEW_REQUIRED' ? (
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                ) : isValidating ? (
                  <Loader2 className="w-4 h-4 text-blue-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 6: Validation & Error Detection (Phase 12)</p>
                  <p className="text-[11px] mt-0.5">
                    {validationResult
                      ? `Status: ${validationResult.overall_status} (${validationResult.passed_rules}/${validationResult.total_rules} rules passed, ${validationResult.error_rules} errors, ${validationResult.warning_rules} warnings)`
                      : isValidating
                      ? 'Validating extracted data against deterministic business rules...'
                      : 'Arithmetic reconciliation, chronological checks, and structural consistency.'}
                  </p>
                </div>
              </div>

              <div
                className={`p-3 rounded-lg text-xs flex items-start space-x-3 border ${
                  piiResult?.has_pii && doc.pii_status === 'REVIEW_REQUIRED'
                    ? 'bg-amber-50 border-amber-200 text-amber-800'
                    : piiResult?.has_pii
                    ? 'bg-rose-50 border-rose-200 text-rose-800'
                    : piiResult && !piiResult.has_pii
                    ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    : isDetectingPII
                    ? 'bg-rose-50 border-rose-200 text-rose-800'
                    : 'bg-slate-50 border-slate-200 text-slate-600'
                }`}
              >
                {piiResult?.has_pii && doc.pii_status === 'REVIEW_REQUIRED' ? (
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                ) : piiResult?.has_pii ? (
                  <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                ) : piiResult && !piiResult.has_pii ? (
                  <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : isDetectingPII ? (
                  <Loader2 className="w-4 h-4 text-rose-600 animate-spin shrink-0 mt-0.5" />
                ) : (
                  <Clock className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                )}
                <div>
                  <p className="font-semibold">Stage 7: PII Detection & Redaction (Phase 14)</p>
                  <p className="text-[11px] mt-0.5">
                    {piiResult
                      ? piiResult.has_pii
                        ? `${piiResult.total_detections} PII entities detected across ${Object.keys(piiResult.by_type).join(', ')} (${doc.pii_status || 'DETECTED'})`
                        : 'No PII detected — Document clean of personal identifiers and account numbers.'
                      : isDetectingPII
                      ? 'Scanning multi-modal evidence for personal data and credentials...'
                      : 'Names, emails, phones, IDs, financial accounts, and pixel-burned synthetic redaction.'}
                  </p>
                </div>
              </div>
            </div>
          </Card>
        </div>

        {/* RIGHT SIDE: Classification & OCR Viewers (7 cols) */}
        <div className="lg:col-span-7 space-y-6">
          {/* AI Document Classification (Phase 7) */}
          <Card
            title="AI Document Classification"
            subtitle="Machine learning document categorization (INVOICE, CONTRACT, FORM)"
          >
            {classificationError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{classificationError}</span>
              </div>
            )}

            {!classificationResult && !isClassifying && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <Sparkles className="w-10 h-10 text-indigo-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Classification Run Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'
                    ? 'Please run OCR on this document first. The classification engine requires extracted text.'
                    : 'Click "Classify Document" to run ML inference and classify into Invoice, Contract, or Form.'}
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
                    leftIcon={<Sparkles className="w-3.5 h-3.5" />}
                    onClick={handleClassify}
                    className="bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50"
                  >
                    Classify Document
                  </Button>
                </div>
              </div>
            )}

            {isClassifying && (
              <div className="py-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-indigo-600 animate-spin mb-3" />
                <h4 className="text-sm font-semibold text-slate-800">Running ML Classification...</h4>
                <p className="text-xs text-slate-500 mt-1">
                  Extracting TF-IDF features and computing multinomial class probabilities.
                </p>
              </div>
            )}

            {classificationResult && !isClassifying && (
              <div className="space-y-4">
                {/* Low confidence warning banner */}
                {(classificationResult.status === 'REVIEW_REQUIRED' || classificationResult.confidence < 0.70) && (
                  <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start space-x-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold text-amber-800">Low confidence — human review required</p>
                      <p className="text-amber-700 mt-0.5">
                        The model confidence ({(classificationResult.confidence * 100).toFixed(1)}%) is below the required 70% threshold.
                        This document has been flagged for human verification.
                      </p>
                    </div>
                  </div>
                )}

                {/* Primary Prediction Row */}
                <div className="p-4 rounded-xl bg-slate-50 border border-slate-200/80 flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block tracking-wider">
                      Predicted Document Type
                    </span>
                    <div className="flex items-center space-x-2 mt-1">
                      <span className={`text-xl font-extrabold tracking-tight ${
                        classificationResult.predicted_class === 'INVOICE'
                          ? 'text-blue-700'
                          : classificationResult.predicted_class === 'CONTRACT'
                          ? 'text-purple-700'
                          : classificationResult.predicted_class === 'FORM'
                          ? 'text-emerald-700'
                          : 'text-slate-700'
                      }`}>
                        {classificationResult.predicted_class}
                      </span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        classificationResult.status === 'CLASSIFIED'
                          ? 'bg-emerald-100 text-emerald-800'
                          : 'bg-amber-100 text-amber-800'
                      }`}>
                        {classificationResult.status}
                      </span>
                    </div>
                  </div>

                  <div className="text-right sm:border-l sm:border-slate-200 sm:pl-4">
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Model Confidence</span>
                    <span className={`text-xl font-bold ${
                      classificationResult.confidence >= 0.85
                        ? 'text-emerald-600'
                        : classificationResult.confidence >= 0.70
                        ? 'text-blue-600'
                        : 'text-amber-600'
                    }`}>
                      {(classificationResult.confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                </div>

                {/* Probabilities Breakdown */}
                <div className="p-4 rounded-xl bg-white border border-slate-200 shadow-sm space-y-3">
                  <div className="flex items-center justify-between text-xs font-semibold text-slate-700">
                    <span>Class Probability Distribution</span>
                    <span className="text-[11px] text-slate-400 font-normal">Multinomial Softmax</span>
                  </div>
                  
                  {['INVOICE', 'CONTRACT', 'FORM'].map((cls) => {
                    const prob = classificationResult.probabilities?.[cls] || 0;
                    const pct = Math.round(prob * 1000) / 10;
                    return (
                      <div key={cls} className="space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="font-medium text-slate-700">{cls}</span>
                          <span className="font-mono text-slate-600 font-semibold">{pct.toFixed(1)}%</span>
                        </div>
                        <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
                          <div
                            className={`h-2 rounded-full transition-all duration-500 ${
                              cls === classificationResult.predicted_class
                                ? cls === 'INVOICE'
                                  ? 'bg-blue-600'
                                  : cls === 'CONTRACT'
                                  ? 'bg-purple-600'
                                  : 'bg-emerald-600'
                                : 'bg-slate-300'
                            }`}
                            style={{ width: `${Math.min(Math.max(pct, 1), 100)}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Model Metadata Footer */}
                <div className="grid grid-cols-3 gap-2 bg-slate-50 p-3 rounded-lg border border-slate-200 text-xs">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Model Name</span>
                    <span className="font-semibold text-slate-800 font-mono text-[11px]">
                      {classificationResult.model_name}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Version</span>
                    <span className="font-semibold text-slate-800 font-mono text-[11px]">
                      {classificationResult.model_version}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Inference Time</span>
                    <span className="font-semibold text-slate-800 font-mono text-[11px]">
                      {classificationResult.inference_time_ms ? `${classificationResult.inference_time_ms} ms` : '< 1 ms'}
                    </span>
                  </div>
                </div>
              </div>
            )}
          </Card>

          {/* Invoice Information Extraction (Phase 9) */}
          {(!classificationResult || classificationResult.predicted_class === 'INVOICE' || extractionResult) && (
          <Card
            title="Invoice Information Extraction"
            subtitle="Structured field extraction, line items table, and mathematical validation"
          >
            {extractionError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{extractionError}</span>
              </div>
            )}

            {!extractionResult && !isExtracting && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <Receipt className="w-10 h-10 text-blue-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Invoice Extraction Run Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!classificationResult || classificationResult.predicted_class !== 'INVOICE'
                    ? 'Document must be classified as an INVOICE before running invoice extraction.'
                    : 'Click "Extract Invoice Information" to extract metadata, line items, and monetary totals.'}
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!classificationResult || classificationResult.predicted_class !== 'INVOICE'}
                    leftIcon={<Receipt className="w-3.5 h-3.5" />}
                    onClick={handleExtractInvoice}
                    className="bg-blue-600 hover:bg-blue-700 disabled:opacity-50"
                  >
                    Extract Invoice Information
                  </Button>
                </div>
              </div>
            )}

            {isExtracting && (
              <div className="py-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-blue-600 animate-spin mb-3" />
                <h4 className="text-sm font-semibold text-slate-800">Extracting Invoice Data...</h4>
                <p className="text-xs text-slate-500 mt-1">
                  Parsing metadata, reading spatial tables for line items, and verifying arithmetic consistency.
                </p>
              </div>
            )}

            {extractionResult && !isExtracting && (
              <div className="space-y-4">
                {/* Review Warning or Clean Banner */}
                {extractionResult.requires_review ? (
                  <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start space-x-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold text-amber-800">Review Required — Low confidence or discrepancy detected</p>
                      <ul className="list-disc list-inside mt-1 space-y-0.5 text-amber-700">
                        {extractionResult.review_reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : (
                  <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex items-center justify-between">
                    <div className="flex items-center space-x-2">
                      <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" />
                      <span className="font-semibold text-emerald-800">Extraction Verified — All critical fields pass confidence thresholds</span>
                    </div>
                    <span className="text-[11px] font-mono font-bold text-emerald-700">
                      {(extractionResult.overall_confidence * 100).toFixed(1)}% Confidence
                    </span>
                  </div>
                )}

                {/* Primary Metrics Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 text-xs">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Overall Confidence</span>
                    <span className={`font-bold text-sm block mt-0.5 ${
                      extractionResult.overall_confidence >= 0.85
                        ? 'text-emerald-600'
                        : extractionResult.overall_confidence >= 0.75
                        ? 'text-blue-600'
                        : 'text-amber-600'
                    }`}>
                      {(extractionResult.overall_confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Total Amount</span>
                    <span className="font-bold text-sm text-slate-900 block mt-0.5">
                      {extractionResult.invoice_details?.currency || 'USD'} {extractionResult.invoice_details?.total_amount != null ? extractionResult.invoice_details.total_amount.toLocaleString(undefined, { minimumFractionDigits: 2 }) : 'N/A'}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Line Items</span>
                    <span className="font-semibold text-sm text-slate-800 block mt-0.5">
                      {extractionResult.line_items.length} items
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Latency</span>
                    <span className="font-semibold text-sm text-slate-800 block mt-0.5">
                      {extractionResult.extraction_latency_ms} ms
                    </span>
                  </div>
                </div>

                {/* Tab Switcher */}
                <div className="flex space-x-2 border-b border-slate-200 pb-2">
                  <button
                    onClick={() => setExtractionTab('overview')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      extractionTab === 'overview'
                        ? 'bg-blue-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Overview & Metadata
                  </button>
                  <button
                    onClick={() => setExtractionTab('line_items')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      extractionTab === 'line_items'
                        ? 'bg-blue-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Line Items Table ({extractionResult.line_items.length})
                  </button>
                  <button
                    onClick={() => setExtractionTab('fields')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      extractionTab === 'fields'
                        ? 'bg-blue-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Field Provenance ({extractionResult.extracted_fields.length})
                  </button>
                </div>

                {/* Tab 1: Overview & Metadata */}
                {extractionTab === 'overview' && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      {/* Invoice Number */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Invoice Number</span>
                        <span className="font-semibold text-slate-900 text-sm font-mono mt-0.5 block">
                          {extractionResult.invoice_details?.invoice_number || 'N/A'}
                        </span>
                      </div>
                      {/* Vendor Name */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Vendor Name</span>
                        <span className="font-semibold text-slate-900 text-sm mt-0.5 block">
                          {extractionResult.invoice_details?.vendor_name || 'N/A'}
                        </span>
                        {extractionResult.invoice_details?.vendor_address && (
                          <span className="text-[11px] text-slate-500 mt-0.5 block">
                            {extractionResult.invoice_details.vendor_address}
                          </span>
                        )}
                      </div>
                      {/* Invoice Date */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Invoice Date</span>
                        <span className="font-medium text-slate-900 mt-0.5 block">
                          {extractionResult.invoice_details?.invoice_date ? String(extractionResult.invoice_details.invoice_date) : 'N/A'}
                        </span>
                      </div>
                      {/* Due Date */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Due Date</span>
                        <span className="font-medium text-slate-900 mt-0.5 block">
                          {extractionResult.invoice_details?.due_date ? String(extractionResult.invoice_details.due_date) : 'N/A'}
                        </span>
                      </div>
                      {/* Payment Terms */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Payment Terms</span>
                        <span className="font-medium text-slate-900 mt-0.5 block">
                          {extractionResult.invoice_details?.payment_terms || 'N/A'}
                        </span>
                      </div>
                      {/* Customer Info */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Customer / Bill To</span>
                        <span className="font-medium text-slate-900 mt-0.5 block">
                          {extractionResult.invoice_details?.customer_name || 'N/A'}
                        </span>
                      </div>
                    </div>

                    {/* Monetary Totals Box */}
                    <div className="p-4 rounded-xl bg-slate-900 text-slate-100 shadow-sm border border-slate-800 space-y-2 text-xs">
                      <div className="flex justify-between items-center text-slate-400">
                        <span>Subtotal</span>
                        <span className="font-mono">
                          {extractionResult.invoice_details?.currency} {extractionResult.invoice_details?.subtotal != null ? extractionResult.invoice_details.subtotal.toFixed(2) : '0.00'}
                        </span>
                      </div>
                      <div className="flex justify-between items-center text-slate-400">
                        <span>Tax Amount</span>
                        <span className="font-mono">
                          {extractionResult.invoice_details?.currency} {extractionResult.invoice_details?.tax_amount != null ? extractionResult.invoice_details.tax_amount.toFixed(2) : '0.00'}
                        </span>
                      </div>
                      <div className="border-t border-slate-800 pt-2 flex justify-between items-center font-bold text-sm text-white">
                        <span>Total Amount</span>
                        <span className="font-mono text-emerald-400">
                          {extractionResult.invoice_details?.currency} {extractionResult.invoice_details?.total_amount != null ? extractionResult.invoice_details.total_amount.toFixed(2) : '0.00'}
                        </span>
                      </div>
                    </div>
                  </div>
                )}

                {/* Tab 2: Line Items Table */}
                {extractionTab === 'line_items' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-sm max-h-[380px] overflow-y-auto">
                    {extractionResult.line_items.length === 0 ? (
                      <div className="py-8 text-center text-xs text-slate-500 bg-slate-50">
                        No line items extracted from this invoice.
                      </div>
                    ) : (
                      <table className="min-w-full divide-y divide-slate-200 text-xs">
                        <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                          <tr>
                            <th className="px-3 py-2 text-left w-12">#</th>
                            <th className="px-3 py-2 text-left">Description</th>
                            <th className="px-3 py-2 text-right w-16">Qty</th>
                            <th className="px-3 py-2 text-right w-24">Unit Price</th>
                            <th className="px-3 py-2 text-right w-24">Line Total</th>
                            <th className="px-3 py-2 text-center w-20">Conf</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-100 bg-white">
                          {extractionResult.line_items.map((item, idx) => (
                            <tr key={idx} className="hover:bg-slate-50">
                              <td className="px-3 py-2 font-mono text-slate-400">{item.line_number || idx + 1}</td>
                              <td className="px-3 py-2 font-medium text-slate-800">{item.description}</td>
                              <td className="px-3 py-2 text-right font-mono">{item.quantity}</td>
                              <td className="px-3 py-2 text-right font-mono">
                                {item.unit_price != null ? item.unit_price.toFixed(2) : '-'}
                              </td>
                              <td className="px-3 py-2 text-right font-mono font-semibold text-slate-900">
                                {item.line_total != null ? item.line_total.toFixed(2) : '-'}
                              </td>
                              <td className="px-3 py-2 text-center">
                                <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                  (item.confidence ?? 0.9) >= 0.85
                                    ? 'bg-emerald-50 text-emerald-700'
                                    : 'bg-amber-50 text-amber-700'
                                }`}>
                                  {((item.confidence ?? 0.9) * 100).toFixed(0)}%
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}

                {/* Tab 3: Field Provenance & Explainability */}
                {extractionTab === 'fields' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-sm max-h-[380px] overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 text-left w-36">Field</th>
                          <th className="px-3 py-2 text-left">Parsed Value</th>
                          <th className="px-3 py-2 text-left w-20">Conf</th>
                          <th className="px-3 py-2 text-left w-40">Bounding Box</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {extractionResult.extracted_fields.map((ef) => (
                          <tr key={ef.id || ef.field_name} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-medium text-slate-700 font-mono text-[11px]">
                              {ef.field_name}
                            </td>
                            <td className="px-3 py-2 font-semibold text-slate-900 truncate max-w-xs">
                              {ef.field_value || <span className="text-slate-400 font-normal italic">None</span>}
                            </td>
                            <td className="px-3 py-2">
                              <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                ef.confidence >= 0.85
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : ef.confidence >= 0.75
                                  ? 'bg-blue-50 text-blue-700'
                                  : 'bg-amber-50 text-amber-700'
                              }`}>
                                {(ef.confidence * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500">
                              {ef.bounding_box ? ef.bounding_box : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </Card>
          )}

          {/* Contract Intelligence & Clause Extraction (Phase 10) */}
          {(!classificationResult || classificationResult.predicted_class === 'CONTRACT' || contractResult) && (
          <Card
            title="Contract Intelligence & Clause Extraction"
            subtitle="Parties, effective & expiration dates, commercial terms, risk analysis, and clause intelligence"
          >
            {contractError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{contractError}</span>
              </div>
            )}

            {!contractResult && !isContractExtracting && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <Scale className="w-10 h-10 text-purple-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Contract Intelligence Run Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!classificationResult || classificationResult.predicted_class !== 'CONTRACT'
                    ? 'Document must be classified as a CONTRACT before running contract intelligence extraction.'
                    : 'Click "Extract Contract Intelligence" to identify parties, key dates, commercial commitments, and clause risk levels.'}
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!classificationResult || classificationResult.predicted_class !== 'CONTRACT'}
                    leftIcon={<Scale className="w-3.5 h-3.5" />}
                    onClick={handleExtractContract}
                    className="bg-purple-600 hover:bg-purple-700 disabled:opacity-50"
                  >
                    Extract Contract Intelligence
                  </Button>
                </div>
              </div>
            )}

            {isContractExtracting && (
              <div className="py-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-purple-600 animate-spin mb-3" />
                <h4 className="text-sm font-semibold text-slate-800">Extracting Contract Intelligence...</h4>
                <p className="text-xs text-slate-500 mt-1">
                  Parsing legal parties, resolving dates, scanning termination/liability clauses, and assessing risks.
                </p>
              </div>
            )}

            {contractResult && !isContractExtracting && (
              <div className="space-y-4">
                {/* Review Warning or Clean Banner */}
                {contractResult.requires_review ? (
                  <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start space-x-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-semibold text-amber-800">Contract Review Required — Potential risks or missing terms detected</p>
                      <ul className="list-disc list-inside mt-1 space-y-0.5 text-amber-700">
                        {contractResult.review_reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : (
                  <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-900 text-xs flex items-center justify-between">
                    <div className="flex items-center space-x-2">
                      <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" />
                      <span className="font-semibold text-emerald-800">Contract Intelligence Verified — High confidence extraction across clauses and terms</span>
                    </div>
                    <span className="text-[11px] font-mono font-bold text-emerald-700">
                      {(contractResult.overall_confidence * 100).toFixed(1)}% Confidence
                    </span>
                  </div>
                )}

                {/* Primary Metrics Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 text-xs">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Overall Confidence</span>
                    <span className={`font-bold text-sm block mt-0.5 ${
                      contractResult.overall_confidence >= 0.85
                        ? 'text-emerald-600'
                        : contractResult.overall_confidence >= 0.70
                        ? 'text-purple-600'
                        : 'text-amber-600'
                    }`}>
                      {(contractResult.overall_confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Contract Value</span>
                    <span className="font-bold text-sm text-slate-900 block mt-0.5">
                      {contractResult.contract_details?.contract_value != null
                        ? `${contractResult.contract_details?.currency || 'USD'} ${contractResult.contract_details.contract_value.toLocaleString(undefined, { minimumFractionDigits: 2 })}`
                        : 'Unspecified / N/A'}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Detected Clauses</span>
                    <span className="font-semibold text-sm text-slate-800 block mt-0.5">
                      {contractResult.clauses.length} clauses
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Signature Status</span>
                    <span className={`font-semibold text-sm block mt-0.5 ${
                      contractResult.contract_details?.signature_status === 'SIGNED'
                        ? 'text-emerald-600'
                        : contractResult.contract_details?.signature_status === 'UNSIGNED'
                        ? 'text-rose-600'
                        : 'text-slate-600'
                    }`}>
                      {contractResult.contract_details?.signature_status || 'UNKNOWN'}
                    </span>
                  </div>
                </div>

                {/* Extraction Warnings & Missing Fields Badges */}
                {((contractResult.missing_fields && contractResult.missing_fields.length > 0) || (contractResult.extraction_warnings && contractResult.extraction_warnings.length > 0)) && (
                  <div className="flex flex-wrap gap-1.5 p-2.5 rounded-lg bg-slate-100/70 border border-slate-200 text-xs">
                    {contractResult.missing_fields?.map((mf, i) => (
                      <span key={`mf-${i}`} className="px-2 py-0.5 rounded-md bg-amber-100 text-amber-800 text-[10px] font-medium border border-amber-200">
                        Missing: {mf}
                      </span>
                    ))}
                    {contractResult.extraction_warnings?.map((ew, i) => (
                      <span key={`ew-${i}`} className="px-2 py-0.5 rounded-md bg-rose-100 text-rose-800 text-[10px] font-medium border border-rose-200">
                        Notice: {ew}
                      </span>
                    ))}
                  </div>
                )}

                {/* Tab Switcher */}
                <div className="flex space-x-2 border-b border-slate-200 pb-2">
                  <button
                    onClick={() => setContractTab('overview')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      contractTab === 'overview'
                        ? 'bg-purple-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Overview & Commercial Terms
                  </button>
                  <button
                    onClick={() => setContractTab('clauses')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      contractTab === 'clauses'
                        ? 'bg-purple-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Clauses & Risk Explorer ({contractResult.clauses.length})
                  </button>
                  <button
                    onClick={() => setContractTab('fields')}
                    className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                      contractTab === 'fields'
                        ? 'bg-purple-600 text-white'
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    Field Provenance ({contractResult.extracted_fields.length})
                  </button>
                </div>

                {/* Tab 1: Overview & Commercial Terms */}
                {contractTab === 'overview' && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                      {/* Contract Title & Number */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Contract Title</span>
                        <span className="font-semibold text-slate-900 text-sm mt-0.5 block">
                          {contractResult.contract_details?.contract_title || 'N/A'}
                        </span>
                        <div className="flex items-center space-x-2 mt-1">
                          <span className="text-[11px] font-mono text-slate-500">
                            No: {contractResult.contract_details?.contract_number || 'N/A'}
                          </span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-200 text-slate-700 font-medium">
                            Type: {contractResult.contract_details?.contract_type || 'General'}
                          </span>
                        </div>
                      </div>

                      {/* Contracting Parties */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Contracting Parties</span>
                        {contractResult.parties_detail?.length > 0 ? (
                          <div className="mt-1 space-y-1">
                            {contractResult.parties_detail.map((p, idx) => (
                              <div key={idx} className="flex items-center justify-between text-xs">
                                <span className="font-semibold text-slate-800">{p.name}</span>
                                <span className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-purple-100 text-purple-700 border border-purple-200">
                                  {p.role}
                                </span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <span className="text-slate-500 text-xs italic mt-0.5 block">No structured parties detected</span>
                        )}
                      </div>

                      {/* Key Dates */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Key Dates</span>
                        <div className="grid grid-cols-2 gap-2 mt-1 text-xs">
                          <div>
                            <span className="text-[10px] text-slate-400 block">Effective Date</span>
                            <span className="font-mono font-medium text-slate-800">
                              {contractResult.contract_details?.effective_date || 'N/A'}
                            </span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Expiration Date</span>
                            <span className="font-mono font-medium text-slate-800">
                              {contractResult.contract_details?.expiration_date || 'N/A'}
                            </span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Renewal Date</span>
                            <span className="font-mono font-medium text-slate-800">
                              {contractResult.contract_details?.renewal_date || 'N/A'}
                            </span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Notice Period</span>
                            <span className="font-mono font-medium text-slate-800">
                              {contractResult.contract_details?.notice_period || (contractResult.contract_details?.notice_period_days ? `${contractResult.contract_details.notice_period_days} days` : 'N/A')}
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Legal Venue & Jurisdiction */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Legal Venue & Jurisdiction</span>
                        <div className="mt-1 space-y-1 text-xs">
                          <div>
                            <span className="text-[10px] text-slate-400">Governing Law: </span>
                            <span className="font-medium text-slate-800">{contractResult.contract_details?.governing_law || 'N/A'}</span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400">Jurisdiction: </span>
                            <span className="font-medium text-slate-800">{contractResult.contract_details?.jurisdiction || 'N/A'}</span>
                          </div>
                        </div>
                      </div>

                      {/* Commercial & Payment Terms */}
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-100 sm:col-span-2">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block">Commercial & Payment Terms</span>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 mt-1 text-xs">
                          <div>
                            <span className="text-[10px] text-slate-400 block">Contract Value</span>
                            <span className="font-semibold text-slate-900">
                              {contractResult.contract_details?.contract_value != null ? `${contractResult.contract_details.currency || 'USD'} ${contractResult.contract_details.contract_value.toLocaleString(undefined, { minimumFractionDigits: 2 })}` : 'N/A'}
                            </span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Currency</span>
                            <span className="font-mono text-slate-800">{contractResult.contract_details?.currency || 'USD'}</span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Payment Terms</span>
                            <span className="text-slate-800">{contractResult.contract_details?.payment_terms || 'N/A'}</span>
                          </div>
                          <div>
                            <span className="text-[10px] text-slate-400 block">Payment Frequency</span>
                            <span className="text-slate-800">{contractResult.contract_details?.payment_frequency || 'N/A'}</span>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Summary / Notes */}
                    {contractResult.contract_details?.contract_summary && (
                      <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
                        <span className="text-[10px] uppercase font-bold text-slate-400 block mb-1">Contract Summary</span>
                        <p className="text-slate-700 leading-relaxed">{contractResult.contract_details.contract_summary}</p>
                      </div>
                    )}
                  </div>
                )}

                {/* Tab 2: Clauses & Risk Explorer */}
                {contractTab === 'clauses' && (
                  <div className="space-y-3">
                    {contractResult.clauses.length === 0 ? (
                      <div className="py-8 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-xl bg-slate-50">
                        No standard clauses detected in this contract.
                      </div>
                    ) : (
                      <div className="space-y-3 max-h-[500px] overflow-y-auto pr-1">
                        {contractResult.clauses.map((clause) => (
                          <div
                            key={clause.id || clause.clause_type}
                            className={`p-3.5 rounded-xl border transition-colors ${
                              clause.risk_level === 'HIGH'
                                ? 'border-rose-300 bg-rose-50/30'
                                : clause.risk_level === 'MEDIUM'
                                ? 'border-amber-300 bg-amber-50/30'
                                : 'border-slate-200 bg-white'
                            }`}
                          >
                            <div className="flex items-center justify-between gap-2 mb-2">
                              <div className="flex items-center space-x-2">
                                <span className="font-bold text-xs text-slate-900 tracking-wide uppercase">
                                  {clause.clause_type.replace(/_/g, ' ')}
                                </span>
                                <span
                                  className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                    clause.risk_level === 'HIGH'
                                      ? 'bg-rose-100 text-rose-800 border border-rose-200'
                                      : clause.risk_level === 'MEDIUM'
                                      ? 'bg-amber-100 text-amber-800 border border-amber-200'
                                      : 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                                  }`}
                                >
                                  {clause.risk_level} RISK
                                </span>
                                {clause.requires_human_attention && (
                                  <span className="px-1.5 py-0.5 rounded bg-rose-600 text-white text-[9px] font-bold tracking-wider">
                                    HUMAN ATTENTION
                                  </span>
                                )}
                              </div>
                              <div className="flex items-center space-x-2 text-[10px] text-slate-400 font-mono">
                                <span>Page {clause.page_number}</span>
                                <span>•</span>
                                <span>{(clause.confidence * 100).toFixed(0)}% Conf</span>
                              </div>
                            </div>
                            <p className="text-xs text-slate-700 bg-slate-50/80 p-2.5 rounded-lg border border-slate-200 font-mono leading-relaxed whitespace-pre-wrap">
                              {clause.clause_text}
                            </p>
                            {clause.bounding_box && (
                              <div className="mt-1.5 text-[10px] text-slate-400 font-mono">
                                Coordinates: {clause.bounding_box}
                              </div>
                            )}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Tab 3: Field Provenance */}
                {contractTab === 'fields' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-xs max-h-[460px] overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 text-left">Field Name</th>
                          <th className="px-3 py-2 text-left">Normalized Value</th>
                          <th className="px-3 py-2 text-left">Raw OCR Text</th>
                          <th className="px-3 py-2 text-left w-20">Type</th>
                          <th className="px-3 py-2 text-left w-24">Confidence</th>
                          <th className="px-3 py-2 text-left w-36">Bounding Box</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {contractResult.extracted_fields.map((ef) => (
                          <tr key={ef.id || ef.field_name} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-mono font-medium text-slate-800">{ef.field_name}</td>
                            <td className="px-3 py-2 font-semibold text-purple-950">{ef.field_value || '—'}</td>
                            <td className="px-3 py-2 text-slate-500 font-mono text-[11px] max-w-xs truncate">
                              {ef.raw_value || '—'}
                            </td>
                            <td className="px-3 py-2 text-slate-400 font-mono text-[10px] uppercase">{ef.data_type}</td>
                            <td className="px-3 py-2">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                ef.confidence >= 0.85
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : ef.confidence >= 0.70
                                  ? 'bg-purple-50 text-purple-700'
                                  : 'bg-amber-50 text-amber-700'
                              }`}>
                                {(ef.confidence * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500">
                              {ef.bounding_box ? ef.bounding_box : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </Card>
          )}

          {/* Form Information Extraction (Phase 11) */}
          {(!classificationResult || classificationResult.predicted_class === 'FORM' || formResult) && (
          <Card
            title="Form Information Extraction & Completion Intelligence"
            subtitle="Extracted metadata, individual & organization entities, structured field-value mappings, and completion verification"
          >
            {formError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{formError}</span>
              </div>
            )}

            {!formResult && !isFormExtracting && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <FileText className="w-10 h-10 text-teal-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Form Information Extracted Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!ocrResult && !doc.ocr_raw_text
                    ? 'Please run OCR on this document first.'
                    : 'Click "Extract Form" to detect form metadata, person/organization entities, structured fields, and completion status.'}
                </p>
                <div className="mt-4">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={!ocrResult && !doc.ocr_raw_text}
                    onClick={handleExtractForm}
                    leftIcon={<Play className="w-3.5 h-3.5" />}
                    className="bg-teal-600 hover:bg-teal-700"
                  >
                    Extract Form Information
                  </Button>
                </div>
              </div>
            )}

            {isFormExtracting && (
              <div className="py-12 text-center">
                <Loader2 className="w-8 h-8 text-teal-600 animate-spin mx-auto mb-3" />
                <p className="text-sm font-medium text-slate-700">Extracting form fields and analyzing completion...</p>
                <p className="text-xs text-slate-400 mt-1">Evaluating key-values, adjacent lines, checkboxes, and metadata</p>
              </div>
            )}

            {formResult && !isFormExtracting && (
              <div className="space-y-4">
                {/* Review Alert Banner */}
                {formResult.requires_review ? (
                  <div className="mb-2 p-3 bg-amber-50 border border-amber-200 rounded-xl flex items-start space-x-2 text-xs text-amber-900">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div className="flex-1">
                      <span className="font-semibold text-amber-800">Form Review Flagged:</span>
                      <ul className="list-disc list-inside mt-1 space-y-0.5 text-amber-700">
                        {formResult.review_reasons.map((r, i) => (
                          <li key={i}>{r}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                ) : (
                  <div className="mb-2 p-2.5 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center space-x-2 text-xs text-emerald-800">
                    <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span>Form extraction verified and marked COMPLETE ({(formResult.overall_confidence * 100).toFixed(1)}% confidence).</span>
                  </div>
                )}

                {/* KPI Summary Grid */}
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Completion Status</span>
                    <div className="mt-1 flex items-center space-x-1.5">
                      <span className={`px-2 py-0.5 rounded text-xs font-bold ${
                        formResult.completion_status === 'COMPLETE'
                          ? 'bg-emerald-100 text-emerald-800'
                          : formResult.completion_status === 'INCOMPLETE'
                          ? 'bg-amber-100 text-amber-800'
                          : formResult.completion_status === 'NEEDS_REVIEW'
                          ? 'bg-orange-100 text-orange-800'
                          : 'bg-rose-100 text-rose-800'
                      }`}>
                        {formResult.completion_status}
                      </span>
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Extraction Confidence</span>
                    <div className="text-sm font-bold text-slate-800 mt-1">
                      {(formResult.overall_confidence * 100).toFixed(1)}%
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Structured Fields</span>
                    <div className="text-sm font-bold text-teal-700 mt-1">
                      {formResult.structured_fields.length} detected
                    </div>
                  </div>
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Form Type</span>
                    <div className="text-xs font-semibold text-slate-800 mt-1 truncate">
                      {formResult.form_details?.form_type || 'GENERAL_FORM'}
                    </div>
                  </div>
                </div>

                {/* Warnings / Missing Badges */}
                {((formResult.missing_fields && formResult.missing_fields.length > 0) ||
                  (formResult.unreadable_fields && formResult.unreadable_fields.length > 0) ||
                  (formResult.extraction_warnings && formResult.extraction_warnings.length > 0)) && (
                  <div className="p-2.5 bg-slate-50 rounded-xl border border-slate-200 flex flex-wrap gap-1.5 text-xs">
                    {formResult.missing_fields?.map((mf, i) => (
                      <span key={`mf-${i}`} className="px-2 py-0.5 rounded bg-amber-100 text-amber-800 font-mono text-[10px]">
                        Missing: {mf}
                      </span>
                    ))}
                    {formResult.unreadable_fields?.map((uf, i) => (
                      <span key={`uf-${i}`} className="px-2 py-0.5 rounded bg-rose-100 text-rose-800 font-mono text-[10px]">
                        Unreadable: {uf}
                      </span>
                    ))}
                    {formResult.extraction_warnings?.map((ew, i) => (
                      <span key={`ew-${i}`} className="px-2 py-0.5 rounded bg-blue-100 text-blue-800 font-mono text-[10px]">
                        {ew}
                      </span>
                    ))}
                  </div>
                )}

                {/* Tabs */}
                <div className="flex border-b border-slate-200 space-x-6 text-xs font-medium">
                  <button
                    onClick={() => setFormTab('overview')}
                    className={`pb-2 border-b-2 transition-colors ${
                      formTab === 'overview'
                        ? 'border-teal-600 text-teal-700 font-semibold'
                        : 'border-transparent text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    Overview & Entities
                  </button>
                  <button
                    onClick={() => setFormTab('fields')}
                    className={`pb-2 border-b-2 transition-colors ${
                      formTab === 'fields'
                        ? 'border-teal-600 text-teal-700 font-semibold'
                        : 'border-transparent text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    Structured Form Fields ({formResult.structured_fields.length})
                  </button>
                  <button
                    onClick={() => setFormTab('provenance')}
                    className={`pb-2 border-b-2 transition-colors ${
                      formTab === 'provenance'
                        ? 'border-teal-600 text-teal-700 font-semibold'
                        : 'border-transparent text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    Field Provenance ({formResult.extracted_fields.length})
                  </button>
                </div>

                {/* Tab 1: Overview & Entities */}
                {formTab === 'overview' && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                    <div className="p-3 bg-white border border-slate-200 rounded-xl space-y-2">
                      <h4 className="font-semibold text-slate-700 border-b border-slate-100 pb-1 flex items-center space-x-1.5">
                        <FileText className="w-3.5 h-3.5 text-teal-600" />
                        <span>Form Metadata</span>
                      </h4>
                      <div className="space-y-1">
                        <div><span className="text-slate-400">Form Name:</span> <span className="font-semibold text-slate-800">{formResult.form_details?.form_name || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Form Number:</span> <span className="font-mono text-slate-700">{formResult.form_details?.form_number || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Reference #:</span> <span className="font-mono text-slate-700">{formResult.form_details?.reference_number || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Form Date:</span> <span className="text-slate-700">{formResult.form_details?.form_date || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Submission Deadline:</span> <span className="text-slate-700">{formResult.form_details?.submission_deadline || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Organization:</span> <span className="font-medium text-slate-800">{formResult.form_details?.organization_name || 'N/A'}</span></div>
                      </div>
                    </div>

                    <div className="p-3 bg-white border border-slate-200 rounded-xl space-y-2">
                      <h4 className="font-semibold text-slate-700 border-b border-slate-100 pb-1 flex items-center space-x-1.5">
                        <Users className="w-3.5 h-3.5 text-teal-600" />
                        <span>Person & Organization Details</span>
                      </h4>
                      <div className="space-y-1">
                        <div><span className="text-slate-400">Person Name:</span> <span className="font-semibold text-slate-800">{formResult.form_details?.person_name || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Email:</span> <span className="font-mono text-slate-700">{formResult.form_details?.email || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Phone:</span> <span className="font-mono text-slate-700">{formResult.form_details?.phone || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Department:</span> <span className="text-slate-700">{formResult.form_details?.department || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Designation:</span> <span className="text-slate-700">{formResult.form_details?.designation || 'N/A'}</span></div>
                        <div><span className="text-slate-400">Address:</span> <span className="text-slate-700">{formResult.form_details?.address || 'N/A'}</span></div>
                      </div>
                    </div>
                  </div>
                )}

                {/* Tab 2: Structured Form Fields Table */}
                {formTab === 'fields' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-xs max-h-[460px] overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 text-left">Field Label</th>
                          <th className="px-3 py-2 text-left">Value</th>
                          <th className="px-3 py-2 text-left w-20">Type</th>
                          <th className="px-3 py-2 text-left w-20">Req</th>
                          <th className="px-3 py-2 text-left w-24">Status</th>
                          <th className="px-3 py-2 text-left w-28">Method</th>
                          <th className="px-3 py-2 text-left w-20">Conf</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {formResult.structured_fields.map((sf, idx) => (
                          <tr key={idx} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-medium text-slate-800">
                              {sf.field_label}
                              {sf.is_required && <span className="text-rose-500 font-bold ml-1">*</span>}
                            </td>
                            <td className="px-3 py-2 font-semibold text-teal-950">
                              {sf.field_value !== null && sf.field_value !== undefined ? sf.field_value : <span className="text-slate-400 italic">EMPTY</span>}
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500 uppercase">{sf.field_type}</td>
                            <td className="px-3 py-2">
                              {sf.is_required ? (
                                <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-rose-50 text-rose-700">YES</span>
                              ) : (
                                <span className="text-slate-400 text-[10px]">No</span>
                              )}
                            </td>
                            <td className="px-3 py-2">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                sf.completion_status === 'FILLED'
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : sf.completion_status === 'EMPTY'
                                  ? 'bg-amber-50 text-amber-700'
                                  : sf.completion_status === 'UNREADABLE'
                                  ? 'bg-rose-50 text-rose-700'
                                  : 'bg-orange-50 text-orange-700'
                              }`}>
                                {sf.completion_status}
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-400">{sf.extraction_method}</td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-600">
                              {(sf.confidence * 100).toFixed(0)}%
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {/* Tab 3: Field Provenance */}
                {formTab === 'provenance' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-xs max-h-[460px] overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 text-left">Field Name</th>
                          <th className="px-3 py-2 text-left">Normalized Value</th>
                          <th className="px-3 py-2 text-left">Raw OCR Text</th>
                          <th className="px-3 py-2 text-left w-20">Type</th>
                          <th className="px-3 py-2 text-left w-24">Confidence</th>
                          <th className="px-3 py-2 text-left w-36">Bounding Box</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {formResult.extracted_fields.map((ef) => (
                          <tr key={ef.id || ef.field_name} className="hover:bg-slate-50">
                            <td className="px-3 py-2 font-mono font-medium text-slate-800">{ef.field_name}</td>
                            <td className="px-3 py-2 font-semibold text-teal-950">{ef.field_value || '—'}</td>
                            <td className="px-3 py-2 text-slate-500 font-mono text-[11px] max-w-xs truncate">
                              {ef.raw_value || '—'}
                            </td>
                            <td className="px-3 py-2 text-slate-400 font-mono text-[10px] uppercase">{ef.data_type}</td>
                            <td className="px-3 py-2">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                ef.confidence >= 0.85
                                  ? 'bg-emerald-50 text-emerald-700'
                                  : ef.confidence >= 0.70
                                  ? 'bg-teal-50 text-teal-700'
                                  : 'bg-amber-50 text-amber-700'
                              }`}>
                                {(ef.confidence * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500">
                              {ef.bounding_box ? ef.bounding_box : 'N/A'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </Card>
          )}

          {/* Cross-Document Validation & Error Detection (Phase 12) */}
          <Card
            title="Cross-Document Validation & Error Detection"
            subtitle="Automated consistency verification, arithmetic reconciliation & chronological timeline integrity (Phase 12)"
          >
            {validationError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{validationError}</span>
              </div>
            )}

            {!validationResult && !isValidating && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <ShieldCheck className="w-10 h-10 text-indigo-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Validation Evaluated Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!extractionResult && !contractResult && !formResult
                    ? 'Please run information extraction on this document first (Invoice, Contract, or Form) before triggering validation.'
                    : 'Click "Run Validation" to evaluate arithmetic consistency, date timelines, required field completeness, and structural logic against Rule Set v1.0.0.'}
                </p>
                <div className="mt-4 flex items-center justify-center space-x-2">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={!extractionResult && !contractResult && !formResult}
                    onClick={handleValidateDocument}
                    leftIcon={<Play className="w-3.5 h-3.5" />}
                    className="bg-indigo-600 hover:bg-indigo-700 text-white"
                  >
                    Run Validation
                  </Button>
                </div>
              </div>
            )}

            {isValidating && (
              <div className="py-12 text-center">
                <Loader2 className="w-8 h-8 text-indigo-600 animate-spin mx-auto mb-3" />
                <p className="text-sm font-medium text-slate-700">Evaluating deterministic business rules & cross-field integrity...</p>
                <p className="text-xs text-slate-400 mt-1">Checking decimal arithmetic, date chronologies, required fields, and risk indicators</p>
              </div>
            )}

            {validationResult && !isValidating && (
              <div className="space-y-4">
                {/* Header Action Bar */}
                <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-slate-50 border border-slate-200 rounded-xl">
                  <div className="flex items-center space-x-2">
                    <span className="text-xs font-semibold text-slate-700">Evaluated Type:</span>
                    <Badge variant="neutral">
                      {validationResult.document_type}
                    </Badge>
                    <span className="text-slate-300">|</span>
                    <span className="text-xs text-slate-500 font-mono">
                      Run: {validationResult.run_id}
                    </span>
                    <span className="text-slate-300">|</span>
                    <span className="text-xs text-slate-500">
                      v{validationResult.rule_set_version}
                    </span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={handleToggleValidationHistory}
                      leftIcon={<History className="w-3.5 h-3.5" />}
                    >
                      {showValidationHistory ? 'Hide History' : 'History'}
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={handleValidateDocument}
                      leftIcon={<ShieldCheck className="w-3.5 h-3.5" />}
                      className="bg-indigo-600 hover:bg-indigo-700 text-white"
                    >
                      Re-run Validation
                    </Button>
                  </div>
                </div>

                {/* Validation Status Banner */}
                {validationResult.overall_status === 'PASS' ? (
                  <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center space-x-2 text-xs text-emerald-800">
                    <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span className="font-semibold">All Validation Checks Passed:</span>
                    <span>No arithmetic errors, chronological conflicts, or missing required fields detected.</span>
                  </div>
                ) : validationResult.overall_status === 'ERROR' ? (
                  <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl flex items-start space-x-2 text-xs text-rose-800">
                    <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold">Validation Errors Detected ({validationResult.error_rules}):</span>
                      <p className="mt-0.5 text-rose-700">Deterministic discrepancies found. Manual review or correction required before final approval.</p>
                    </div>
                  </div>
                ) : (
                  <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl flex items-start space-x-2 text-xs text-amber-800">
                    <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                    <div>
                      <span className="font-semibold">Review Recommended ({validationResult.warning_rules + validationResult.review_required_rules} flags):</span>
                      <p className="mt-0.5 text-amber-700">Non-fatal discrepancy, credit note adjustment, or informational risk indicator detected.</p>
                    </div>
                  </div>
                )}

                {/* KPI Metrics Summary Grid */}
                <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">Total Rules</span>
                    <p className="text-xl font-bold text-slate-900 mt-1">{validationResult.total_rules}</p>
                    <span className="text-[10px] text-slate-500">Evaluated</span>
                  </div>
                  <div className="p-3 bg-emerald-50/50 border border-emerald-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700">Passed</span>
                    <p className="text-xl font-bold text-emerald-600 mt-1">{validationResult.passed_rules}</p>
                    <span className="text-[10px] text-emerald-600">Zero issues</span>
                  </div>
                  <div className="p-3 bg-amber-50/50 border border-amber-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-amber-700">Warnings</span>
                    <p className="text-xl font-bold text-amber-600 mt-1">{validationResult.warning_rules}</p>
                    <span className="text-[10px] text-amber-600">Non-fatal</span>
                  </div>
                  <div className="p-3 bg-orange-50/50 border border-orange-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-orange-700">Review Required</span>
                    <p className="text-xl font-bold text-orange-600 mt-1">{validationResult.review_required_rules}</p>
                    <span className="text-[10px] text-orange-600">Human review</span>
                  </div>
                  <div className="p-3 bg-rose-50/50 border border-rose-200 rounded-xl">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-rose-700">Errors</span>
                    <p className="text-xl font-bold text-rose-600 mt-1">{validationResult.error_rules}</p>
                    <span className="text-[10px] text-rose-600">Deterministic</span>
                  </div>
                </div>

                {/* Optional Validation History Expandable Panel */}
                {showValidationHistory && (
                  <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl space-y-2">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-semibold text-slate-700 flex items-center">
                        <History className="w-3.5 h-3.5 mr-1 text-slate-500" />
                        Historical Validation Executions
                      </span>
                      <span className="text-[11px] text-slate-500">{validationHistory.length} recorded runs</span>
                    </div>
                    {validationHistory.length === 0 ? (
                      <p className="text-xs text-slate-500 italic">No prior runs recorded.</p>
                    ) : (
                      <div className="max-h-48 overflow-y-auto space-y-1.5">
                        {validationHistory.map((run) => (
                          <div
                            key={run.run_id}
                            className={`p-2 rounded-lg text-xs flex items-center justify-between border ${
                              run.run_id === validationResult.run_id
                                ? 'bg-indigo-50 border-indigo-200'
                                : 'bg-white border-slate-200'
                            }`}
                          >
                            <div className="flex items-center space-x-2">
                              <span className="font-mono text-[11px] text-slate-700">{run.run_id}</span>
                              <span
                                className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                  run.overall_status === 'PASS'
                                    ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                                    : run.overall_status === 'ERROR'
                                    ? 'bg-rose-100 text-rose-800 border border-rose-200'
                                    : 'bg-amber-100 text-amber-800 border border-amber-200'
                                }`}
                              >
                                {run.overall_status}
                              </span>
                              {run.run_id === validationResult.run_id && (
                                <span className="text-[10px] bg-indigo-100 text-indigo-700 px-1.5 py-0.2 rounded font-medium">
                                  Current
                                </span>
                              )}
                            </div>
                            <div className="flex items-center space-x-3 text-[11px] text-slate-500">
                              <span>Passed: {run.passed_rules}/{run.total_rules}</span>
                              <span>Errors: {run.error_rules}</span>
                              <span>{formatDate(run.created_at)}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Filter Tabs */}
                <div className="flex items-center space-x-2 border-b border-slate-200 pb-2">
                  <span className="text-xs font-semibold text-slate-600 mr-1">Filter Rules:</span>
                  {(
                    [
                      { key: 'ALL', label: `All (${validationResult.total_rules})` },
                      { key: 'ERROR', label: `Errors (${validationResult.error_rules})` },
                      { key: 'WARNING', label: `Warnings (${validationResult.warning_rules})` },
                      { key: 'REVIEW_REQUIRED', label: `Review Required (${validationResult.review_required_rules})` },
                      { key: 'PASS', label: `Passed (${validationResult.passed_rules})` },
                    ] as const
                  ).map((tab) => (
                    <button
                      key={tab.key}
                      onClick={() => setValidationFilter(tab.key)}
                      className={`px-3 py-1 text-xs rounded-lg font-medium transition-colors ${
                        validationFilter === tab.key
                          ? 'bg-slate-900 text-white shadow-sm'
                          : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                {/* Rule Execution Items List */}
                <div className="space-y-2.5">
                  {validationResult.results
                    .filter((r) => validationFilter === 'ALL' || r.status === validationFilter)
                    .map((item, idx) => (
                      <div
                        key={item.rule_id || idx}
                        className={`p-3 rounded-xl border text-xs transition-colors ${
                          item.status === 'ERROR'
                            ? 'bg-rose-50/40 border-rose-200'
                            : item.status === 'WARNING'
                            ? 'bg-amber-50/40 border-amber-200'
                            : item.status === 'REVIEW_REQUIRED'
                            ? 'bg-orange-50/40 border-orange-200'
                            : 'bg-emerald-50/30 border-emerald-200'
                        }`}
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1 mb-1.5">
                          <div className="flex items-center space-x-2">
                            <span className="font-mono font-bold text-slate-800 text-[11px]">
                              {item.rule_id}
                            </span>
                            <span
                              className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                item.status === 'PASS'
                                  ? 'bg-emerald-100 text-emerald-800 border border-emerald-200'
                                  : item.status === 'ERROR'
                                  ? 'bg-rose-100 text-rose-800 border border-rose-200'
                                  : 'bg-amber-100 text-amber-800 border border-amber-200'
                              }`}
                            >
                              {item.status}
                            </span>
                            <span
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wider ${
                                item.severity === 'CRITICAL'
                                  ? 'bg-rose-100 text-rose-800 border border-rose-200'
                                  : item.severity === 'HIGH'
                                  ? 'bg-orange-100 text-orange-800 border border-orange-200'
                                  : item.severity === 'MEDIUM'
                                  ? 'bg-amber-100 text-amber-800 border border-amber-200'
                                  : 'bg-slate-100 text-slate-600 border border-slate-200'
                              }`}
                            >
                              {item.severity}
                            </span>
                            <span className="px-2 py-0.5 bg-white border border-slate-200 text-slate-600 rounded text-[10px] font-mono">
                              {item.validation_type}
                            </span>
                          </div>

                          {item.affected_fields && item.affected_fields.length > 0 && (
                            <div className="flex items-center space-x-1">
                              <span className="text-[10px] text-slate-400">Fields:</span>
                              {item.affected_fields.map((f, fi) => (
                                <span
                                  key={fi}
                                  className="px-1.5 py-0.5 bg-slate-100 text-slate-700 rounded text-[10px] font-mono"
                                >
                                  {f}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>

                        <p className="text-slate-800 font-medium leading-relaxed">{item.message}</p>

                        {((item.observed_value !== undefined && item.observed_value !== null) ||
                          (item.expected_value !== undefined && item.expected_value !== null) ||
                          item.evidence) && (
                          <div className="mt-2 p-2 bg-white/80 border border-slate-200 rounded-lg text-[11px] grid grid-cols-1 md:grid-cols-2 gap-2 text-slate-600">
                            {item.observed_value !== null && item.observed_value !== undefined && (
                              <div>
                                <span className="font-semibold text-slate-500">Observed: </span>
                                <span className="font-mono text-slate-800">{item.observed_value}</span>
                              </div>
                            )}
                            {item.expected_value !== null && item.expected_value !== undefined && (
                              <div>
                                <span className="font-semibold text-slate-500">Expected: </span>
                                <span className="font-mono text-slate-800">{item.expected_value}</span>
                              </div>
                            )}
                            {item.evidence && (
                              <div className="md:col-span-2">
                                <span className="font-semibold text-slate-500">Evidence: </span>
                                <span className="text-slate-700">{item.evidence}</span>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  {validationResult.results.filter(
                    (r) => validationFilter === 'ALL' || r.status === validationFilter
                  ).length === 0 && (
                    <p className="text-xs text-slate-400 py-3 text-center italic">
                      No validation rules match filter '{validationFilter}'.
                    </p>
                  )}
                </div>
              </div>
            )}
          </Card>

          {/* Stage 7: PII Detection & Synthetic Redaction (Phase 14) */}
          <Card
            title="PII Detection & Synthetic Redaction"
            subtitle="Modular entity discovery (names, contacts, IDs, financial accounts), spatial bounding boxes & synthetic redaction (Phase 14)"
          >
            {piiError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{piiError}</span>
              </div>
            )}

            {!piiResult && !isDetectingPII && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <ShieldAlert className="w-10 h-10 text-rose-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No PII Detection Executed Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  Scan multi-modal evidence across raw OCR tokens and domain fields to detect personal names, emails, phone numbers, postal addresses, SSN/PAN/Aadhaar IDs, and bank/card numbers.
                </p>
                <div className="mt-4 flex items-center justify-center space-x-2">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
                    onClick={handleDetectPII}
                    leftIcon={<Play className="w-3.5 h-3.5" />}
                    className="bg-rose-600 hover:bg-rose-700 text-white"
                  >
                    Scan Document for PII
                  </Button>
                </div>
              </div>
            )}

            {isDetectingPII && (
              <div className="py-12 text-center">
                <Loader2 className="w-8 h-8 text-rose-600 animate-spin mx-auto mb-3" />
                <p className="text-sm font-medium text-slate-700">Executing Multi-Category PII Detection Suite...</p>
                <p className="text-xs text-slate-400 mt-1">Evaluating regex patterns, Luhn algorithms, contextual prefixes, and token bounding boxes</p>
              </div>
            )}

            {piiResult && !isDetectingPII && (
              <div className="space-y-4">
                {/* Header Action Bar */}
                <div className="flex flex-wrap items-center justify-between gap-2 p-3 bg-slate-50 border border-slate-200 rounded-xl">
                  <div className="flex items-center space-x-2">
                    <span className="text-xs font-semibold text-slate-700">Findings:</span>
                    <Badge statusValue={piiResult.has_pii ? 'REVIEW_REQUIRED' : 'APPROVED'}>
                      {piiResult.total_detections} detected
                    </Badge>
                    <span className="text-slate-300">|</span>
                    <span className="text-xs text-slate-500 font-mono">
                      Status: {doc.pii_status || (piiResult.has_pii ? 'DETECTED' : 'CLEAN')}
                    </span>
                  </div>
                  <div className="flex items-center space-x-2">
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={handleToggleSanitizedPreview}
                      leftIcon={<Eye className="w-3.5 h-3.5" />}
                    >
                      {showSanitizedText ? 'Hide Sanitized Text' : 'Sanitized Preview'}
                    </Button>
                    <Button
                      size="sm"
                      variant="secondary"
                      isLoading={isRedacting}
                      onClick={handleGenerateRedaction}
                      leftIcon={<Lock className="w-3.5 h-3.5 text-rose-600" />}
                      className="border-rose-200 bg-rose-50 text-rose-700 hover:bg-rose-100"
                    >
                      Generate Redacted File
                    </Button>
                    {(doc.redacted_file_path || redactedResult) && (
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={handleDownloadRedacted}
                        leftIcon={<Download className="w-3.5 h-3.5" />}
                        className="bg-slate-900 hover:bg-slate-800 text-white"
                      >
                        Download Redacted
                      </Button>
                    )}
                    <Button
                      size="sm"
                      variant="outline"
                      onClick={handleDetectPII}
                      leftIcon={<ShieldAlert className="w-3.5 h-3.5" />}
                    >
                      Re-scan
                    </Button>
                  </div>
                </div>

                {/* Status Banners */}
                {piiResult.has_pii ? (
                  <div className="p-3 bg-rose-50/70 border border-rose-200 rounded-xl text-xs space-y-1.5">
                    <div className="flex items-center justify-between">
                      <div className="flex items-center space-x-2">
                        <ShieldAlert className="w-4 h-4 text-rose-600 shrink-0" />
                        <span className="font-semibold text-rose-800">
                          PII Entities Detected ({piiResult.total_detections} findings across document)
                        </span>
                      </div>
                      <span className="text-[10px] font-mono text-rose-600 uppercase font-bold">
                        Original Document Preserved 100% Unmodified
                      </span>
                    </div>
                    {/* Category Count Chips */}
                    <div className="flex flex-wrap gap-1.5 pt-1">
                      {Object.entries(piiResult.by_type).map(([cat, count]) => (
                        <span
                          key={cat}
                          className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-rose-100 text-rose-800 border border-rose-200"
                        >
                          {cat}: {count}
                        </span>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center space-x-2 text-xs text-emerald-800">
                    <CheckCircle className="w-4 h-4 text-emerald-600 shrink-0" />
                    <span className="font-semibold">Document Clean:</span>
                    <span>No personal identifiers, telephone contacts, or payment credentials discovered.</span>
                  </div>
                )}

                {/* Redacted Artifact Details Banner */}
                {redactedResult && (
                  <div className={`p-3 rounded-xl border text-xs space-y-1 ${
                    redactedResult.is_fully_redacted
                      ? 'bg-emerald-50/60 border-emerald-200 text-emerald-900'
                      : 'bg-amber-50/80 border-amber-200 text-amber-900'
                  }`}>
                    <div className="flex items-center justify-between">
                      <span className="font-semibold flex items-center space-x-1.5">
                        <Lock className="w-3.5 h-3.5" />
                        <span>Redacted Output: {redactedResult.redacted_filename}</span>
                      </span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                        redactedResult.is_fully_redacted
                          ? 'bg-emerald-200/80 text-emerald-900'
                          : 'bg-amber-200/80 text-amber-900'
                      }`}>
                        {redactedResult.is_fully_redacted ? '100% Fully Redacted & Flattened' : 'Partial Redaction / Review Required'}
                      </span>
                    </div>
                    {redactedResult.warnings.length > 0 && (
                      <div className="pt-1 text-[11px] text-amber-700">
                        <span className="font-bold">Warnings:</span>
                        <ul className="list-disc list-inside mt-0.5">
                          {redactedResult.warnings.map((w, wi) => (
                            <li key={wi}>{w}</li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}

                {/* Collapsible Sanitized Plaintext Preview */}
                {showSanitizedText && sanitizedPreview && (
                  <div className="p-3.5 bg-slate-900 text-slate-100 rounded-xl border border-slate-800 space-y-2">
                    <div className="flex items-center justify-between text-xs pb-1 border-b border-slate-800">
                      <span className="font-semibold text-slate-300">Sanitized Text Stream Preview:</span>
                      <span className="text-[10px] text-slate-400 font-mono">Sensitive strings replaced with typed tokens</span>
                    </div>
                    <pre className="font-mono text-xs whitespace-pre-wrap leading-relaxed max-h-48 overflow-y-auto text-emerald-300">
                      {sanitizedPreview}
                    </pre>
                  </div>
                )}

                {/* Findings Table Filter Bar */}
                <div className="flex items-center space-x-2 border-b border-slate-200 pb-2">
                  <span className="text-xs font-semibold text-slate-600 mr-1">Filter Status:</span>
                  {(['ALL', 'DETECTED', 'UNCERTAIN', 'CONFIRMED', 'FALSE_POSITIVE'] as const).map((st) => (
                    <button
                      key={st}
                      onClick={() => setPiiTabFilter(st)}
                      className={`px-2.5 py-1 text-xs rounded-lg font-medium transition-colors ${
                        piiTabFilter === st
                          ? 'bg-slate-900 text-white shadow-sm'
                          : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                      }`}
                    >
                      {st}
                    </button>
                  ))}
                </div>

                {/* Findings Table */}
                <div className="border border-slate-200 rounded-xl overflow-hidden shadow-sm max-h-[420px] overflow-y-auto">
                  <table className="min-w-full divide-y divide-slate-200 text-xs">
                    <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                      <tr>
                        <th className="px-3 py-2 text-left w-10">#</th>
                        <th className="px-3 py-2 text-left w-24">Category</th>
                        <th className="px-3 py-2 text-left">Entity Text / Mask</th>
                        <th className="px-3 py-2 text-left w-20">Confidence</th>
                        <th className="px-3 py-2 text-left w-24">Method</th>
                        <th className="px-3 py-2 text-left w-36">Bounding Box</th>
                        <th className="px-3 py-2 text-left w-24">Status</th>
                        <th className="px-3 py-2 text-right w-28">Action</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {piiResult.items
                        .filter((item) => piiTabFilter === 'ALL' || item.status === piiTabFilter)
                        .map((item, idx) => (
                          <tr key={item.id || idx} className={`hover:bg-slate-50 ${item.status === 'FALSE_POSITIVE' ? 'opacity-50' : ''}`}>
                            <td className="px-3 py-2 text-slate-400 font-mono">{idx + 1}</td>
                            <td className="px-3 py-2">
                              <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-800 border border-slate-200">
                                {item.pii_type}
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono font-medium text-slate-900">
                              {item.original_text}
                            </td>
                            <td className="px-3 py-2">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                item.confidence >= 0.85
                                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                  : item.confidence >= 0.70
                                  ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                  : 'bg-rose-50 text-rose-700 border border-rose-200'
                              }`}>
                                {(item.confidence * 100).toFixed(0)}%
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500 uppercase">
                              {item.detection_method}
                            </td>
                            <td className="px-3 py-2 font-mono text-[10px] text-slate-500">
                              {item.bounding_box ? `[${item.bounding_box.map((n) => Math.round(n)).join(', ')}]` : (
                                <span className="text-amber-600 font-sans italic">None (Unmapped)</span>
                              )}
                            </td>
                            <td className="px-3 py-2">
                              <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                item.status === 'CONFIRMED'
                                  ? 'bg-blue-100 text-blue-800'
                                  : item.status === 'FALSE_POSITIVE'
                                  ? 'bg-slate-200 text-slate-600 line-through'
                                  : item.status === 'UNCERTAIN'
                                  ? 'bg-amber-100 text-amber-800'
                                  : 'bg-rose-100 text-rose-800'
                              }`}>
                                {item.status}
                              </span>
                            </td>
                            <td className="px-3 py-2 text-right">
                              <button
                                onClick={() => handleTogglePIIStatus(item)}
                                className={`text-[11px] font-semibold px-2 py-0.5 rounded transition-colors ${
                                  item.status === 'FALSE_POSITIVE'
                                    ? 'bg-emerald-50 text-emerald-700 hover:bg-emerald-100'
                                    : 'bg-rose-50 text-rose-700 hover:bg-rose-100'
                                }`}
                              >
                                {item.status === 'FALSE_POSITIVE' ? 'Restore' : 'False Pos'}
                              </button>
                            </td>
                          </tr>
                        ))}
                      {piiResult.items.filter((item) => piiTabFilter === 'ALL' || item.status === piiTabFilter).length === 0 && (
                        <tr>
                          <td colSpan={8} className="px-3 py-6 text-center text-slate-400 italic">
                            No findings match status filter '{piiTabFilter}'.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </Card>

          {/* Document Layout Analysis (Phase 8) */}
          <Card
            title="Document Layout Analysis"
            subtitle="Spatial bounding boxes, reconstructed reading order, table detection, and key-values"
          >
            {layoutError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{layoutError}</span>
              </div>
            )}

            {!layoutResult && !isLayoutRunning && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <LayoutGrid className="w-10 h-10 text-emerald-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No Layout Analysis Run Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  {!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'
                    ? 'Please run OCR on this document first. Layout analysis operates on extracted text tokens and pixel coordinates.'
                    : 'Click "Analyze Layout" to reconstruct logical reading order, detect tables, key-value relationships, and structural zoning.'}
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!doc.ocr_raw_text && doc.status !== 'OCR_COMPLETED'}
                    leftIcon={<LayoutGrid className="w-3.5 h-3.5" />}
                    onClick={handleRunLayout}
                    className="disabled:opacity-50"
                  >
                    Start Layout Analysis
                  </Button>
                </div>
              </div>
            )}

            {isLayoutRunning && (
              <div className="py-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-emerald-600 animate-spin mb-3" />
                <h4 className="text-sm font-semibold text-slate-800">Analyzing Document Layout...</h4>
                <p className="text-xs text-slate-500 mt-1">
                  Clustering text blocks, reconstructing reading order, detecting tables, and resolving key-value pairs.
                </p>
              </div>
            )}

            {layoutResult && !isLayoutRunning && (
              <div className="space-y-4">
                {/* Metrics Summary Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 text-xs">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Layout Engine</span>
                    <span className="font-semibold text-slate-900 flex items-center mt-0.5">
                      <Compass className="w-3 h-3 text-emerald-500 mr-1" />
                      Spatial Geometric
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Total Elements</span>
                    <span className="font-semibold text-emerald-600 mt-0.5 block">
                      {layoutResult.total_elements} items
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Tables & KVs</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {layoutResult.total_tables} tables / {layoutResult.total_key_values} KVs
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Processing Time</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {layoutResult.processing_time_ms} ms
                    </span>
                  </div>
                </div>

                {/* Sub-tab navigation */}
                <div className="flex items-center justify-between border-b border-slate-200 pb-2 overflow-x-auto">
                  <div className="flex space-x-1 sm:space-x-2">
                    <button
                      onClick={() => setLayoutActiveTab('visual')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1 ${
                        layoutActiveTab === 'visual'
                          ? 'bg-emerald-700 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <Maximize2 className="w-3 h-3" />
                      <span>Spatial Map</span>
                    </button>
                    <button
                      onClick={() => setLayoutActiveTab('keyvalues')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1 ${
                        layoutActiveTab === 'keyvalues'
                          ? 'bg-emerald-700 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <Hash className="w-3 h-3" />
                      <span>Key-Values ({currentLayoutPage?.key_values.length || 0})</span>
                    </button>
                    <button
                      onClick={() => setLayoutActiveTab('tables')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1 ${
                        layoutActiveTab === 'tables'
                          ? 'bg-emerald-700 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <TableIcon className="w-3 h-3" />
                      <span>Tables ({currentLayoutPage?.tables.length || 0})</span>
                    </button>
                    <button
                      onClick={() => setLayoutActiveTab('reading_order')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1 ${
                        layoutActiveTab === 'reading_order'
                          ? 'bg-emerald-700 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <ListOrdered className="w-3 h-3" />
                      <span>Reading Order</span>
                    </button>
                    <button
                      onClick={() => setLayoutActiveTab('zoning')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors flex items-center space-x-1 ${
                        layoutActiveTab === 'zoning'
                          ? 'bg-emerald-700 text-white shadow-sm'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      <MapPin className="w-3 h-3" />
                      <span>Zoning</span>
                    </button>
                  </div>
                </div>

                {/* Tab 1: Visual Spatial Bounding Box Map */}
                {layoutActiveTab === 'visual' && (
                  <div className="space-y-3">
                    {/* Color Legend */}
                    <div className="flex flex-wrap items-center gap-2 text-[11px] bg-slate-50 p-2 rounded-lg border border-slate-200">
                      <span className="text-slate-400 font-semibold mr-1">Legend:</span>
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-700 font-medium">
                        Heading
                      </span>
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-700 font-medium">
                        Table
                      </span>
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-amber-50 border border-amber-200 text-amber-700 font-medium">
                        Key-Value
                      </span>
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-blue-50 border border-blue-200 text-blue-700 font-medium">
                        Paragraph
                      </span>
                      <span className="inline-flex items-center px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-700 font-medium">
                        Header / Footer
                      </span>
                    </div>

                    {/* Proportional 2D Canvas */}
                    <div className="relative w-full h-[460px] bg-slate-900 rounded-xl overflow-hidden border border-slate-800 shadow-inner">
                      {/* Grid background */}
                      <div className="absolute inset-0 bg-[linear-gradient(to_right,#1e293b_1px,transparent_1px),linear-gradient(to_bottom,#1e293b_1px,transparent_1px)] bg-[size:4rem_4rem] [mask-image:radial-gradient(ellipse_60%_50%_at_50%_50%,#000_70%,transparent_100%)] opacity-40 pointer-events-none" />

                      {/* Rendered Bounding Boxes */}
                      {currentLayoutPage?.elements.map((el) => {
                        const isSelected = selectedLayoutElement?.id === el.id;
                        const n = el.normalized_bbox;
                        const left = `${n.nx1 * 100}%`;
                        const top = `${n.ny1 * 100}%`;
                        const width = `${Math.max((n.nx2 - n.nx1) * 100, 2)}%`;
                        const height = `${Math.max((n.ny2 - n.ny1) * 100, 2.5)}%`;

                        let boxColor = 'border-slate-500 bg-slate-500/20 text-slate-200';
                        if (el.element_type === 'HEADING') {
                          boxColor = 'border-indigo-400 bg-indigo-500/25 text-indigo-200';
                        } else if (el.element_type === 'PARAGRAPH') {
                          boxColor = 'border-blue-400 bg-blue-500/20 text-blue-200';
                        } else if (el.element_type === 'HEADER' || el.element_type === 'FOOTER') {
                          boxColor = 'border-slate-400 bg-slate-500/30 text-slate-300';
                        } else if (el.element_type === 'LIST_ITEM') {
                          boxColor = 'border-violet-400 bg-violet-500/25 text-violet-200';
                        }

                        // Check if part of key-value
                        const isKV = currentLayoutPage?.key_values.some(
                          (kv) => kv.key_text === el.text || kv.value_text === el.text
                        );
                        if (isKV) {
                          boxColor = 'border-amber-400 bg-amber-500/30 text-amber-200';
                        }

                        return (
                          <div
                            key={el.id}
                            onClick={() => setSelectedLayoutElement(el)}
                            style={{ left, top, width, height }}
                            className={`absolute border rounded cursor-pointer transition-all duration-150 p-1 flex items-center overflow-hidden text-[10px] select-none ${boxColor} ${
                              isSelected ? 'ring-2 ring-white z-20 scale-[1.02] shadow-lg' : 'hover:z-10 hover:border-white'
                            }`}
                            title={`${el.id} (${el.element_type}): ${el.text}`}
                          >
                            <span className="truncate font-mono">{el.text}</span>
                          </div>
                        );
                      })}

                      {/* Overlay detected tables */}
                      {currentLayoutPage?.tables.map((t) => {
                        const n = t.normalized_bbox;
                        return (
                          <div
                            key={t.id}
                            style={{
                              left: `${n.nx1 * 100}%`,
                              top: `${n.ny1 * 100}%`,
                              width: `${(n.nx2 - n.nx1) * 100}%`,
                              height: `${(n.ny2 - n.ny1) * 100}%`,
                            }}
                            className="absolute border-2 border-dashed border-emerald-400 bg-emerald-500/10 pointer-events-none rounded-lg flex items-start justify-end p-1.5"
                          >
                            <span className="bg-emerald-950/80 text-emerald-300 text-[10px] font-mono px-1.5 py-0.5 rounded border border-emerald-700">
                              Table ({t.rows_count}R × {t.cols_count}C)
                            </span>
                          </div>
                        );
                      })}
                    </div>

                    {/* Selected Element Inspector Panel */}
                    {selectedLayoutElement && (
                      <div className="p-3 bg-slate-50 border border-slate-200 rounded-xl text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-slate-800 flex items-center">
                            <span className="w-2 h-2 rounded-full bg-emerald-500 mr-1.5" />
                            Element Inspector: <span className="font-mono ml-1 text-slate-600">{selectedLayoutElement.id}</span>
                          </span>
                          <span className="px-2 py-0.5 bg-slate-200 text-slate-700 rounded text-[10px] font-bold">
                            Reading Order: #{selectedLayoutElement.reading_order}
                          </span>
                        </div>
                        <p className="font-mono text-slate-800 bg-white p-2 rounded border border-slate-200">
                          {selectedLayoutElement.text}
                        </p>
                        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] text-slate-600">
                          <div>
                            <span className="text-slate-400 block text-[10px]">Type</span>
                            <span className="font-semibold text-slate-800">{selectedLayoutElement.element_type}</span>
                          </div>
                          <div>
                            <span className="text-slate-400 block text-[10px]">Confidence</span>
                            <span className="font-semibold text-emerald-600">{(selectedLayoutElement.confidence * 100).toFixed(1)}%</span>
                          </div>
                          <div>
                            <span className="text-slate-400 block text-[10px]">Quadrant</span>
                            <span className="font-mono">{selectedLayoutElement.normalized_bbox.page_position}</span>
                          </div>
                          <div>
                            <span className="text-slate-400 block text-[10px]">Pixel Box</span>
                            <span className="font-mono text-[10px]">[{selectedLayoutElement.bbox.join(', ')}]</span>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                {/* Tab 2: Key-Value Pairs */}
                {layoutActiveTab === 'keyvalues' && (
                  <div className="space-y-3">
                    {(!currentLayoutPage?.key_values || currentLayoutPage.key_values.length === 0) ? (
                      <div className="py-8 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-xl bg-slate-50">
                        No key-value associations detected on this page.
                      </div>
                    ) : (
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 max-h-[460px] overflow-y-auto">
                        {currentLayoutPage.key_values.map((kv) => (
                          <div
                            key={kv.id}
                            className="p-3 rounded-xl border border-slate-200 bg-white shadow-xs space-y-2 hover:border-emerald-300 transition-colors"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-semibold text-xs text-slate-900 flex items-center">
                                <span className="w-1.5 h-1.5 rounded-full bg-amber-500 mr-1.5" />
                                {kv.key_text}
                              </span>
                              <span className="px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-700">
                                {kv.direction}
                              </span>
                            </div>
                            <div className="p-2 rounded-lg bg-emerald-50/50 border border-emerald-100 text-xs font-mono text-emerald-950 font-medium break-all">
                              {kv.value_text}
                            </div>
                            <div className="flex items-center justify-between text-[10px] text-slate-400 pt-1">
                              <span>Confidence: {(kv.confidence * 100).toFixed(1)}%</span>
                              <span className="font-mono">[{kv.combined_bbox.join(', ')}]</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}

                {/* Tab 3: Detected Tables */}
                {layoutActiveTab === 'tables' && (
                  <div className="space-y-4">
                    {(!currentLayoutPage?.tables || currentLayoutPage.tables.length === 0) ? (
                      <div className="py-8 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-xl bg-slate-50">
                        No tabular regions detected on this page.
                      </div>
                    ) : (
                      currentLayoutPage.tables.map((t) => (
                        <div key={t.id} className="border border-slate-200 rounded-xl overflow-hidden shadow-xs">
                          <div className="bg-slate-50 px-4 py-2.5 border-b border-slate-200 flex items-center justify-between text-xs">
                            <span className="font-semibold text-slate-800 flex items-center">
                              <TableIcon className="w-3.5 h-3.5 mr-1.5 text-emerald-600" />
                              {t.id} ({t.rows_count} Rows × {t.cols_count} Columns)
                            </span>
                            <span className="px-2 py-0.5 bg-emerald-100 text-emerald-800 rounded font-bold text-[10px]">
                              Confidence: {(t.confidence * 100).toFixed(1)}%
                            </span>
                          </div>
                          <div className="overflow-x-auto max-h-[360px]">
                            <table className="min-w-full divide-y divide-slate-200 text-xs">
                              {t.headers && t.headers.length > 0 && (
                                <thead className="bg-slate-100 font-semibold text-slate-700">
                                  <tr>
                                    {t.headers.map((h, i) => (
                                      <th key={i} className="px-3 py-2 text-left font-semibold">
                                        {h}
                                      </th>
                                    ))}
                                  </tr>
                                </thead>
                              )}
                              <tbody className="divide-y divide-slate-100 bg-white">
                                {t.rows.map((r) => (
                                  <tr key={r.row_index} className="hover:bg-slate-50">
                                    {r.cells.map((c) => (
                                      <td key={c.col_index} className="px-3 py-2 font-mono text-[11px] text-slate-800">
                                        {c.text}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      ))
                    )}
                  </div>
                )}

                {/* Tab 4: Logical Reading Order */}
                {layoutActiveTab === 'reading_order' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden max-h-[460px] overflow-y-auto">
                    <div className="p-3 bg-slate-50 border-b border-slate-200 text-xs text-slate-600 flex items-center justify-between">
                      <span className="font-semibold">Reconstructed Logical Reading Order Flow</span>
                      <span className="text-[11px] text-slate-400">Strategy: {layoutResult.reading_order_strategy}</span>
                    </div>
                    <div className="divide-y divide-slate-100 bg-white">
                      {currentLayoutPage?.reading_order_elements.map((el) => (
                        <div key={el.id} className="p-2.5 flex items-start space-x-3 hover:bg-slate-50 text-xs">
                          <span className="w-6 h-6 rounded-full bg-slate-900 text-white font-mono text-[11px] flex items-center justify-center shrink-0 font-bold">
                            {el.reading_order}
                          </span>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center space-x-2 mb-0.5">
                              <span className="font-semibold text-slate-900 truncate">{el.text}</span>
                              <span className="px-1.5 py-0.2 rounded text-[10px] font-medium bg-slate-100 text-slate-600 border border-slate-200">
                                {el.element_type}
                              </span>
                            </div>
                            <div className="flex items-center space-x-3 text-[10px] text-slate-400 font-mono">
                              <span>Confidence: {(el.confidence * 100).toFixed(1)}%</span>
                              <span>Pos: {el.normalized_bbox.page_position}</span>
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Tab 5: Structural Zoning */}
                {layoutActiveTab === 'zoning' && (
                  <div className="space-y-3">
                    {currentLayoutPage?.zoning ? (
                      <div className="space-y-3">
                        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-slate-800">
                              Zoning Profile: {currentLayoutPage.zoning.document_type}
                            </span>
                            <span className="text-[10px] bg-emerald-100 text-emerald-800 font-bold px-2 py-0.5 rounded">
                              Active
                            </span>
                          </div>
                          <p className="text-slate-500 text-[11px]">{currentLayoutPage.zoning.description}</p>
                        </div>

                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                          {Object.entries(currentLayoutPage.zoning.zones).map(([zoneName, elementIds]) => (
                            <div key={zoneName} className="p-3 rounded-xl border border-slate-200 bg-white space-y-1.5">
                              <div className="flex items-center justify-between text-xs">
                                <span className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">
                                  {zoneName.replace(/_/g, ' ')}
                                </span>
                                <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                                  {elementIds.length} elements
                                </span>
                              </div>
                              <p className="text-[11px] text-slate-400 font-mono truncate">
                                IDs: {elementIds.slice(0, 4).join(', ')}{elementIds.length > 4 ? '...' : ''}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>
                    ) : (
                      <div className="py-8 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-xl bg-slate-50">
                        No structural zoning generated for this page.
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </Card>

          {/* OCR Control & Quality Banner */}
          <Card
            title="Optical Character Recognition (OCR)"
            subtitle="PaddleOCR multi-engine extraction and spatial layout coordinates"
          >
            {ocrError && (
              <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-center space-x-2">
                <AlertCircle className="w-4 h-4 text-rose-600 shrink-0" />
                <span>{ocrError}</span>
              </div>
            )}

            {!ocrResult && !isOCRRunning && (
              <div className="py-8 px-4 text-center border-2 border-dashed border-slate-200 rounded-xl bg-slate-50/50">
                <Cpu className="w-10 h-10 text-brand-500 mx-auto mb-2 opacity-80" />
                <h3 className="text-sm font-semibold text-slate-800">No OCR Data Extracted Yet</h3>
                <p className="text-xs text-slate-500 mt-1 max-w-sm mx-auto">
                  Click 'Run OCR' to process this document through the PaddleOCR engine, extracting text lines, confidence scores, and bounding boxes.
                </p>
                <div className="mt-4">
                  <Button
                    variant="primary"
                    size="sm"
                    leftIcon={<Play className="w-3.5 h-3.5" />}
                    onClick={handleRunOCR}
                  >
                    Start OCR Processing
                  </Button>
                </div>
              </div>
            )}

            {isOCRRunning && (
              <div className="py-12 text-center flex flex-col items-center justify-center">
                <Loader2 className="w-8 h-8 text-brand-600 animate-spin mb-3" />
                <h4 className="text-sm font-semibold text-slate-800">Executing OCR Pipeline...</h4>
                <p className="text-xs text-slate-500 mt-1">
                  Rendering pages, detecting text polygons, and calculating confidence scores with PaddleOCR.
                </p>
              </div>
            )}

            {ocrResult && !isOCRRunning && (
              <div className="space-y-4">
                {/* Metric Summary Grid */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-slate-50 p-3.5 rounded-xl border border-slate-200/80 text-xs">
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">OCR Engine</span>
                    <span className="font-semibold text-slate-900 flex items-center mt-0.5">
                      <Sparkles className="w-3 h-3 text-brand-500 mr-1" />
                      {ocrResult.ocr_engine} {ocrResult.ocr_engine_version}
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Avg Confidence</span>
                    <span className="font-semibold text-emerald-600 mt-0.5 block">
                      {(ocrResult.average_confidence * 100).toFixed(1)}%
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Processing Time</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {ocrResult.processing_time_ms} ms
                    </span>
                  </div>
                  <div>
                    <span className="text-[10px] uppercase font-bold text-slate-400 block">Tokens / Elements</span>
                    <span className="font-semibold text-slate-900 mt-0.5 block">
                      {ocrResult.elements_count} items ({ocrResult.characters_count} chars)
                    </span>
                  </div>
                </div>

                {/* Page Navigation Tabs */}
                {ocrResult.page_count > 1 && (
                  <div className="flex items-center space-x-2 border-b border-slate-200 pb-2">
                    <span className="text-xs font-semibold text-slate-600 flex items-center mr-1">
                      <Layers className="w-3.5 h-3.5 mr-1" />
                      Pages:
                    </span>
                    {ocrResult.pages.map((p) => (
                      <button
                        key={p.page_number}
                        onClick={() => setSelectedPage(p.page_number)}
                        className={`px-3 py-1 text-xs rounded-lg font-medium transition-colors ${
                          selectedPage === p.page_number
                            ? 'bg-brand-600 text-white shadow-sm'
                            : 'bg-slate-100 text-slate-700 hover:bg-slate-200'
                        }`}
                      >
                        Page {p.page_number}
                      </button>
                    ))}
                  </div>
                )}

                {/* Viewer Tab Toggle (Text vs Bounding Boxes) */}
                <div className="flex items-center justify-between border-b border-slate-200 pb-2">
                  <div className="flex space-x-2">
                    <button
                      onClick={() => setActiveTab('text')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                        activeTab === 'text'
                          ? 'bg-slate-900 text-white'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      Extracted Text View
                    </button>
                    <button
                      onClick={() => setActiveTab('elements')}
                      className={`text-xs font-semibold px-3 py-1.5 rounded-lg transition-colors ${
                        activeTab === 'elements'
                          ? 'bg-slate-900 text-white'
                          : 'text-slate-600 hover:bg-slate-100'
                      }`}
                    >
                      Spatial Bounding Boxes ({currentPageResult?.elements.length || 0})
                    </button>
                  </div>

                  {activeTab === 'text' && currentPageResult?.page_text && (
                    <Button
                      variant="outline"
                      size="sm"
                      leftIcon={
                        copiedText ? (
                          <Check className="w-3.5 h-3.5 text-emerald-600" />
                        ) : (
                          <Copy className="w-3.5 h-3.5" />
                        )
                      }
                      onClick={() => handleCopyText(currentPageResult.page_text)}
                    >
                      {copiedText ? 'Copied' : 'Copy Text'}
                    </Button>
                  )}
                </div>

                {/* View 1: Extracted Plain Text */}
                {activeTab === 'text' && (
                  <div className="bg-slate-900 text-slate-100 p-4 rounded-xl font-mono text-xs overflow-auto max-h-[420px] whitespace-pre-wrap leading-relaxed border border-slate-800 shadow-inner">
                    {currentPageResult?.page_text || 'No text detected on this page.'}
                  </div>
                )}

                {/* View 2: Bounding Boxes Table */}
                {activeTab === 'elements' && (
                  <div className="border border-slate-200 rounded-xl overflow-hidden shadow-sm max-h-[420px] overflow-y-auto">
                    <table className="min-w-full divide-y divide-slate-200 text-xs">
                      <thead className="bg-slate-50 font-semibold text-slate-600 sticky top-0">
                        <tr>
                          <th className="px-3 py-2 text-left w-12">#</th>
                          <th className="px-3 py-2 text-left">Detected Text</th>
                          <th className="px-3 py-2 text-left w-24">Confidence</th>
                          <th className="px-3 py-2 text-left w-48">Bounding Box [x1, y1, x2, y2]</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 bg-white">
                        {currentPageResult?.elements.map((el, idx) => (
                          <tr key={idx} className="hover:bg-slate-50">
                            <td className="px-3 py-2 text-slate-400 font-mono">{idx + 1}</td>
                            <td className="px-3 py-2 font-medium text-slate-800">{el.text}</td>
                            <td className="px-3 py-2">
                              <span
                                className={`px-2 py-0.5 rounded text-[10px] font-bold ${
                                  el.confidence >= 0.85
                                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                    : el.confidence >= 0.65
                                    ? 'bg-amber-50 text-amber-700 border border-amber-200'
                                    : 'bg-rose-50 text-rose-700 border border-rose-200'
                                }`}
                              >
                                {(el.confidence * 100).toFixed(1)}%
                              </span>
                            </td>
                            <td className="px-3 py-2 font-mono text-[11px] text-slate-500">
                              [{el.bbox.join(', ')}]
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
};
