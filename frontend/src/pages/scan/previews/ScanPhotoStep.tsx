import { NO_CARD_FACTS } from "@/domain/scan";
import { SECOND_PHOTO_UNREAD, unreadCardMessage, unreadCardReply } from "@/testing/fakes/scanResponses";
import { ScanPhotoStepPhone, ScanPhotoStepWide } from "../components/ScanPhotoStep";

const noop = () => {};
const photo = new File(["card"], "physical-card.jpg", { type: "image/jpeg" });
const previewUrl = "/hero/physical-card.jpg";

const blank: Parameters<typeof ScanPhotoStepWide>[0]["step"] = {
  photo: null,
  pickPhoto: noop,
  removePhoto: noop,
  secondPhoto: null,
  pickSecondPhoto: noop,
  removeSecondPhoto: noop,
  extract: noop,
  error: null,
  photoFailures: [],
  report: { available: false, photos: 0, status: "idle", error: null, submit: noop },
  card: NO_CARD_FACTS,
  setCard: noop,
  courseSearch: { query: "", setQuery: noop, results: [], searching: false, reset: noop },
  presetCourse: null,
  pickPresetCourse: noop,
  clearPresetCourse: noop,
};

const failed = {
  ...blank,
  photo,
  error: unreadCardMessage({ reason: "HOLE_NOT_READ", holes: [7] }),
  report: { ...blank.report, available: true, photos: 1 },
};

const twoPhotos = { ...blank, photo, secondPhoto: new File(["card"], "back-side.jpg", { type: "image/jpeg" }) };

const { detail: message, failure } = unreadCardReply(SECOND_PHOTO_UNREAD);

const secondUnread: typeof blank = {
  ...twoPhotos,
  error: message,
  photoFailures: [{ photo: 2, message, about: "photo", failure: { ...failure, http_status: 422 } }],
  report: failed.report,
};

export default function ScanPhotoStepPreview() {
  return (
    <div className="flex max-w-4xl flex-col gap-6">
      <ScanPhotoStepWide step={blank} previewUrl={null} secondPreviewUrl={null} />
      <ScanPhotoStepWide step={failed} previewUrl={previewUrl} secondPreviewUrl={null} />
      <ScanPhotoStepWide step={twoPhotos} previewUrl={previewUrl} secondPreviewUrl={previewUrl} />
      <ScanPhotoStepWide step={secondUnread} previewUrl={previewUrl} secondPreviewUrl={previewUrl} />
      <div className="flex w-preview flex-col gap-4">
        <ScanPhotoStepPhone step={failed} previewUrl={previewUrl} secondPreviewUrl={null} />
        <ScanPhotoStepPhone step={secondUnread} previewUrl={previewUrl} secondPreviewUrl={previewUrl} />
      </div>
    </div>
  );
}
