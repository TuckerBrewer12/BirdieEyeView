import PhotoWorker from "./compressImage.worker?worker&inline";
import { UPLOAD_QUALITY, uploadSize } from "./uploadSize";

export type EncodePhoto = (photo: File) => Promise<Blob | null>;

async function encodeInWorker(photo: File): Promise<Blob | null> {
  if (typeof OffscreenCanvas === "undefined") return null;
  const worker = new PhotoWorker();
  try {
    return await new Promise<Blob | null>((resolve, reject) => {
      worker.onmessage = ({ data }: MessageEvent<Blob | null>) => resolve(data);
      worker.onerror = () => reject(new Error("Photo worker failed"));
      worker.postMessage(photo);
    });
  } finally {
    worker.terminate();
  }
}

async function encodeOnPage(photo: File): Promise<Blob | null> {
  const objectUrl = URL.createObjectURL(photo);
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error("Failed to decode image"));
      el.src = objectUrl;
    });
    if (!img.naturalWidth || !img.naturalHeight) return null;

    const { width, height } = uploadSize(img.naturalWidth, img.naturalHeight);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    if (!context) return null;
    context.drawImage(img, 0, 0, width, height);
    return await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, "image/jpeg", UPLOAD_QUALITY));
  } finally {
    URL.revokeObjectURL(objectUrl);
  }
}

export async function compressImageForUpload(
  file: File,
  encoders: readonly EncodePhoto[] = [encodeInWorker, encodeOnPage],
): Promise<File> {
  if (!file.type.startsWith("image/") || file.type === "image/gif") return file;

  for (const encode of encoders) {
    const blob = await encode(file).catch(() => null);
    if (blob) {
      const base = file.name.replace(/\.[^.]+$/, "") || "upload";
      return new File([blob], `${base}.jpg`, { type: "image/jpeg", lastModified: Date.now() });
    }
  }
  return file;
}
