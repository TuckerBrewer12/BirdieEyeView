import { useIsMutating, useMutation, useQueryClient } from "@tanstack/react-query";
import { mutationKeys } from "./queryKeys";
import { readTwoPhotos, type TwoPhotoRequest } from "./readTwoPhotos";
import { scanRepository, type ExtractRequest, type ScanRepository } from "./scanRepository";

export function useExtractScorecard(repository: ScanRepository = scanRepository) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationKey: mutationKeys.extractScorecard,
    mutationFn: (request: ExtractRequest | TwoPhotoRequest) =>
      "photos" in request ? readTwoPhotos(request, repository, queryClient) : repository.extract(request),
  });
}

export function useIsExtractingScorecard(): boolean {
  return useIsMutating({ mutationKey: mutationKeys.extractScorecard }) > 0;
}
