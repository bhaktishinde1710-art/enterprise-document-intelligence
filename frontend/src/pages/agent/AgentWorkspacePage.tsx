import React, { useState, useEffect, useRef } from 'react';
import {
  Bot,
  Send,
  Plus,
  Trash2,
  Copy,
  Check,
  RotateCcw,
  Sparkles,
  ChevronDown,
  ChevronUp,
  Search,
  ExternalLink,
  Layers,
  Clock,
  Zap,
  Info,
  Shield,
  FileSearch,
  X,
} from 'lucide-react';
import { agentService } from '../../services/agentService';
import { apService } from '../../services/apService';
import {
  AgentConversation,
  AgentConversationDetail,
  AgentMessage,
  DocumentCitation,
  ToolDefinition,
} from '../../types/agent';
import { InvoiceSummaryCard } from '../../components/agent/cards/InvoiceSummaryCard';
import { POSummaryCard } from '../../components/agent/cards/POSummaryCard';
import { GRNSummaryCard } from '../../components/agent/cards/GRNSummaryCard';
import { ReconciliationCard } from '../../components/agent/cards/ReconciliationCard';
import { DiscrepancyCard } from '../../components/agent/cards/DiscrepancyCard';
import { ApprovalCaseCard } from '../../components/agent/cards/ApprovalCaseCard';
import { InvoiceInvestigationPanel } from '../../components/agent/InvoiceInvestigationPanel';

export const AgentWorkspacePage: React.FC = () => {
  const [conversations, setConversations] = useState<AgentConversation[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [currentConversation, setCurrentConversation] = useState<AgentConversationDetail | null>(null);

  const [inputMessage, setInputMessage] = useState('');
  const [isSending, setIsSending] = useState(false);
  const [copiedMessageId, setCopiedMessageId] = useState<number | null>(null);
  const [searchFilter, setSearchFilter] = useState('');
  const [expandedToolsMessageId, setExpandedToolsMessageId] = useState<number | null>(null);

  // Investigation panel state
  const [investigatingDocId, setInvestigatingDocId] = useState<string | null>(null);

  // Tools modal state
  const [isToolsModalOpen, setIsToolsModalOpen] = useState(false);
  const [toolsList, setToolsList] = useState<ToolDefinition[]>([]);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  // Load conversation list on mount
  useEffect(() => {
    loadConversations();
    loadTools();
  }, []);

  // When active conversation changes, fetch its messages
  useEffect(() => {
    if (activeConversationId) {
      loadConversationDetails(activeConversationId);
    }
  }, [activeConversationId]);

  useEffect(() => {
    scrollToBottom();
  }, [currentConversation?.messages, isSending]);

  const loadConversations = async () => {
    try {
      const data = await agentService.listConversations(1, 50);
      setConversations(data.conversations);
      if (data.conversations.length > 0 && !activeConversationId) {
        setActiveConversationId(data.conversations[0].conversation_uuid);
      }
    } catch (err) {
      console.error('Failed to load conversations:', err);
    }
  };

  const loadConversationDetails = async (uuidOrId: string) => {
    try {
      const detail = await agentService.getConversation(uuidOrId);
      setCurrentConversation(detail);
    } catch (err) {
      console.error('Failed to load conversation details:', err);
    }
  };

  const loadTools = async () => {
    try {
      const tools = await agentService.listTools();
      setToolsList(tools);
    } catch (err) {
      console.error('Failed to load tools:', err);
    }
  };

  const handleCreateNewConversation = async () => {
    try {
      const newConv = await agentService.createConversation('New Investigation');
      setConversations((prev) => [newConv, ...prev]);
      setActiveConversationId(newConv.conversation_uuid);
    } catch (err) {
      console.error('Failed to create new conversation:', err);
    }
  };

  const handleDeleteConversation = async (uuid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Delete this investigation thread and its message history?')) return;
    try {
      await agentService.deleteConversation(uuid);
      setConversations((prev) => prev.filter((c) => c.conversation_uuid !== uuid));
      if (activeConversationId === uuid) {
        const remaining = conversations.filter((c) => c.conversation_uuid !== uuid);
        setActiveConversationId(remaining.length > 0 ? remaining[0].conversation_uuid : null);
        if (remaining.length === 0) setCurrentConversation(null);
      }
    } catch (err) {
      console.error('Failed to delete conversation:', err);
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const text = (textToSend || inputMessage).trim();
    if (!text || isSending) return;

    let targetConvUuid = activeConversationId;
    if (!targetConvUuid) {
      try {
        const newConv = await agentService.createConversation(
          text.slice(0, 30) || 'New Investigation'
        );
        setConversations((prev) => [newConv, ...prev]);
        setActiveConversationId(newConv.conversation_uuid);
        targetConvUuid = newConv.conversation_uuid;
      } catch (err) {
        alert('Failed to initialize conversation.');
        return;
      }
    }

    // Optimistic user message append
    const tempUserMsg: AgentMessage = {
      id: Date.now(),
      message_uuid: `temp_${Date.now()}`,
      conversation_id: currentConversation?.id || 0,
      role: 'USER',
      content: text,
      citations: [],
      tool_calls: [],
      tool_results: [],
      created_at: new Date().toISOString(),
    };

    if (currentConversation) {
      setCurrentConversation({
        ...currentConversation,
        messages: [...currentConversation.messages, tempUserMsg],
      });
    }

    setInputMessage('');
    setIsSending(true);

    try {
      const assistantMsg = await agentService.sendMessage(targetConvUuid, { content: text });
      // Refresh the entire thread from server to ensure complete tool metadata & citations
      await loadConversationDetails(targetConvUuid);
    } catch (err: any) {
      alert(`Agent request failed: ${err.response?.data?.detail || err.message}`);
    } finally {
      setIsSending(false);
    }
  };

  const handleCopyMessage = (id: number, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedMessageId(id);
    setTimeout(() => setCopiedMessageId(null), 2000);
  };

  const filteredConversations = conversations.filter((c) =>
    c.title.toLowerCase().includes(searchFilter.toLowerCase())
  );

  const getCitationBadgeStyle = (type: string) => {
    switch (type) {
      case 'VERIFIED_SOURCE_FACT':
        return 'bg-emerald-50 text-emerald-700 border-emerald-200 hover:bg-emerald-100';
      case 'DETERMINISTIC_VALIDATION_RESULT':
        return 'bg-violet-50 text-violet-700 border-violet-200 hover:bg-violet-100';
      case 'RECOMMENDATION_AWAITING_REVIEW':
        return 'bg-amber-50 text-amber-800 border-amber-300 hover:bg-amber-100';
      default:
        return 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100';
    }
  };

  return (
    <div className="flex h-[calc(100vh-4rem)] bg-slate-50 overflow-hidden relative">
      {/* 1. LEFT SIDEBAR: CONVERSATION THREADS */}
      <aside className="w-80 bg-white border-r border-slate-200 flex flex-col shrink-0">
        <div className="p-4 border-b border-slate-200 space-y-3">
          <button
            onClick={handleCreateNewConversation}
            className="w-full flex items-center justify-center gap-2 py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-colors"
          >
            <Plus className="w-4 h-4" />
            <span>New Investigation</span>
          </button>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-3" />
            <input
              type="text"
              placeholder="Search conversations..."
              value={searchFilter}
              onChange={(e) => setSearchFilter(e.target.value)}
              className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>
        </div>

        {/* Conversation List */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {filteredConversations.length > 0 ? (
            filteredConversations.map((c) => {
              const isActive = activeConversationId === c.conversation_uuid;
              return (
                <div
                  key={c.conversation_uuid}
                  onClick={() => setActiveConversationId(c.conversation_uuid)}
                  className={`group flex items-center justify-between p-3 rounded-xl cursor-pointer text-xs transition-all ${
                    isActive
                      ? 'bg-indigo-50/80 text-indigo-900 border border-indigo-200 font-semibold shadow-sm'
                      : 'text-slate-700 hover:bg-slate-100/70 border border-transparent'
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0 pr-2">
                    <Bot className={`w-4 h-4 shrink-0 ${isActive ? 'text-indigo-600' : 'text-slate-400'}`} />
                    <span className="truncate">{c.title}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className="text-[10px] text-slate-400">
                      {new Date(c.created_at).toLocaleDateString([], { month: 'short', day: 'numeric' })}
                    </span>
                    <button
                      onClick={(e) => handleDeleteConversation(c.conversation_uuid, e)}
                      className="opacity-0 group-hover:opacity-100 p-1 text-slate-400 hover:text-rose-600 rounded transition-opacity"
                      title="Delete thread"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              );
            })
          ) : (
            <div className="p-4 text-center text-xs text-slate-400">
              No conversations found.
            </div>
          )}
        </div>

        {/* Tools Catalog Pill Footer */}
        <div className="p-3 border-t border-slate-200 bg-slate-50/50">
          <button
            onClick={() => setIsToolsModalOpen(true)}
            className="w-full flex items-center justify-between p-2 rounded-lg bg-white border border-slate-200 text-xs text-slate-700 hover:border-indigo-300 transition-colors"
          >
            <div className="flex items-center gap-2">
              <Layers className="w-3.5 h-3.5 text-indigo-600" />
              <span>Registered Tools</span>
            </div>
            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-indigo-50 text-indigo-700">
              {toolsList.length || 12} Available
            </span>
          </button>
        </div>
      </aside>

      {/* 2. CENTER CHAT INTERFACE */}
      <main className="flex-1 flex flex-col bg-slate-50 overflow-hidden">
        {/* Chat Header */}
        <header className="h-14 bg-white border-b border-slate-200 px-6 flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3">
            <div className="w-8 h-8 rounded-lg bg-indigo-600 text-white flex items-center justify-center font-bold text-xs shadow-sm">
              <Bot className="w-5 h-5" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-bold text-slate-900">
                  {currentConversation?.title || 'DocOps Operational Agent'}
                </h2>
                <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
                  Deterministic Engine
                </span>
              </div>
              <p className="text-[11px] text-slate-500">
                Autonomous invoice investigation with spatial evidence citations and zero-trust controls
              </p>
            </div>
          </div>
        </header>

        {/* Messages Feed */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {(!currentConversation || currentConversation.messages.length === 0) && (
            <div className="max-w-xl mx-auto my-12 text-center space-y-4">
              <div className="w-12 h-12 rounded-2xl bg-indigo-100 text-indigo-600 mx-auto flex items-center justify-center shadow-inner">
                <Sparkles className="w-6 h-6" />
              </div>
              <div>
                <h3 className="text-base font-bold text-slate-900">
                  Welcome to DocOps Operational Intelligence
                </h3>
                <p className="text-xs text-slate-500 mt-1">
                  Ask questions about invoices, inspect spatial bounding boxes, execute AP three-way matching, or prepare review cases.
                </p>
              </div>

              {/* Suggestion Prompts */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left pt-2">
                {[
                  { title: 'Search Invoices', query: 'search documents for invoice' },
                  { title: 'Check Latest Details', query: 'show invoice details for doc_fc591f0b2bd2' },
                  { title: 'Source Evidence', query: 'get source evidence for doc_fc591f0b2bd2' },
                  { title: 'Run Three-Way Match', query: 'reconcile invoice 1 against PO' },
                ].map((item, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSendMessage(item.query)}
                    className="p-3 bg-white border border-slate-200 rounded-xl text-xs hover:border-indigo-400 hover:shadow-sm text-slate-700 text-left transition-all"
                  >
                    <div className="font-semibold text-slate-900">{item.title}</div>
                    <div className="text-[11px] text-slate-500 mt-0.5 font-mono truncate">"{item.query}"</div>
                  </button>
                ))}
              </div>
            </div>
          )}

          {currentConversation?.messages.map((msg) => {
            const isUser = msg.role === 'USER';
            const isToolsExpanded = expandedToolsMessageId === msg.id;

            return (
              <div
                key={msg.id || msg.message_uuid}
                className={`flex gap-3 max-w-3xl ${isUser ? 'ml-auto flex-row-reverse' : ''}`}
              >
                {/* Avatar */}
                <div
                  className={`w-8 h-8 rounded-full flex items-center justify-center text-xs shrink-0 font-bold ${
                    isUser
                      ? 'bg-slate-800 text-white'
                      : 'bg-indigo-600 text-white shadow-sm'
                  }`}
                >
                  {isUser ? 'U' : <Bot className="w-4 h-4" />}
                </div>

                {/* Message Body */}
                <div
                  className={`rounded-2xl p-4 text-xs space-y-3 shadow-sm border ${
                    isUser
                      ? 'bg-indigo-600 text-white border-indigo-600 rounded-tr-none'
                      : 'bg-white text-slate-800 border-slate-200 rounded-tl-none'
                  }`}
                >
                  {/* Content Header & Actions */}
                  {!isUser && (
                    <div className="flex items-center justify-between text-[11px] text-slate-400 pb-1 border-b border-slate-100">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-700">DocOps Agent</span>
                        {msg.latency_ms && (
                          <span className="flex items-center gap-0.5 text-slate-400">
                            <Clock className="w-3 h-3" />
                            {Math.round(msg.latency_ms)}ms
                          </span>
                        )}
                        {msg.tokens_used && (
                          <span className="flex items-center gap-0.5 text-slate-400">
                            <Zap className="w-3 h-3" />
                            {msg.tokens_used} tokens
                          </span>
                        )}
                      </div>
                      <button
                        onClick={() => handleCopyMessage(msg.id, msg.content)}
                        className="hover:text-slate-600 flex items-center gap-1 transition-colors"
                        title="Copy message"
                      >
                        {copiedMessageId === msg.id ? (
                          <>
                            <Check className="w-3 h-3 text-emerald-600" />
                            <span className="text-[10px] text-emerald-600 font-semibold">Copied!</span>
                          </>
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                      </button>
                    </div>
                  )}

                  {/* Main Text Content */}
                  <div className="prose prose-xs max-w-none whitespace-pre-wrap font-sans leading-relaxed">
                    {msg.content}
                  </div>

                  {/* Tool Execution Accordion */}
                  {!isUser && msg.tool_calls && msg.tool_calls.length > 0 && (
                    <div className="mt-2 pt-2 border-t border-slate-100">
                      <button
                        onClick={() =>
                          setExpandedToolsMessageId(isToolsExpanded ? null : msg.id)
                        }
                        className="flex items-center justify-between w-full p-2 bg-slate-50 hover:bg-slate-100 rounded-lg text-[11px] font-semibold text-slate-700 transition-colors"
                      >
                        <div className="flex items-center gap-1.5">
                          <Layers className="w-3.5 h-3.5 text-indigo-600" />
                          <span>Tool Activity ({msg.tool_calls.length} executed)</span>
                        </div>
                        {isToolsExpanded ? (
                          <ChevronUp className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronDown className="w-3.5 h-3.5" />
                        )}
                      </button>

                      {isToolsExpanded && (
                        <div className="mt-2 space-y-1.5 pl-2 border-l-2 border-indigo-200">
                          {msg.tool_calls.map((tc, idx) => {
                            const res = msg.tool_results?.[idx];
                            return (
                              <div key={idx} className="p-2 bg-slate-50 rounded-lg text-[11px] font-mono space-y-1">
                                <div className="flex items-center justify-between">
                                  <span className="font-bold text-slate-800">{tc.tool_name}</span>
                                  <span
                                    className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                      res?.success
                                        ? 'bg-emerald-100 text-emerald-800'
                                        : 'bg-rose-100 text-rose-800'
                                    }`}
                                  >
                                    {res?.success ? 'SUCCESS' : 'FAILED'}
                                  </span>
                                </div>
                                <div className="text-slate-500 text-[10px] truncate">
                                  Args: {JSON.stringify(tc.arguments)}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  )}

                  {/* Structured Dynamic Result Cards */}
                  {!isUser && msg.tool_results && (
                    <div className="space-y-2 pt-1">
                      {msg.tool_results.map((tr, trIdx) => {
                        if (!tr.success || !tr.data) return null;
                        const d = tr.data;

                        // Invoice Summary Card
                        if (d.invoice_number && d.document_id) {
                          return (
                            <InvoiceSummaryCard
                              key={trIdx}
                              invoice={d}
                              onInvestigate={(docId) => setInvestigatingDocId(docId)}
                            />
                          );
                        }

                        // Reconciliation Card
                        if (d.reconciliation_run_id) {
                          return (
                            <ReconciliationCard
                              key={trIdx}
                              reconciliation={{
                                run_id: d.reconciliation_run_id,
                                run_number: d.run_number,
                                status: d.status || 'RUN_COMPLETED',
                                match_mode: d.match_mode || 'THREE_WAY',
                                findings_count: d.findings_count || d.findings?.length || 0,
                              }}
                              onViewFindings={() => {
                                if (d.document_id) setInvestigatingDocId(d.document_id);
                              }}
                            />
                          );
                        }

                        // Approval Case Card
                        if (d.case_number) {
                          return (
                            <ApprovalCaseCard
                              key={trIdx}
                              approvalCase={d}
                              onDecide={async (caseId, decision, comment) => {
                                await apService.recordDecision(caseId, { action: decision, comment });
                                alert('Decision recorded.');
                              }}
                            />
                          );
                        }

                        return null;
                      })}
                    </div>
                  )}

                  {/* Evidence Citations Pill Bar */}
                  {!isUser && msg.citations && msg.citations.length > 0 && (
                    <div className="pt-2 border-t border-slate-100 space-y-1.5">
                      <div className="text-[10px] font-bold text-slate-400 uppercase tracking-wider">
                        Source Evidence Citations (Click to Inspect)
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        {msg.citations.map((cite, cIdx) => (
                          <button
                            key={cIdx}
                            onClick={() => setInvestigatingDocId(cite.document_id)}
                            className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold border transition-all ${getCitationBadgeStyle(
                              cite.citation_type
                            )}`}
                          >
                            <FileSearch className="w-3 h-3" />
                            <span>
                              {cite.field_name ? `${cite.field_name}: ` : ''}
                              {cite.document_id}
                            </span>
                            <ExternalLink className="w-2.5 h-2.5 opacity-60" />
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            );
          })}

          {/* Loading Indicator */}
          {isSending && (
            <div className="flex gap-3 max-w-xl">
              <div className="w-8 h-8 rounded-full bg-indigo-600 text-white flex items-center justify-center text-xs shrink-0 font-bold shadow-sm animate-pulse">
                <Bot className="w-4 h-4" />
              </div>
              <div className="bg-white border border-slate-200 rounded-2xl rounded-tl-none p-4 shadow-sm space-y-2">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-700">
                  <span className="w-2 h-2 rounded-full bg-indigo-600 animate-ping" />
                  <span>Investigating documents and verifying constraints...</span>
                </div>
                <div className="h-1.5 w-48 bg-slate-100 rounded-full overflow-hidden">
                  <div className="h-full bg-indigo-600 rounded-full animate-progress" />
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Chat Input Bar */}
        <div className="p-4 bg-white border-t border-slate-200 shrink-0">
          <div className="max-w-4xl mx-auto flex items-end gap-2 bg-slate-50 border border-slate-200 rounded-2xl p-2 focus-within:border-indigo-500 focus-within:bg-white focus-within:ring-2 focus-within:ring-indigo-100 transition-all">
            <textarea
              rows={1}
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSendMessage();
                }
              }}
              placeholder="Ask DocOps Agent to investigate an invoice, check discrepancies, or run AP matching..."
              className="flex-1 bg-transparent border-0 text-xs text-slate-800 placeholder-slate-400 focus:outline-none resize-none max-h-32 p-2"
            />
            <button
              onClick={() => handleSendMessage()}
              disabled={isSending || !inputMessage.trim()}
              className="p-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white disabled:opacity-40 transition-colors shadow-sm shrink-0"
              title="Send prompt (Enter)"
            >
              <Send className="w-4 h-4" />
            </button>
          </div>
          <div className="text-[10px] text-slate-400 text-center mt-2 flex items-center justify-center gap-3">
            <span>Press <kbd className="px-1 py-0.5 bg-slate-100 border rounded text-slate-600 font-mono">Enter</kbd> to send, <kbd className="px-1 py-0.5 bg-slate-100 border rounded text-slate-600 font-mono">Shift+Enter</kbd> for newline</span>
            <span>•</span>
            <span className="text-slate-500">Autonomous invoice approval or payment is prohibited</span>
          </div>
        </div>
      </main>

      {/* 3. SLIDE-OVER INVOICE INVESTIGATION PANEL */}
      {investigatingDocId && (
        <InvoiceInvestigationPanel
          documentId={investigatingDocId}
          onClose={() => setInvestigatingDocId(null)}
        />
      )}

      {/* 4. TOOLS CATALOG MODAL */}
      {isToolsModalOpen && (
        <div className="fixed inset-0 bg-slate-900/40 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl shadow-xl max-w-2xl w-full border border-slate-200 overflow-hidden flex flex-col max-h-[85vh]">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div className="flex items-center gap-2.5">
                <div className="p-2 bg-indigo-100 text-indigo-700 rounded-lg">
                  <Layers className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">Registered Operational Tools</h3>
                  <p className="text-xs text-slate-500">Strictly authorized functions available to the operational agent</p>
                </div>
              </div>
              <button
                onClick={() => setIsToolsModalOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-6 overflow-y-auto space-y-3">
              {toolsList.map((t, i) => (
                <div key={i} className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-indigo-700">{t.name}</span>
                    {t.requires_permission && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                        Requires {t.requires_permission}
                      </span>
                    )}
                  </div>
                  <p className="text-slate-600">{t.description}</p>
                </div>
              ))}
            </div>

            <div className="p-4 border-t border-slate-200 bg-slate-50 text-right">
              <button
                onClick={() => setIsToolsModalOpen(false)}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white rounded-xl text-xs font-semibold"
              >
                Close Catalog
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
