import { useQuery, type QueryClient } from "@tanstack/react-query";
import { queryKeys } from "./queryKeys";
import { scanRepository, type ScanRepository } from "./scanRepository";

export interface PickedPhoto {
  id: string;
  file: File;
}

export function useCardText(
  photo: PickedPhoto | null,
  repository: ScanRepository = scanRepository,
): string | null {
  const { data } = useQuery({
    queryKey: queryKeys.scanText(photo?.id ?? null),
    queryFn: () => repository.readText(photo!.file),
    enabled: photo != null,
    staleTime: Infinity,
    retry: false,
  });
  return data ?? null;
}

export const CARD_TEXT_WAIT_MS = 12_000;

export async function cardTextInFlight(
  client: QueryClient,
  photoId: string,
  signal?: AbortSignal,
): Promise<string | null> {
  signal?.throwIfAborted();
  const read = client.getQueryCache().find<string | null>({ queryKey: queryKeys.scanText(photoId) });
  if (read?.state.fetchStatus !== "fetching") return read?.state.data ?? null;
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => resolve(null), CARD_TEXT_WAIT_MS);
    signal?.addEventListener("abort", () => reject(signal.reason), { once: true });
    void Promise.resolve(read.promise)
      .then((text) => resolve(text ?? null), () => resolve(null))
      .finally(() => clearTimeout(timer));
  });
}
