import { configurePreferenceStorage } from "@/data/devicePreferences";
import { configurePhotoUpload } from "@/data/photoUpload";
import { configureTabStorage } from "@/data/tabStorage";
import { configureApiBaseUrl } from "@/lib/apiBase";
import { configureSessionStorage } from "@/lib/sessionToken";
import { compressImageForUpload } from "./compressImage";

configureApiBaseUrl(import.meta.env.VITE_API_BASE_URL as string | undefined);

function browserLocalStorage() {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

function browserTabStorage() {
  if (typeof window === "undefined") return null;
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

configureSessionStorage(browserLocalStorage());
configurePreferenceStorage(browserLocalStorage());
configureTabStorage(browserTabStorage());

configurePhotoUpload(compressImageForUpload);
