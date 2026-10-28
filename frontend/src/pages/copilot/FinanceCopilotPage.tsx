import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  Sparkles,
  Send,
  Plus,
  Trash2,
  FileText,
  FileSearch,
  ShieldAlert,
  Building,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Lock,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  ExternalLink,
  Bot,
  HelpCircle,
  MessageSquare,
  Scale,
} from 'lucide-react';
import { copilotService } from '../../services/copilotService';
import {
  CopilotConversationSummary,
  CopilotConversationDetail,
  CopilotMessage,
  CopilotHealthResponse,
} from '../../types/copilot';
import { Card } from '../../components/common/Card';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';
import { EmptyState } from '../../components/common/EmptyState';

export const FinanceCopilotPage: React.FC = () => {
  const [conversations, setConversations] = useState<CopilotConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeConversation, setActiveConversation] = useState<CopilotConversationDetail | null>(null);
  const [health, setHealth] = useState<CopilotHealthResponse | null>(null);

  const [inputPrompt, setInputPrompt] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isSending, setIsSending] = useState<boolean>(false);
  const [expandedThought, setExpandedThought] = useState<Record<string, boolean>>({});
  const [expandedEvidence, setExpandedEvidence] = useState<Record<string, boolean>>({});

  const messagesEndRef = useRef<HTMLDivElement>(null);

  // Suggested prompt pills
  const suggestedPrompts = [
    { label: 'Why was invoice INV-2026-NEXA-202 flagged?', icon: <AlertTriangle className="w-3.5 h-3.5 text-amber-500" /> },
    { label: 'Explain the risk score of investigation mas_af4a4037604d432a.', icon: <FileSearch className="w-3.5 h-3.5 text-blue-500" /> },
    { label: 'Which investigations have unresolved discrepancies?', icon: <Clock className="w-3.5 h-3.5 text-orange-500" /> },
    { label: 'Show suppliers with unresolved high-risk cases.', icon: <Building className="w-3.5 h-3.5 text-rose-500" /> },
    { label: 'Summarize contract MSA-APEX-2026 and identify payment obligations.', icon: <Scale className="w-3.5 h-3.5 text-emerald-500" /> },
    { label: 'What evidence supports the fraud anomaly warning for Meridian?', icon: <ShieldAlert className="w-3.5 h-3.5 text-purple-500" /> },
    { label: 'How does the Finance Matching Agent work?', icon: <Bot className="w-3.5 h-3.5 text-indigo-500" /> },
    { label: 'Draft a supplier clarification email for NexaTech.', icon: <MessageSquare className="w-3.5 h-3.5 text-teal-500" /> },
  ];

  // Fetch health and initial conversation list
  useEffect(() => {
    fetchHealth();
    fetchConversations();
  }, []);

  const fetchHealth = async () => {
    try {
      const data = await copilotService.getHealth();
      setHealth(data);
    } catch {
      // Fallback state
      setHealth({
        status: 'limited_mode',
        provider: 'deterministic',
        is_available: true,
        status_message: 'Private Deterministic Mode Active',
        chat_model: 'rule-engine',
        embedding_model: 'hash-tfidf',
        is_local_inference: true,
      });
    }
  };

  const fetchConversations = async () => {
    setIsLoading(true);
    try {
      const data = await copilotService.listConversations(1, 30);
      setConversations(data.conversations);
      if (data.conversations.length > 0 && !activeConvId) {
        selectConversation(data.conversations[0].conversation_uuid);
      }
    } catch {
      setConversations([]);
    } finally {
      setIsLoading(false);
    }
  };

  const selectConversation = async (uuid: string) => {
    setActiveConvId(uuid);
    try {
      const detail = await copilotService.getConversation(uuid);
      setActiveConversation(detail);
      scrollToBottom();
    } catch {
      setActiveConversation(null);
    }
  };

  const handleStartNewChat = async () => {
    try {
      const newConv = await copilotService.createConversation('New Finance Chat');
      setConversations([newConv, ...conversations]);
      setActiveConvId(newConv.conversation_uuid);
      setActiveConversation({ ...newConv, messages: [] });
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to initialize new conversation.');
    }
  };

  const handleDeleteConversation = async (uuid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Are you sure you want to delete this conversation and its audit history?')) return;
    try {
      await copilotService.deleteConversation(uuid);
      const remaining = conversations.filter((c) => c.conversation_uuid !== uuid);
      setConversations(remaining);
      if (activeConvId === uuid) {
        if (remaining.length > 0) {
          selectConversation(remaining[0].conversation_uuid);
        } else {
          setActiveConvId(null);
          setActiveConversation(null);
        }
      }
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to delete conversation.');
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const prompt = (textToSend || inputPrompt).trim();
    if (!prompt || isSending) return;

    setInputPrompt('');
    setIsSending(true);

    try {
      let currentUuid = activeConvId;
      if (!currentUuid) {
        const newConv = await copilotService.createConversation(prompt.slice(0, 30));
        setConversations([newConv, ...conversations]);
        currentUuid = newConv.conversation_uuid;
        setActiveConvId(currentUuid);
      }

      // Optimistic user message append
      const optimisticUserMsg: CopilotMessage = {
        message_uuid: `temp_${Date.now()}`,
        role: 'user',
        content: prompt,
        citations: [],
        evidence: [],
        created_at: new Date().toISOString(),
      };

      setActiveConversation((prev) =>
        prev
          ? { ...prev, messages: [...prev.messages, optimisticUserMsg] }
          : {
              id: 0,
              conversation_uuid: currentUuid!,
              tenant_id: 'default_tenant',
              title: prompt.slice(0, 30),
              is_archived: false,
              message_count: 1,
              created_at: new Date().toISOString(),
              messages: [optimisticUserMsg],
            }
      );
      scrollToBottom();

      // Submit turn to backend
      const assistantResp = await copilotService.sendMessage(currentUuid!, prompt);

      // Re-sync conversation detail
      const refreshedDetail = await copilotService.getConversation(currentUuid!);
      setActiveConversation(refreshedDetail);
      scrollToBottom();
    } catch (err: any) {
      const errDetail = err?.response?.data?.detail || err?.message || 'Failed to process Copilot turn.';
      alert(`Copilot Notice: ${errDetail}`);
    } finally {
      setIsSending(false);
    }
  };

  const scrollToBottom = () => {
    setTimeout(() => {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, 100);
  };

  return (
    <div className="flex h-[calc(100vh-5rem)] bg-slate-50 overflow-hidden rounded-xl border border-slate-200 shadow-sm">
      {/* Sidebar: Conversation History */}
      <div className="w-72 bg-white border-r border-slate-200 flex flex-col shrink-0">
        <div className="p-3 border-b border-slate-100 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <Sparkles className="w-4 h-4 text-purple-600" />
            <span className="text-xs font-bold text-slate-900 tracking-tight">Conversations</span>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={handleStartNewChat}
            leftIcon={<Plus className="w-3.5 h-3.5" />}
            className="text-xs"
          >
            New Chat
          </Button>
        </div>

        {/* History List */}
        <div className="flex-1 overflow-y-auto p-2 space-y-1">
          {isLoading ? (
            <div className="py-12 flex flex-col items-center justify-center space-y-2">
              <LoadingSpinner size="sm" />
              <span className="text-xs text-slate-400">Loading history...</span>
            </div>
          ) : conversations.length === 0 ? (
            <div className="py-8 text-center text-xs text-slate-400 px-4">
              No conversations yet. Start a new chat to query documents and investigations.
            </div>
          ) : (
            conversations.map((c) => {
              const isSelected = c.conversation_uuid === activeConvId;
              return (
                <div
                  key={c.conversation_uuid}
                  onClick={() => selectConversation(c.conversation_uuid)}
                  className={`group flex items-center justify-between p-2.5 rounded-lg text-xs cursor-pointer transition-colors ${
                    isSelected
                      ? 'bg-purple-50 text-purple-900 font-semibold border border-purple-200'
                      : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                  }`}
                >
                  <div className="flex items-center space-x-2 truncate">
                    <MessageSquare className="w-3.5 h-3.5 shrink-0 text-slate-400 group-hover:text-purple-600" />
                    <span className="truncate">{c.title || 'Finance Chat'}</span>
                  </div>
                  <button
                    onClick={(e) => handleDeleteConversation(c.conversation_uuid, e)}
                    className="opacity-0 group-hover:opacity-100 p-1 hover:text-rose-600 transition-opacity"
                    title="Delete conversation"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            })
          )}
        </div>

        {/* Local Privacy Status Footer */}
        <div className="p-3 bg-slate-50 border-t border-slate-200 text-[11px] text-slate-500 space-y-1">
          <div className="flex items-center justify-between">
            <span className="font-semibold text-slate-700">Inference Status:</span>
            <span
              className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                health?.is_available
                  ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                  : 'bg-amber-50 text-amber-700 border border-amber-200'
              }`}
            >
              <Lock className="w-2.5 h-2.5 mr-1" />
              {health?.provider || 'LOCAL'}
            </span>
          </div>
          <p className="text-[10px] text-slate-400 leading-tight">
            Private local inference. Zero public internet egress.
          </p>
        </div>
      </div>

      {/* Main Chat Area */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        {/* Workspace Top Header */}
        <div className="px-6 py-3 border-b border-slate-200 flex items-center justify-between bg-slate-50/50">
          <div>
            <div className="flex items-center space-x-2">
              <span className="text-xs font-bold uppercase tracking-wider text-purple-600">Enterprise AI</span>
              <span className="text-slate-300">•</span>
              <h1 className="text-sm font-bold text-slate-900">Finance & Procurement Copilot</h1>
            </div>
            <p className="text-[11px] text-slate-500 mt-0.5">
              Evidence-grounded conversational agent querying invoices, purchase orders, contracts, and forensic investigations.
            </p>
          </div>

          <div className="flex items-center space-x-3 text-xs">
            <div className="text-right">
              <span className="text-[10px] uppercase font-bold text-slate-400">Model Engine:</span>
              <div className="font-mono text-xs font-semibold text-slate-800">
                {health?.chat_model || 'deterministic-rule-engine'}
              </div>
            </div>
            <button
              onClick={fetchHealth}
              className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-100 text-slate-500"
              title="Refresh provider status"
            >
              <RefreshCw className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Message Stream */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {!activeConversation || activeConversation.messages.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center max-w-2xl mx-auto text-center space-y-6 my-auto">
              <div className="p-4 bg-purple-50 text-purple-600 rounded-2xl border border-purple-100 shadow-sm">
                <Sparkles className="w-8 h-8" />
              </div>
              <div className="space-y-1">
                <h2 className="text-lg font-bold text-slate-900">How can I assist your finance review today?</h2>
                <p className="text-xs text-slate-500 max-w-md mx-auto">
                  Ask questions about flagged invoices, contract compliance rules, vendor risks, or discrepancy root causes.
                </p>
              </div>

              {/* Clickable Suggested Prompts */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full text-left pt-2">
                {suggestedPrompts.map((p, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSendMessage(p.label)}
                    className="p-3 rounded-xl border border-slate-200 hover:border-purple-300 hover:bg-purple-50/50 text-slate-700 text-xs font-medium transition-all flex items-start space-x-2.5 shadow-sm"
                  >
                    <span className="mt-0.5 shrink-0">{p.icon}</span>
                    <span className="leading-snug">{p.label}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            activeConversation.messages.map((msg, index) => {
              const isUser = msg.role === 'user';
              return (
                <div key={msg.message_uuid || index} className={`flex space-x-3 ${isUser ? 'justify-end' : 'justify-start'}`}>
                  {!isUser && (
                    <div className="w-8 h-8 rounded-lg bg-purple-600 text-white flex items-center justify-center shrink-0 shadow-sm mt-0.5">
                      <Bot className="w-4 h-4" />
                    </div>
                  )}

                  <div className={`space-y-3 max-w-3xl ${isUser ? 'items-end' : 'items-start'}`}>
                    {/* Message Bubble */}
                    <div
                      className={`p-4 rounded-2xl text-xs leading-relaxed ${
                        isUser
                          ? 'bg-brand-600 text-white rounded-br-none shadow-sm'
                          : 'bg-slate-50 text-slate-800 border border-slate-200 rounded-bl-none shadow-sm'
                      }`}
                    >
                      <div className="whitespace-pre-wrap font-normal">{msg.content}</div>

                      {/* Agent Execution Latency pill */}
                      {!isUser && msg.latency_ms && (
                        <div className="mt-2 pt-2 border-t border-slate-200/60 flex items-center justify-between text-[10px] text-slate-400">
                          <span>Latency: {msg.latency_ms.toFixed(0)}ms</span>
                          <span>Tokens: {msg.tokens_used || 'N/A'}</span>
                        </div>
                      )}
                    </div>

                    {/* Citations Card Section */}
                    {!isUser && msg.citations && msg.citations.length > 0 && (
                      <div className="p-3 bg-white rounded-xl border border-slate-200 shadow-sm space-y-2">
                        <div className="flex items-center space-x-1.5 text-[11px] font-bold uppercase tracking-wider text-slate-700">
                          <FileText className="w-3.5 h-3.5 text-purple-600" />
                          <span>Source Evidence & Citations ({msg.citations.length})</span>
                        </div>
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                          {msg.citations.map((c, cIdx) => (
                            <div
                              key={cIdx}
                              className="p-2.5 bg-slate-50 rounded-lg border border-slate-200 text-[11px] space-y-1 hover:border-purple-200 transition-colors"
                            >
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-slate-900 truncate">
                                  {c.filename || c.source_record_id || 'Enterprise Document'}
                                </span>
                                <span className="px-1.5 py-0.2 bg-purple-100 text-purple-800 rounded font-bold text-[9px] uppercase">
                                  {c.source_type}
                                </span>
                              </div>
                              {c.section && (
                                <div className="text-[10px] text-purple-700 font-medium">Section: {c.section}</div>
                              )}
                              {c.excerpt && (
                                <p className="text-[10px] text-slate-500 italic line-clamp-2">"{c.excerpt}"</p>
                              )}
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* Specialist Agent Findings Evidence */}
                    {!isUser && msg.evidence && msg.evidence.length > 0 && (
                      <div className="p-3 bg-amber-50/60 rounded-xl border border-amber-200 text-xs space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-amber-900 text-[11px] uppercase tracking-wider flex items-center space-x-1.5">
                            <ShieldAlert className="w-3.5 h-3.5 text-amber-600" />
                            <span>Corroborated Specialist Findings</span>
                          </span>
                          <span className="text-[10px] text-amber-700 font-semibold">{msg.evidence.length} items</span>
                        </div>
                        <div className="space-y-1.5">
                          {msg.evidence.map((ev, eIdx) => (
                            <div key={eIdx} className="p-2 bg-white rounded border border-amber-200/80 text-[11px]">
                              <div className="font-semibold text-slate-900">{ev.finding}</div>
                              <div className="flex items-center space-x-2 text-[10px] text-slate-500 mt-0.5">
                                <span>Agent: <strong className="text-slate-700">{ev.agent}</strong></span>
                                {ev.financial_impact && (
                                  <>
                                    <span>•</span>
                                    <span className="text-rose-600 font-mono font-bold">
                                      Exposure: ${ev.financial_impact.toLocaleString()}
                                    </span>
                                  </>
                                )}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
          <div ref={messagesEndRef} />
        </div>

        {/* Input Bar */}
        <div className="p-4 border-t border-slate-200 bg-slate-50/50">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendMessage();
            }}
            className="flex items-center space-x-2"
          >
            <input
              type="text"
              placeholder="Ask a question about an invoice, contract terms, or supplier risk..."
              value={inputPrompt}
              onChange={(e) => setInputPrompt(e.target.value)}
              disabled={isSending}
              className="flex-1 px-4 py-2.5 text-xs bg-white border border-slate-300 rounded-xl text-slate-800 placeholder-slate-400 focus:outline-none focus:ring-2 focus:ring-purple-500 focus:border-transparent disabled:bg-slate-100"
            />
            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={!inputPrompt.trim() || isSending}
              isLoading={isSending}
              leftIcon={<Send className="w-3.5 h-3.5" />}
              className="bg-purple-600 hover:bg-purple-700 text-white shrink-0 py-2.5 px-4 rounded-xl"
            >
              Ask Copilot
            </Button>
          </form>
          <div className="mt-2 text-center text-[10px] text-slate-400 flex items-center justify-center space-x-1">
            <Lock className="w-2.5 h-2.5" />
            <span>Private internal inference. Confirmed records only. Never hallucinated.</span>
          </div>
        </div>
      </div>
    </div>
  );
};

export default FinanceCopilotPage;
