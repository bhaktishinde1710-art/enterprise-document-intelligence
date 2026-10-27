import api from './api';
import { SearchRequest, SearchResponse, SearchFacetsResponse } from '../types/search';

export const searchDocuments = async (params: SearchRequest): Promise<SearchResponse> => {
  const response = await api.post<SearchResponse>('/api/v1/search', params);
  return response.data;
};

export const getSearchFacets = async (): Promise<SearchFacetsResponse> => {
  const response = await api.get<SearchFacetsResponse>('/api/v1/search/facets');
  return response.data;
};
