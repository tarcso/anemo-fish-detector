export type LibraryVideo = {
  id: string;
  filename: string;
  content_type: string;
  size: number;
  duration: number;
  timestamp: string;
  has_analysis: boolean;
  analysis_status?: string;
};

export function listVideos(api: string, token: string, fetcher?: typeof fetch, page?: number): Promise<LibraryVideo[]>;
export function playbackUrl(api: string, token: string, id: string): Promise<string>;
export type Detection = { time: number; box: [number, number, number, number]; confidence: number; track_id: number | null };
export type Analysis = { duration: number; detections: Detection[]; summary: { unique_track_count: number; max_n: number; presence_intervals: [number, number][] } };
export function getAnalysis(api: string, token: string, id: string, fetcher?: typeof fetch): Promise<Analysis | null>;
export function analyzeVideo(api: string, token: string, id: string, options?: { rerun?: boolean; fetcher?: typeof fetch }): Promise<Analysis>;
export function waitForAnalysis(api: string, getToken: () => Promise<string>, id: string, signal?: AbortSignal): Promise<Analysis>;
export function deleteVideo(api: string, token: string, id: string, fetcher?: typeof fetch): Promise<void>;
export const ANALYSIS_TIMEOUT_MS: number;
