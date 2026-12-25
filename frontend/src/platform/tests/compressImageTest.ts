import { expect, it } from "vitest";
import { compressImageForUpload } from "../compressImage";
import { uploadSize } from "../uploadSize";

const card = new File(["raw"], "card.heic", { type: "image/heic" });
const encodesTo = (text: string) => async () => new Blob([text], { type: "image/jpeg" });
const cannotEncode = async () => null;
const breaks = async () => {
  throw new Error("no decoder");
};

it("sends the first encoder's photo as a JPEG", async () => {
  const sent = await compressImageForUpload(card, [encodesTo("worker"), encodesTo("page!")]);

  expect(sent.name).toBe("card.jpg");
  expect(sent.type).toBe("image/jpeg");
  expect(sent.size).toBe("worker".length);
});

it.each([
  ["cannot encode", cannotEncode],
  ["breaks", breaks],
])("falls back to the page when the worker %s", async (_, worker) => {
  const sent = await compressImageForUpload(card, [worker, encodesTo("page!")]);

  expect(sent.size).toBe("page!".length);
});

it("sends the photo as picked when nothing can encode it", async () => {
  expect(await compressImageForUpload(card, [breaks, cannotEncode])).toBe(card);
});

it.each([
  ["a PDF", "application/pdf"],
  ["a GIF", "image/gif"],
])("leaves %s alone", async (_, type) => {
  const file = new File(["raw"], "card", { type });

  expect(await compressImageForUpload(file, [encodesTo("worker")])).toBe(file);
});

it("caps the long edge at 2000 pixels and never enlarges", () => {
  expect(uploadSize(4032, 3024)).toEqual({ width: 2000, height: 1500 });
  expect(uploadSize(3024, 4032)).toEqual({ width: 1500, height: 2000 });
  expect(uploadSize(1600, 1200)).toEqual({ width: 1600, height: 1200 });
});
