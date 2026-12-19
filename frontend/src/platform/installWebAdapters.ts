import { configurePreferenceStorage } from "@/data/devicePreferences";
import { configurePhotoUpload } from "@/data/photoUpload";
import { configureApiBaseUrl, configureAppVersion } from "@/lib/apiBase";
import { configureSessionStorage } from "@/lib/sessionToken";
import { compressImageForUpload } from "./compressImage";

configureApiBaseUrl(import.meta.env.VITE_API_BASE_URL as string | undefined);
configureAppVersion(import.meta.env.VITE_APP_VERSION as string | undefined);

function browserLocalStorage() {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

configureSessionStorage(browserLocalStorage());
configurePreferenceStorage(browserLocalStorage());

configurePhotoUpload(compressImageForUpload);
