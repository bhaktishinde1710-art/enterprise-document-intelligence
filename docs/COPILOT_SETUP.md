# Private Enterprise Finance Copilot: Setup & Operations Guide

## 1. Prerequisites & Overview

The Private Enterprise Finance Copilot operates in two distinct execution modes:
1. **Zero-Dependency Deterministic Mode (Default / Immediate):**
   - Requires NO external services, NO local model downloads, and NO GPUs.
   - Built directly into the FastAPI service.
   - Ideal for instant verification, regression testing, and CI/CD pipelines.
2. **Private Local Inference Mode (Ollama):**
   - Connects to an internal Ollama daemon running on your local machine or Docker host.
   - Complete data sovereignty with zero external egress.
   - Recommended open-weights models: `llama3.2:3b` or `qwen2.5:7b` for conversational chat, and `nomic-embed-text` for dense vector embeddings.

---

## 2. Configuration Parameters

Configure these environment variables in your `.env` file or Docker Compose environment:

```env
# ==============================================================================
# Private Enterprise Finance Copilot & Document RAG
# ==============================================================================
COPILOT_ENABLED=True
COPILOT_LLM_PROVIDER=deterministic           # Options: deterministic, ollama
OLLAMA_BASE_URL=http://localhost:11434       # Internal Docker network: http://ollama:11434
OLLAMA_CHAT_MODEL=llama3.2                   # Open-weights chat model
OLLAMA_EMBEDDING_MODEL=nomic-embed-text      # Dense vector embedding model
COPILOT_REQUIRE_LOCAL_INFERENCE=False        # When True, strictly blocks fallback to deterministic mode
COPILOT_REQUEST_TIMEOUT_SECONDS=60.0         # Local model generation timeout
COPILOT_MAX_RETRIEVED_CHUNKS=5               # Max citations injected per prompt
COPILOT_CONTEXT_WINDOW_TOKENS=4096           # Token context window threshold
COPILOT_CONVERSATION_RETENTION_DAYS=90       # Auto-archive retention period
```

---

## 3. Running with Local Ollama (Step-by-Step)

### Option A: Using Host Ollama
1. Download and install Ollama from [ollama.com](https://ollama.com).
2. Pull the required models:
   ```bash
   ollama pull llama3.2
   ollama pull nomic-embed-text
   ```
3. Start the Ollama server:
   ```bash
   ollama serve
   ```
4. Update `.env` to point to the host daemon:
   ```env
   COPILOT_LLM_PROVIDER=ollama
   OLLAMA_BASE_URL=http://host.docker.internal:11434
   ```

### Option B: Using Docker Compose Profile `copilot`
The platform includes an optional pre-configured `ollama` container in `docker-compose.yml`:
1. Start the stack with the `copilot` profile enabled:
   ```bash
   docker compose --profile copilot up -d
   ```
2. Pull models into the container's persistent volume (`ollama_models`):
   ```bash
   docker exec -it doc_intelligence_ollama ollama pull llama3.2
   docker exec -it doc_intelligence_ollama ollama pull nomic-embed-text
   ```
3. Update `.env` to point to the internal container:
   ```env
   COPILOT_LLM_PROVIDER=ollama
   OLLAMA_BASE_URL=http://ollama:11434
   ```

---

## 4. Running in Offline / Deterministic Mode

If Ollama is not installed or the local daemon is unreachable:
1. Leave `COPILOT_LLM_PROVIDER=deterministic`.
2. The platform's `DeterministicCopilotProvider` activates automatically.
3. Queries for invoice flags, supplier performance, contract terms, and agent methodologies are answered using exact database records and deterministic business logic.

---

## 5. Verifying Copilot Health & Readiness

Execute a status check against the Copilot health endpoint:
```bash
curl -H "Authorization: Bearer <YOUR_JWT_TOKEN>" http://localhost:8000/api/v1/copilot/health
```

Expected response:
```json
{
  "status": "healthy",
  "provider": "deterministic",
  "is_available": true,
  "status_message": "Deterministic Intelligence Engine Active (Zero-dependency local inference)",
  "chat_model": "deterministic-rule-engine",
  "embedding_model": "deterministic-tfidf-hash",
  "is_local_inference": true,
  "latency_ms": 0.1
}
```

---

## 6. Document RAG Indexing

To index processed invoices and contracts into the semantic knowledge store:
```bash
curl -X POST \
  -H "Authorization: Bearer <YOUR_JWT_TOKEN>" \
  http://localhost:8000/api/v1/copilot/index/{document_id}
```
The response returns the number of chunks stored in `document_chunks` partitioned by tenant.
