import api from './api';
import {
  AgentConversation,
  AgentConversationDetail,
  AgentConversationListResponse,
  AgentMessage,
  AgentTask,
  SendMessagePayload,
  ToolDefinition,
} from '../types/agent';

export const agentService = {
  /**
   * Retrieves a paginated list of conversations for the current user.
   */
  async listConversations(page: number = 1, pageSize: number = 20, includeArchived: boolean = false): Promise<AgentConversationListResponse> {
    const response = await api.get<AgentConversationListResponse>('/api/v1/agent/conversations', {
      params: { page, page_size: pageSize, include_archived: includeArchived },
    });
    return response.data;
  },

  /**
   * Retrieves full conversation details including chronological messages, citations, and tool calls.
   */
  async getConversation(conversationId: string): Promise<AgentConversationDetail> {
    const response = await api.get<AgentConversationDetail>(`/api/v1/agent/conversations/${conversationId}`);
    return response.data;
  },

  /**
   * Creates a new conversation thread.
   */
  async createConversation(title?: string, metadata?: Record<string, any>): Promise<AgentConversation> {
    const response = await api.post<AgentConversation>('/api/v1/agent/conversations', {
      title,
      metadata,
    });
    return response.data;
  },

  /**
   * Updates an existing conversation's title or archived state.
   */
  async updateConversation(
    conversationId: string,
    payload: { title?: string; is_archived?: boolean; metadata?: Record<string, any> }
  ): Promise<AgentConversation> {
    const response = await api.patch<AgentConversation>(`/api/v1/agent/conversations/${conversationId}`, payload);
    return response.data;
  },

  /**
   * Deletes a conversation thread and its message history.
   */
  async deleteConversation(conversationId: string): Promise<void> {
    await api.delete(`/api/v1/agent/conversations/${conversationId}`);
  },

  /**
   * Submits a user message and executes the bounded agent turn.
   */
  async sendMessage(conversationId: string, payload: SendMessagePayload): Promise<AgentMessage> {
    const response = await api.post<AgentMessage>(`/api/v1/agent/conversations/${conversationId}/messages`, payload);
    return response.data;
  },

  /**
   * Checks the execution status and output of a background agent task.
   */
  async getTaskStatus(taskId: string): Promise<AgentTask> {
    const response = await api.get<AgentTask>(`/api/v1/agent/tasks/${taskId}`);
    return response.data;
  },

  /**
   * Lists available operational agent tools and parameter schemas.
   */
  async listTools(): Promise<ToolDefinition[]> {
    const response = await api.get<ToolDefinition[]>('/api/v1/agent/tools');
    return response.data;
  },
};

export default agentService;
