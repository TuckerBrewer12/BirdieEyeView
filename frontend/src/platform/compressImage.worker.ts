import { UPLOAD_QUALITY, uploadSize } from "./uploadSize";

async function encode(photo: File): Promise<Blob | null> {
  const bitmap = await createImageBitmap(photo, { imageOrientation: "from-image" });
  const { width, height } = uploadSize(bitmap.width, bitmap.height);
  const canvas = new OffscreenCanvas(width, height);
  const context = canvas.getContext("2d");
  if (!context) return null;
  context.imageSmoothingQuality = "high";
  context.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();
  return canvas.convertToBlob({ type: "image/jpeg", quality: UPLOAD_QUALITY });
}

self.onmessage = ({ data: photo }: MessageEvent<File>) => {
  void encode(photo)
    .catch(() => null)
    .then((blob) => self.postMessage(blob));
};
