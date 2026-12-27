import type { QueryClient } from "@tanstack/react-query";
import { photoReadFailure, UnreadPhotosError } from "@/lib/scanReports";
import type { ScanDto } from "@/types/api";
import { queryKeys } from "./queryKeys";
import type { ExtractRequest, ScanRepository } from "./scanRepository";
import type { PickedPhoto } from "./useCardText";

export interface TwoPhotoRequest extends Omit<ExtractRequest, "photo" | "ocrText" | "secondOcrText"> {
  photos: readonly [PickedPhoto, PickedPhoto];
}

const cancelled = () => new DOMException("The read was stopped.", "AbortError");

function stopIfCancelled(signal?: AbortSignal): void {
  if (signal?.aborted) throw cancelled();
}

function untilCancelled<T>(work: Promise<T>, signal?: AbortSignal): Promise<T> {
  return new Promise((resolve, reject) => {
    signal?.addEventListener("abort", () => reject(cancelled()));
    work.then(resolve, reject);
  });
}

const hasText = (text: string | null | undefined): text is string => Boolean(text?.trim());

async function textOf(
  photo: PickedPhoto,
  repository: ScanRepository,
  client: QueryClient,
  signal?: AbortSignal,
): Promise<string> {
  const queryKey = queryKeys.scanText(photo.id);
  const read = <Text extends string | null>(queryFn: () => Promise<Text>) =>
    client.fetchQuery({ queryKey, queryFn, staleTime: 0, retry: false });

  const early = client.getQueryState<string | null>(queryKey);
  if (hasText(early?.data)) return early.data;
  if (early && early.fetchStatus !== "idle") {
    const alreadySecondTry = early.dataUpdateCount + early.errorUpdateCount > 0;
    const text = await read(() => repository.readText(photo.file)).catch((error: unknown) => {
      if (alreadySecondTry) throw error;
      return null;
    });
    if (hasText(text)) return text;
    stopIfCancelled(signal);
  }
  return read(() => repository.readPhotoText(photo.file));
}

function whyUnread(first: PromiseSettledResult<string>, second: PromiseSettledResult<string>): unknown {
  const [firstError, secondError] = [first, second].map((read): unknown =>
    read.status === "rejected" ? read.reason : null,
  );
  const photos = [...photoReadFailure(1, firstError), ...photoReadFailure(2, secondError)];
  return photos.length > 0 ? new UnreadPhotosError(photos) : (firstError ?? secondError);
}

export async function readTwoPhotos(
  { photos, ...request }: TwoPhotoRequest,
  repository: ScanRepository,
  client: QueryClient,
): Promise<ScanDto> {
  const { signal } = request;
  stopIfCancelled(signal);
  const [first, second] = await untilCancelled(
    Promise.allSettled([
      textOf(photos[0], repository, client, signal),
      textOf(photos[1], repository, client, signal),
    ]),
    signal,
  );
  if (first.status === "rejected" || second.status === "rejected") throw whyUnread(first, second);
  return repository.extract({
    ...request,
    photo: photos[0].file,
    ocrText: first.value,
    secondOcrText: second.value,
  });
}
