import { useMutation, useMutationState, useQueryClient, type Mutation, type MutationState } from "@tanstack/react-query";
import type { FailedScanAttempt, ScanReportStatus } from "@/domain/scanReport";
import { USER_FACING_ERRORS } from "@/lib/userFacingErrors";
import { mutationKeys } from "./queryKeys";
import { scanReportRepository, type ScanReportRepository } from "./scanReportRepository";

export interface FailedScanReport {
  available: boolean;
  photos: number;
  status: ScanReportStatus;
  error: string | null;
  submit: () => void;
}

const SENT_REPORT_KEPT_MS = 30 * 60 * 1000;

const STATUS: Record<MutationState["status"], ScanReportStatus> = {
  idle: "idle",
  pending: "sending",
  success: "sent",
  error: "failed",
};

const filters = { mutationKey: mutationKeys.reportScan, exact: true };

interface Send {
  retryKey: string | undefined;
  status: ScanReportStatus;
  error: string | undefined;
}

function sendOf({ state }: Mutation): Send {
  const sent = state.variables as FailedScanAttempt | undefined;
  return { retryKey: sent?.retryKey, status: STATUS[state.status], error: state.error?.message };
}

function latestSends(attempts: readonly FailedScanAttempt[], sends: readonly Send[]): (Send | undefined)[] {
  return attempts.map(({ retryKey }) => sends.filter((send) => send.retryKey === retryKey).at(-1));
}

function overallStatus(sends: readonly (Send | undefined)[]): ScanReportStatus {
  const has = (status: ScanReportStatus) => sends.some((send) => send?.status === status);
  if (has("sending")) return "sending";
  if (has("failed")) return "failed";
  return has("sent") ? "sent" : "idle";
}

export function useFailedScanReport(
  attempts: readonly FailedScanAttempt[],
  repository: ScanReportRepository = scanReportRepository,
): FailedScanReport {
  const queryClient = useQueryClient();
  const { mutate } = useMutation({
    mutationKey: mutationKeys.reportScan,
    mutationFn: (sent: FailedScanAttempt) => repository.submit(sent),
    gcTime: SENT_REPORT_KEPT_MS,
  });
  const latest = latestSends(attempts, useMutationState({ filters, select: sendOf }));
  const status = overallStatus(latest);
  const failed = latest.find((send) => send?.status === "failed");

  const submit = () => {
    const sends = latestSends(attempts, queryClient.getMutationCache().findAll(filters).map(sendOf));
    attempts.forEach((attempt, i) => {
      const sent = sends[i]?.status;
      if (sent !== "sending" && sent !== "sent") mutate(attempt);
    });
  };

  return {
    available: attempts.length > 0,
    photos: attempts.length,
    status,
    error: status === "failed" ? (failed?.error ?? USER_FACING_ERRORS.reportNotSaved) : null,
    submit,
  };
}
