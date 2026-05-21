import axios, { AxiosError } from 'axios';
import type { RiskResponse, HealthResponse, ApiError } from './types';

const API_BASE = '/api';

const client = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
});

export async function getHealth(): Promise<HealthResponse> {
  const response = await client.get<HealthResponse>('/health');
  return response.data;
}

export async function getRiskAssessment(
  surgeryCsv: string,
  packageCsv: string
): Promise<RiskResponse> {
  const formData = new FormData();
  formData.append('surgery_csv', surgeryCsv);
  formData.append('package_csv', packageCsv);

  const response = await client.post<RiskResponse>('/risk-assessment', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return response.data;
}

export function isApiError(error: unknown): error is ApiError {
  return typeof error === 'object' && error !== null && 'detail' in error;
}

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const axiosError = error as AxiosError<ApiError>;
    if (axiosError.response?.data?.detail) {
      return axiosError.response.data.detail;
    }
    return axiosError.message;
  }
  if (error instanceof Error) {
    return error.message;
  }
  return 'Unknown error';
}

export default client;