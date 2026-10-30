import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  Sparkles,
  Send,
  Plus,
  Trash2,
  FileText,
  FileSearch,
  Lock,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  ExternalLink,
  Bot,
  MessageSquare,
  AlertCircle,
  CheckCircle2,
  HelpCircle,
  Clock,
  Building,
  Scale,
  ShieldAlert,
} from 'lucide-react';
import { copilotService } from '../../services/copilotService';
import {
  CopilotConversationSummary,
  CopilotConversationDetail,
  CopilotMessage,
  CopilotHealthResponse,
} from '../../types/copilot';
import { Button } from '../../components/common/Button';
import { LoadingSpinner } from '../../components/common/LoadingSpinner';

export const FinanceCopilotPage: React.FC = () => {
  const [conversations, setConversations] = useState<CopilotConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [activeConversation, setActiveConversation] = useState<CopilotConversationDetail | null>(null);
  const [health, setHealth] = useState<CopilotHealthResponse | null>(null);

  const [inputPrompt, setInputPrompt] = useState<string>('');
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [isSending, setIsSending] = useState<boolean>(false);
  const [showHistory, setShowHistory] = useState<boolean>(true);
  const [lastFailedPrompt, setLastFailedPrompt] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);

  // Exact 4 canonical suggested questions from prompt
  const suggestedQuestions = [
    'Find invoices with mismatched purchase orders.',
    'Which contracts are expiring soon?',
    'Summarize the open high-risk investigations.',
    'Explain the discrepancy in this invoice.',
  ];

  useEffect(() => {
    fetchHealth();
    fetchConversations();
  }, []);

  const fetchHealth = async () => {
    try {
      const data = await copilotService.getHealth();
      setHealth(data);
    } catch {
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
      inputRef.current?.focus();
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Failed to initialize new chat.');
    }
  };

  const handleDeleteConversation = async (uuid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Are you sure you want to delete this chat session?')) return;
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
      alert(err?.response?.data?.detail || 'Failed to delete chat.');
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const prompt = (textToSend || inputPrompt).trim();
    if (!prompt || isSending) return;

    setInputPrompt('');
    setIsSending(true);
    setLastFailedPrompt(null);

    try {
      let currentUuid = activeConvId;
      if (!currentUuid) {
        const newConv = await copilotService.createConversation(prompt.slice(0, 32));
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
              title: prompt.slice(0, 32),
              is_archived: false,
              message_count: 1,
              created_at: new Date().toISOString(),
              messages: [optimisticUserMsg],
            }
      );
      scrollToBottom();

      // Submit turn to backend API
      await copilotService.sendMessage(currentUuid!, prompt);

      // Re-sync chronological conversation detail
      const refreshedDetail = await copilotService.getConversation(currentUuid!);
      setActiveConversation(refreshedDetail);
      scrollToBottom();
    } catch (err: any) {
      setLastFailedPrompt(prompt);
      const errDetail =
        err?.response?.data?.detail ||
        err?.message ||
        'The inference engine is currently unavailable. Please verify local service connectivity.';

      const errorMsg: CopilotMessage = {
        message_uuid: `err_${Date.now()}`,
        role: 'assistant',
        content: `**Notice:** ${errDetail}`,
        citations: [],
        evidence: [],
        created_at: new Date().toISOString(),
      };

      setActiveConversation((prev) =>
        prev
          ? {
              ...prev,
              messages: [...prev.messages.filter((m) => !m.message_uuid.startsWith('temp_')), errorMsg],
            }
          : null
      );
      scrollToBottom();
    } finally {
      setIsSending(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSendMessage();
    }
  };

  const scrollToBottom = () => {
    setTimeout(() => {
      messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
    }, 50);
  };

  return (
    <div className="flex h-[calc(100vh-6rem)] bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs">
      {/* 1. Collapsible Conversation History Panel */}
      {showHistory && (
        <div className="w-64 bg-slate-50 border-r border-slate-200 flex flex-col shrink-0">
          <div className="p-3 border-b border-slate-200 flex items-center justify-between">
            <span className="text-xs font-bold text-slate-800">Chat History</span>
            <div className="flex items-center space-x-1">
              <button
                onClick={handleStartNewChat}
                className="p-1 text-slate-500 hover:text-slate-900 hover:bg-slate-200/60 rounded"
                title="New chat"
              >
                <Plus className="w-4 h-4" />
              </button>
              <button
                onClick={() => setShowHistory(false)}
                className="p-1 text-slate-400 hover:text-slate-600 rounded"
                title="Collapse history"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {isLoading ? (
              <div className="py-12 flex flex-col items-center justify-center space-y-2">
                <LoadingSpinner size="sm" />
                <span className="text-[11px] text-slate-400">Loading history...</span>
              </div>
            ) : conversations.length === 0 ? (
              <div className="py-8 text-center text-xs text-slate-400 px-3">
                No past conversations. Ask a question to begin.
              </div>
            ) : (
              conversations.map((c) => {
                const isSelected = c.conversation_uuid === activeConvId;
                return (
                  <div
                    key={c.conversation_uuid}
                    onClick={() => selectConversation(c.conversation_uuid)}
                    className={`group flex items-center justify-between p-2 rounded-lg text-xs cursor-pointer transition-colors ${
                      isSelected
                        ? 'bg-white text-slate-900 font-semibold border border-slate-200 shadow-2xs'
                        : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                    }`}
                  >
                    <div className="flex items-center space-x-2 truncate">
                      <MessageSquare className="w-3.5 h-3.5 shrink-0 text-slate-400" />
                      <span className="truncate">{c.title || 'Finance Chat'}</span>
                    </div>
                    <button
                      onClick={(e) => handleDeleteConversation(c.conversation_uuid, e)}
                      className="opacity-0 group-hover:opacity-100 p-1 text-slate-400 hover:text-rose-600 transition-opacity"
                      title="Delete chat"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                );
              })
            )}
          </div>
        </div>
      )}

      {/* 2. Main Conversational Area */}
      <div className="flex-1 flex flex-col bg-white overflow-hidden">
        {/* Chat Header */}
        <div className="px-6 py-3.5 border-b border-slate-200 flex items-center justify-between bg-white shrink-0">
          <div className="flex items-center space-x-3">
            {!showHistory && (
              <button
                onClick={() => setShowHistory(true)}
                className="p-1 text-slate-400 hover:text-slate-700 rounded mr-1"
                title="Show history panel"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            )}
            <div>
              <div className="flex items-center space-x-2">
                <Sparkles className="w-4 h-4 text-brand-600" />
                <h1 className="text-sm font-bold text-slate-900">Finance Copilot</h1>
              </div>
              <p className="text-[11px] text-slate-500 mt-0.5">
                Evidence-grounded conversational assistant querying verified company invoices, contracts, purchase orders, and forensic investigations.
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-3 shrink-0">
            <div className="hidden sm:flex items-center space-x-1.5 text-xs px-2.5 py-1 rounded-md bg-slate-50 border border-slate-200 text-slate-600">
              <Lock className="w-3 h-3 text-slate-400" />
              <span className="text-[11px] font-medium text-slate-500">Inference:</span>
              <span className="text-[11px] font-semibold text-slate-700">
                {health?.provider === 'ollama' ? 'Local Ollama' : 'Private Local'}
              </span>
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={handleStartNewChat}
              leftIcon={<Plus className="w-3.5 h-3.5" />}
            >
              New Chat
            </Button>
          </div>
        </div>

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto p-6 space-y-4">
          {!activeConversation || activeConversation.messages.length === 0 ? (
            <div className="py-16 max-w-xl mx-auto text-center space-y-6">
              <div className="space-y-2">
                <div className="w-10 h-10 rounded-full bg-slate-50 border border-slate-200 text-slate-600 flex items-center justify-center mx-auto">
                  <Sparkles className="w-5 h-5 text-brand-600" />
                </div>
                <h2 className="text-sm font-bold text-slate-900">How can I assist your financial review?</h2>
                <p className="text-xs text-slate-500 max-w-md mx-auto leading-relaxed">
                  Ask questions about line-item purchase order matching, contract obligations, supplier risk assessments, or active investigations.
                </p>
              </div>

              {/* Suggested Questions Pills */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-left pt-2">
                {suggestedQuestions.map((q, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleSendMessage(q)}
                    className="p-3 rounded-lg border border-slate-200 hover:border-brand-300 hover:bg-slate-50/70 text-xs text-slate-700 text-left transition-colors flex items-center justify-between group"
                  >
                    <span>{q}</span>
                    <Send className="w-3 h-3 text-slate-300 group-hover:text-brand-600 ml-2 shrink-0 transition-colors" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="space-y-4 max-w-3xl mx-auto">
              {activeConversation.messages.map((msg, index) => {
                const isUser = msg.role === 'user';
                return (
                  <div
                    key={msg.message_uuid || index}
                    className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`rounded-xl text-xs leading-relaxed ${
                        isUser
                          ? 'bg-slate-100 text-slate-900 px-4 py-3 max-w-lg border border-slate-200'
                          : 'bg-white text-slate-800 p-4 max-w-2xl border border-slate-200 shadow-2xs space-y-3'
                      }`}
                    >
                      {/* Assistant Header / Agent indicator */}
                      {!isUser && (
                        <div className="flex items-center space-x-2 text-[11px] font-semibold text-slate-500 border-b border-slate-100 pb-2">
                          <Bot className="w-3.5 h-3.5 text-brand-600" />
                          <span>Finance Copilot</span>
                          {msg.agent_executions && msg.agent_executions.length > 0 && (
                            <span className="text-[10px] text-slate-400 font-mono ml-auto">
                              Invoked: {msg.agent_executions.map((ae) => ae.agent_or_tool).join(', ')}
                            </span>
                          )}
                        </div>
                      )}

                      {/* Content */}
                      <div className="whitespace-pre-wrap font-normal">
                        {msg.content}
                      </div>

                      {/* Citations */}
                      {!isUser && msg.citations && msg.citations.length > 0 && (
                        <div className="pt-2 border-t border-slate-100 space-y-1">
                          <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                            Grounding Citations:
                          </span>
                          <div className="flex flex-wrap gap-1.5">
                            {msg.citations.map((c, cIdx) => (
                              <span
                                key={cIdx}
                                className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono bg-slate-50 text-slate-600 border border-slate-200"
                              >
                                <FileText className="w-3 h-3 mr-1 text-slate-400" />
                                {c.filename || c.source_type} {c.page_number ? `(p.${c.page_number})` : ''}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}

              {/* Retry banner on error */}
              {lastFailedPrompt && (
                <div className="p-3 bg-amber-50 border border-amber-200 rounded-lg text-xs flex items-center justify-between text-amber-900">
                  <div className="flex items-center space-x-2">
                    <AlertCircle className="w-4 h-4 text-amber-600 shrink-0" />
                    <span>Failed to complete last query. Would you like to retry?</span>
                  </div>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => handleSendMessage(lastFailedPrompt)}
                  >
                    Retry
                  </Button>
                </div>
              )}

              {isSending && (
                <div className="flex justify-start">
                  <div className="p-3 bg-white border border-slate-200 rounded-xl text-xs text-slate-500 flex items-center space-x-2 shadow-2xs">
                    <LoadingSpinner size="sm" />
                    <span>Evaluating documents and executing tools...</span>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>
          )}
        </div>

        {/* Prominent Message Input Area */}
        <div className="p-4 border-t border-slate-200 bg-white shrink-0">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleSendMessage();
            }}
            className="max-w-3xl mx-auto flex items-end gap-2"
          >
            <div className="relative flex-1">
              <textarea
                ref={inputRef}
                rows={1}
                value={inputPrompt}
                onChange={(e) => setInputPrompt(e.target.value)}
                onKeyDown={handleKeyDown}
                placeholder="Ask about invoices, purchase orders, contracts, or suppliers (Press Enter)..."
                disabled={isSending}
                className="w-full px-4 py-2.5 text-xs border border-slate-200 rounded-lg bg-slate-50 text-slate-900 placeholder-slate-400 focus:bg-white focus:outline-none focus:ring-1 focus:ring-brand-500 focus:border-brand-500 resize-none max-h-32"
              />
            </div>

            <Button
              type="submit"
              variant="primary"
              size="sm"
              disabled={!inputPrompt.trim() || isSending}
              isLoading={isSending}
              leftIcon={<Send className="w-3.5 h-3.5" />}
              className="mb-0.5"
            >
              Send
            </Button>
          </form>
          <p className="text-[10px] text-center text-slate-400 mt-2">
            Responses are generated from private company documents using local inference. Zero public internet egress.
          </p>
        </div>
      </div>
    </div>
  );
};

export default FinanceCopilotPage;
