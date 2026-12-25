import { afterEach, describe, expect, it, vi } from "vitest";
import { scanRepository } from "../scanRepository";

const photo = new File(["card"], "card.jpg", { type: "image/jpeg" });

class FakeScanTransport {
  readonly forms: FormData[] = [];

  constructor() {
    vi.stubGlobal("fetch", this.send);
  }

  send: typeof fetch = async (_url, options) => {
    this.forms.push(options?.body as FormData);
    return Response.json({});
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

async function sentForm(ocrText: string | null): Promise<FormData> {
  const transport = new FakeScanTransport();
  await scanRepository.extract({ photo, ocrText, userContext: "my name is G", courseId: "course-1" });
  return transport.forms[0];
}

describe("scanRepository.extract", () => {
  it("sends the card text without the photo once the text is ready", async () => {
    expect(Object.fromEntries(await sentForm("| HOLE | 1 |"))).toEqual({
      ocr_text: "| HOLE | 1 |",
      course_id: "course-1",
      user_context: "my name is G",
    });
  });

  it.each([null, "", " \n "])("sends the photo when the card text is %j", async (ocrText) => {
    const form = await sentForm(ocrText);

    expect([...form.keys()]).toEqual(["file", "course_id", "user_context"]);
    expect((form.get("file") as File).name).toBe("card.jpg");
  });
});
