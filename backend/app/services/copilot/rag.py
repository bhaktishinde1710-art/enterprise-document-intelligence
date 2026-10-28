import hashlib
import json
import logging
import math
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import or_, and_, desc, select, delete
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.copilot import DocumentChunk, generate_chunk_uuid
from app.models.document import Document, DocumentOCRResult, DocumentLayoutElement, DocumentStatus
from app.models.invoice import InvoiceDetails
from app.models.contract import ContractDetails, ContractClause
from app.models.form import FormDetails
from app.models.user import User, UserRole

logger = logging.getLogger("enterprise_document_intelligence.copilot.rag")


class RetrievedChunk(DocumentChunk):
    """Data transfer representation of a chunk retrieved with score and citation metadata."""
    pass


class DocumentRAGService:
    """
    Secure Enterprise Retrieval-Augmented Generation (RAG) Service.
    Indexes documents into tenant-isolated chunks preserving page numbers, section headings,
    and source metadata. Supports hybrid keyword search and semantic vector scoring.
    """

    DEFAULT_CHUNK_SIZE_CHARS = 600
    DEFAULT_CHUNK_OVERLAP_CHARS = 100

    def index_document(
        self,
        db: Session,
        document_id: int,
        tenant_id: str,
        embedding_generator=None,
    ) -> int:
        """
        Idempotently chunks and indexes an authorized document into DocumentChunk records.
        Cleans existing chunks for this document first.
        """
        doc = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.tenant_id == tenant_id,
            )
        )
        if not doc:
            logger.warning(f"Document {document_id} not found in tenant '{tenant_id}' for RAG indexing.")
            return 0

        # Purge existing chunks for idempotency
        db.execute(
            delete(DocumentChunk).where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.tenant_id == tenant_id,
            )
        )
        db.flush()

        doc_type = doc.classification.predicted_type if doc.classification else "unknown"
        source_id = doc.document_id

        # 1. Gather text streams with page & layout awareness
        chunks_to_create: List[Dict[str, Any]] = []

        # Strategy A: Use per-page OCR results if available
        ocr_pages = db.scalars(
            select(DocumentOCRResult)
            .where(DocumentOCRResult.document_id == document_id)
            .order_by(DocumentOCRResult.page_number)
        ).all()

        if ocr_pages:
            for page in ocr_pages:
                page_chunks = self._chunk_text(
                    text=page.text,
                    chunk_size=self.DEFAULT_CHUNK_SIZE_CHARS,
                    overlap=self.DEFAULT_CHUNK_OVERLAP_CHARS,
                )
                for idx, c_text in enumerate(page_chunks):
                    chunks_to_create.append({
                        "page_number": page.page_number,
                        "chunk_index": idx,
                        "section_heading": f"Page {page.page_number} Scan",
                        "content": c_text,
                        "source_record_type": doc_type.upper(),
                        "source_record_id": source_id,
                    })

        # Strategy B: If no per-page OCR results, fallback to raw OCR text
        elif doc.ocr_raw_text and doc.ocr_raw_text.strip():
            raw_chunks = self._chunk_text(
                text=doc.ocr_raw_text,
                chunk_size=self.DEFAULT_CHUNK_SIZE_CHARS,
                overlap=self.DEFAULT_CHUNK_OVERLAP_CHARS,
            )
            for idx, c_text in enumerate(raw_chunks):
                chunks_to_create.append({
                    "page_number": 1,
                    "chunk_index": idx,
                    "section_heading": "Document Content",
                    "content": c_text,
                    "source_record_type": doc_type.upper(),
                    "source_record_id": source_id,
                })

        # Strategy C: Include structured contract clauses if contract
        if doc.contract_details:
            clauses = db.scalars(
                select(ContractClause)
                .where(ContractClause.contract_id == doc.contract_details.id)
            ).all()
            for idx, cl in enumerate(clauses):
                chunks_to_create.append({
                    "page_number": cl.page_number or 1,
                    "chunk_index": len(chunks_to_create) + idx,
                    "section_heading": f"Clause: {cl.clause_type}",
                    "content": f"[{cl.clause_type}] Risk: {cl.risk_level}. {cl.clause_text}",
                    "source_record_type": "CONTRACT_CLAUSE",
                    "source_record_id": doc.contract_details.contract_number or str(doc.contract_details.id),
                })

        # If still empty (e.g. text not extracted), index basic document metadata
        if not chunks_to_create:
            meta_summary = f"Document: {doc.original_filename}. Type: {doc_type}. Status: {doc.status.value if hasattr(doc.status, 'value') else str(doc.status)}."
            chunks_to_create.append({
                "page_number": 1,
                "chunk_index": 0,
                "section_heading": "Document Summary",
                "content": meta_summary,
                "source_record_type": doc_type.upper(),
                "source_record_id": source_id,
            })

        # Generate embeddings if generator provided
        embeddings = []
        if embedding_generator:
            try:
                contents = [c["content"] for c in chunks_to_create]
                embeddings = embedding_generator(contents)
            except Exception as exc:
                logger.warning(f"Embedding generator failed during indexing: {exc}")
                embeddings = []

        # Persist chunk records
        created_count = 0
        for i, c in enumerate(chunks_to_create):
            emb_json = None
            if i < len(embeddings) and embeddings[i]:
                emb_json = json.dumps(embeddings[i])

            chunk = DocumentChunk(
                chunk_uuid=generate_chunk_uuid(),
                document_id=doc.id,
                tenant_id=tenant_id,
                page_number=c["page_number"],
                chunk_index=c["chunk_index"],
                section_heading=c["section_heading"],
                content=c["content"],
                token_count=int(len(c["content"].split()) * 1.3),
                document_type=doc_type,
                source_record_type=c["source_record_type"],
                source_record_id=c["source_record_id"],
                embedding_json=emb_json,
                metadata_json=json.dumps({
                    "filename": doc.original_filename,
                    "document_id": doc.document_id,
                    "file_type": doc.file_type,
                }),
                created_at=datetime.now(timezone.utc),
            )
            db.add(chunk)
            created_count += 1

        db.commit()
        logger.info(f"Successfully indexed document {doc.document_id} into {created_count} RAG chunks.")
        return created_count

    def search_chunks(
        self,
        db: Session,
        tenant_id: str,
        query: str,
        limit: int = 5,
        query_embedding: Optional[List[float]] = None,
        document_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Executes bounded, tenant-isolated hybrid retrieval.
        Combines SQL keyword matching with cosine similarity on cached embeddings.
        Deduplicates overlapping results and attaches rich citation metadata.
        """
        if not query or not query.strip():
            return []

        # Tokenize query for keyword matching
        clean_tokens = [re.escape(t) for t in re.findall(r"\w+", query.lower()) if len(t) > 2]
        base_query = select(DocumentChunk).where(DocumentChunk.tenant_id == tenant_id)

        if document_id is not None:
            base_query = base_query.where(DocumentChunk.document_id == document_id)

        # Apply keyword filter in SQL
        if clean_tokens:
            like_filters = [DocumentChunk.content.ilike(f"%{tok}%") for tok in clean_tokens[:6]]
            base_query = base_query.where(or_(*like_filters))

        candidates = db.scalars(base_query.limit(40)).all()

        # If keyword filter yielded 0, fetch top recent chunks as fallback
        if not candidates:
            candidates = db.scalars(
                select(DocumentChunk)
                .where(DocumentChunk.tenant_id == tenant_id)
                .order_by(desc(DocumentChunk.created_at))
                .limit(20)
            ).all()

        scored_chunks: List[Tuple[float, DocumentChunk]] = []
        for chk in candidates:
            score = 0.0

            # 1. Keyword overlap score (TF heuristic)
            content_lower = chk.content.lower()
            for tok in clean_tokens:
                if tok in content_lower:
                    score += 1.0

            # 2. Vector cosine similarity if query embedding and chunk embedding are present
            if query_embedding and chk.embedding_json:
                try:
                    chk_vec = json.loads(chk.embedding_json)
                    sim = self._cosine_similarity(query_embedding, chk_vec)
                    score += sim * 3.0
                except Exception:
                    pass

            scored_chunks.append((score, chk))

        # Sort descending by score
        scored_chunks.sort(key=lambda x: x[0], reverse=True)

        # Deduplicate and format output
        results: List[Dict[str, Any]] = []
        seen_texts = set()

        for score, chk in scored_chunks:
            # Simple content fingerprint for deduplication
            fp = chk.content[:60].strip().lower()
            if fp in seen_texts:
                continue
            seen_texts.add(fp)

            meta = {}
            if chk.metadata_json:
                try:
                    meta = json.loads(chk.metadata_json)
                except Exception:
                    pass

            results.append({
                "chunk_uuid": chk.chunk_uuid,
                "document_id": chk.document_id,
                "filename": meta.get("filename", "document.pdf"),
                "document_type": chk.document_type or "unknown",
                "page_number": chk.page_number,
                "section_heading": chk.section_heading or f"Page {chk.page_number}",
                "content": chk.content,
                "token_count": chk.token_count,
                "source_record_type": chk.source_record_type,
                "source_record_id": chk.source_record_id,
                "relevance_score": round(score, 3),
            })

            if len(results) >= limit:
                break

        return results

    def _chunk_text(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        """Splits long text into overlapping chunks respecting sentence or paragraph boundaries."""
        if not text:
            return []
        text = text.strip()
        if len(text) <= chunk_size:
            return [text]

        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            if end >= len(text):
                chunks.append(text[start:].strip())
                break

            # Try to break on paragraph or period
            split_idx = text.rfind("\n\n", start, end)
            if split_idx == -1 or split_idx <= start + (chunk_size // 2):
                split_idx = text.rfind(". ", start, end)
            if split_idx == -1 or split_idx <= start + (chunk_size // 2):
                split_idx = text.rfind(" ", start, end)
            if split_idx == -1 or split_idx <= start:
                split_idx = end

            chunk_text = text[start:split_idx].strip()
            if chunk_text:
                chunks.append(chunk_text)

            start = max(start + 1, split_idx - overlap)

        return chunks

    def _cosine_similarity(self, vec1: List[float], vec2: List[float]) -> float:
        if not vec1 or not vec2 or len(vec1) != len(vec2):
            return 0.0
        dot = sum(a * b for a, b in zip(vec1, vec2))
        n1 = math.sqrt(sum(a * a for a in vec1))
        n2 = math.sqrt(sum(b * b for b in vec2))
        if n1 == 0.0 or n2 == 0.0:
            return 0.0
        return dot / (n1 * n2)


rag_service = DocumentRAGService()
