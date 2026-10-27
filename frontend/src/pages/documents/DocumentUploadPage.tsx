import React, { useState, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  UploadCloud,
  File,
  X,
  CheckCircle,
  AlertCircle,
  ArrowRight,
  Shield,
  FileText,
  Loader2,
} from 'lucide-react';
import { Button } from '../../components/common/Button';
import { Card } from '../../components/common/Card';
import { formatBytes } from '../../utils/formatters';
import { documentService } from '../../services/documentService';
import { DocumentItem } from '../../types/document';

interface SelectedFile {
  file: File;
  id: string;
  error?: string;
  progress?: number;
  uploaded?: boolean;
  uploadedDoc?: DocumentItem;
}

export const DocumentUploadPage: React.FC = () => {
  const navigate = useNavigate();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [files, setFiles] = useState<SelectedFile[]>([]);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadedResults, setUploadedResults] = useState<DocumentItem[]>([]);

  const MAX_FILE_SIZE_BYTES = 25 * 1024 * 1024; // 25 MB
  const ALLOWED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg'];
  const ALLOWED_MIME_TYPES = ['application/pdf', 'image/png', 'image/jpeg', 'image/jpg'];

  const validateAndAddFiles = (incomingFiles: FileList | File[]) => {
    const newItems: SelectedFile[] = [];

    Array.from(incomingFiles).forEach((file) => {
      let error: string | undefined;

      const ext = '.' + file.name.split('.').pop()?.toLowerCase();
      const isAllowedExt = ALLOWED_EXTENSIONS.includes(ext);
      const isAllowedMime = !file.type || ALLOWED_MIME_TYPES.includes(file.type);

      if (!isAllowedExt || !isAllowedMime) {
        error = 'Unsupported file format. Please upload PDF, PNG or JPG/JPEG documents.';
      } else if (file.size === 0) {
        error = 'File is empty (0 bytes).';
      } else if (file.size > MAX_FILE_SIZE_BYTES) {
        error = 'File exceeds maximum 25MB limit.';
      }

      newItems.push({
        file,
        id: `${file.name}-${Date.now()}-${Math.random()}`,
        error,
        progress: 0,
      });
    });

    setFiles((prev) => [...prev, ...newItems]);
    setUploadError(null);
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      validateAndAddFiles(e.dataTransfer.files);
    }
  };

  const removeFile = (id: string) => {
    setFiles((prev) => prev.filter((f) => f.id !== id));
  };

  const handleUploadSubmit = async () => {
    const validFiles = files.filter((f) => !f.error && !f.uploaded);
    if (validFiles.length === 0) return;

    setIsUploading(true);
    setUploadError(null);
    const successfulUploads: DocumentItem[] = [];

    for (const item of validFiles) {
      try {
        const uploadedDoc = await documentService.uploadDocument(item.file, (percent) => {
          setFiles((prev) =>
            prev.map((f) => (f.id === item.id ? { ...f, progress: percent } : f))
          );
        });

        successfulUploads.push(uploadedDoc);
        setFiles((prev) =>
          prev.map((f) =>
            f.id === item.id ? { ...f, uploaded: true, uploadedDoc, progress: 100 } : f
          )
        );
      } catch (err: any) {
        const errMsg =
          err.response?.data?.error?.message ||
          err.response?.data?.detail ||
          'Failed to upload document. Please verify network and file validity.';
        setUploadError(errMsg);
        setFiles((prev) =>
          prev.map((f) => (f.id === item.id ? { ...f, error: errMsg } : f))
        );
        break; // Stop batch on critical error
      }
    }

    setIsUploading(false);
    if (successfulUploads.length > 0) {
      setUploadedResults((prev) => [...prev, ...successfulUploads]);
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-bold text-slate-900">Upload Enterprise Document</h1>
        <p className="text-xs text-slate-500 mt-1">
          Upload PDF invoices, contracts, or structured forms for automated OCR and intelligence extraction.
        </p>
      </div>

      {uploadedResults.length > 0 && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-start space-x-3 shadow-sm">
          <CheckCircle className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <p className="font-semibold text-sm">Successfully Uploaded {uploadedResults.length} Document(s)</p>
            <p className="text-xs text-emerald-700 mt-0.5">
              Your document files have been securely stored with SHA-256 integrity verification and staged in the processing repository.
            </p>
            <div className="mt-3 flex items-center space-x-3">
              <Button
                variant="primary"
                size="sm"
                onClick={() => navigate('/documents')}
                className="bg-emerald-600 hover:bg-emerald-700 text-white"
              >
                View Repository
              </Button>
              {uploadedResults[0] && (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => navigate(`/documents/${uploadedResults[0].id}`)}
                >
                  View Latest Document Details
                </Button>
              )}
            </div>
          </div>
        </div>
      )}

      {uploadError && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs flex items-start space-x-2.5 shadow-sm">
          <AlertCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
          <div className="flex-1">
            <span className="font-semibold">Upload Error:</span> {uploadError}
          </div>
        </div>
      )}

      {/* Drag & Drop Zone */}
      <Card>
        <div
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
          className={`border-2 border-dashed rounded-xl p-8 text-center cursor-pointer transition-colors ${
            isDragging
              ? 'border-brand-500 bg-brand-50/50'
              : 'border-slate-300 hover:border-brand-400 bg-slate-50/50'
          }`}
        >
          <input
            type="file"
            ref={fileInputRef}
            onChange={(e) => e.target.files && validateAndAddFiles(e.target.files)}
            multiple
            accept=".pdf,.png,.jpg,.jpeg"
            className="hidden"
          />
          <div className="w-12 h-12 rounded-full bg-brand-100 text-brand-600 mx-auto flex items-center justify-center mb-3">
            <UploadCloud className="w-6 h-6" />
          </div>
          <p className="text-sm font-semibold text-slate-800">
            Click to upload or drag & drop files here
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Supported formats: PDF, PNG, JPG, JPEG (Max 25MB per document)
          </p>
          <div className="mt-4 flex items-center justify-center space-x-4 text-[11px] text-slate-400">
            <span className="flex items-center">
              <Shield className="w-3.5 h-3.5 mr-1 text-slate-500" />
              Automated PII Detection
            </span>
            <span className="flex items-center">
              <FileText className="w-3.5 h-3.5 mr-1 text-slate-500" />
              SHA-256 Storage Verification
            </span>
          </div>
        </div>

        {/* Selected Files List */}
        {files.length > 0 && (
          <div className="mt-6 space-y-3">
            <h4 className="text-xs font-semibold text-slate-700 uppercase tracking-wider">
              Selected Documents ({files.length})
            </h4>
            <div className="divide-y divide-slate-100 border border-slate-200 rounded-lg overflow-hidden">
              {files.map((item) => (
                <div key={item.id} className="p-3 bg-white flex flex-col space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center space-x-3 truncate">
                      <File className="w-4 h-4 text-brand-500 shrink-0" />
                      <div className="truncate">
                        <p className="font-medium text-slate-800 truncate">{item.file.name}</p>
                        <p className="text-[10px] text-slate-400">{formatBytes(item.file.size)}</p>
                      </div>
                    </div>

                    <div className="flex items-center space-x-3 shrink-0">
                      {item.uploaded ? (
                        <span className="text-emerald-600 font-semibold flex items-center text-[11px]">
                          <CheckCircle className="w-3.5 h-3.5 mr-1" />
                          Uploaded
                        </span>
                      ) : item.error ? (
                        <span className="text-rose-600 font-medium flex items-center text-[11px]">
                          <AlertCircle className="w-3.5 h-3.5 mr-1" />
                          {item.error}
                        </span>
                      ) : isUploading ? (
                        <span className="text-brand-600 font-medium flex items-center text-[11px]">
                          <Loader2 className="w-3.5 h-3.5 mr-1 animate-spin" />
                          {item.progress}%
                        </span>
                      ) : (
                        <span className="text-emerald-600 font-medium text-[11px]">Ready</span>
                      )}

                      {!isUploading && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            removeFile(item.id);
                          }}
                          className="text-slate-400 hover:text-slate-600 p-1"
                        >
                          <X className="w-4 h-4" />
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Progress bar */}
                  {isUploading && !item.uploaded && !item.error && (
                    <div className="w-full bg-slate-100 h-1 rounded-full overflow-hidden">
                      <div
                        className="bg-brand-500 h-1 transition-all duration-200"
                        style={{ width: `${item.progress || 0}%` }}
                      />
                    </div>
                  )}
                </div>
              ))}
            </div>

            <div className="pt-3 flex justify-end space-x-3">
              <Button
                variant="outline"
                size="sm"
                disabled={isUploading}
                onClick={() => {
                  setFiles([]);
                  setUploadError(null);
                }}
              >
                Clear All
              </Button>
              <Button
                variant="primary"
                size="sm"
                isLoading={isUploading}
                disabled={files.filter((f) => !f.error && !f.uploaded).length === 0}
                rightIcon={<ArrowRight className="w-4 h-4" />}
                onClick={handleUploadSubmit}
              >
                Upload & Store Files
              </Button>
            </div>
          </div>
        )}
      </Card>
    </div>
  );
};
