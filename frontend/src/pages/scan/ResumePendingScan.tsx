import { useCallback } from "react";
import { useNavigate } from "react-router-dom";
import { useResumePendingScan } from "./useResumePendingScan";

export function ResumePendingScan() {
  const navigate = useNavigate();
  useResumePendingScan(useCallback(() => void navigate("/scan", { replace: true }), [navigate]));
  return null;
}
