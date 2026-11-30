export type LibraryVideo = {
  id: string;
  filename: string;
  content_type: string;
  size: number;
  duration: number;
  timestamp: string;
};

export function listVideos(api: string, token: string, fetcher?: typeof fetch, page?: number): Promise<LibraryVideo[]>;
export function playbackUrl(api: string, token: string, id: string): Promise<string>;
