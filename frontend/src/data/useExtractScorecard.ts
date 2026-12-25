import { useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";
import { mutationKeys } from "./queryKeys";
import { scanRepository, type ExtractRequest, type ScanRepository } from "./scanRepository";
import { cardTextInFlight } from "./useCardText";

type ExtractPhotoRequest = ExtractRequest & { photoId: string };

export function useExtractScorecard(repository: ScanRepository = scanRepository) {
  const client = useQueryClient();
  return useMutation({
    mutationKey: mutationKeys.extractScorecard,
    mutationFn: async ({ photoId, ...request }: ExtractPhotoRequest) =>
      repository.extract({
        ...request,
        ocrText: request.ocrText ?? (await cardTextInFlight(client, photoId, request.signal)),
      }),
  });
}

export function useIsExtractingScorecard(): boolean {
  return useIsMutating({ mutationKey: mutationKeys.extractScorecard }) > 0;
}
