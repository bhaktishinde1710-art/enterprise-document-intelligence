import api from './api';
import {
  CopilotConversationDetail,
  CopilotConversationListResponse,
  CopilotConversationSummary,
  CopilotHealthResponse,
  CopilotMessage,
} from '../types/copilot';

export const copilotService = {
  /**
   * Checks health and active inference provider of the Copilot.
   */
  async getHealth(): Promise<CopilotHealthResponse> {
    const response = await api.get<CopilotHealthResponse>('/copilot/health');
    return response.data;
  },

  /**
   * Initializes a new Copilot chat conversation.
   */
  async createConversation(title?: string, systemPromptOverride?: string): Promise<CopilotConversationSummary> {
    const response = await api.post<CopilotConversationSummary>('/copilot/conversations', {
      title: title || 'New Finance Chat',
      system_prompt_override: systemPromptOverride,
    });
    return response.data;
  },

  /**
   * Lists the current user's authorized conversations.
   */
  async listConversations(page: number = 1, pageSize: number = 20): Promise<CopilotConversationListResponse> {
    const response = await api.get<CopilotConversationListResponse>('/copilot/conversations', {
      params: { page, page_size: pageSize },
    });
    return response.data;
  },

  /**
   * Retrieves conversation detail and chronological messages.
   */
  async getConversation(conversationId: string): Promise<CopilotConversationDetail> {
    const response = await api.get<CopilotConversationDetail>(`/copilot/conversations/${conversationId}`);
    return response.data;
  },

  /**
   * Permanently deletes a conversation and its messages.
   */
  async deleteConversation(conversationId: string): Promise<void> {
    await api.delete(`/copilot/conversations/${conversationId}`);
  },

  /**
   * Submits a user prompt, executes RAG retrieval and specialist agent tools, returning evidence.
   */
  async sendMessage(conversationId: string, content: string): Promise<CopilotMessage> {
    const response = await api.post<CopilotMessage>(`/copilot/conversations/${conversationId}/messages`, {
      content,
    });
    return response.data;
  },

  /**
   * Indexes a document for RAG semantic search.
   */
  async indexDocument(documentId: number): Promise<{ document_id: number; chunks_indexed: number; status: string }> {
    const response = await api.post(`/copilot/index/${documentId}`);
    return response.data;
  },
};
