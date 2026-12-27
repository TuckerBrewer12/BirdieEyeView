import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { preparePhotoForUpload } from "@/data/photoUpload";
import { scanReportRepository, type ScanReportRepository } from "@/data/scanReportRepository";
import { scanRepository, type ScanRepository } from "@/data/scanRepository";
import { useCardText, type PickedPhoto } from "@/data/useCardText";
import { forgetPendingScan, keepScanForSignIn } from "@/data/pendingScan";
import { Round } from "@/domain";
import { useExtractScorecard } from "@/data/useExtractScorecard";
import { useFailedScanReport, type FailedScanReport } from "@/data/useFailedScanReport";
import type { FailedScanAttempt } from "@/domain/scanReport";
import { failedScanAttempt, scanFailureOf } from "@/lib/scanReports";
import {
  NO_CARD_FACTS,
  PlayerChoiceNeeded,
  SCAN_STEPS,
  SCAN_STEP_HOLD_MS,
  cardContext,
  cardRows,
  playedNineOf,
  scanHoleCount,
  scanOnNine,
  scanStepAt,
  type CardFacts,
  playerChoiceOf,
  type PlayerChoice,
} from "@/domain/scan";

export interface TryItYourselfViewModel {
  step: "upload" | "processing" | "player" | "review";
  photo: File | null;
  error: string | null;
  report: FailedScanReport;
  card: CardFacts;
  setCard: (patch: Partial<CardFacts>) => void;
  pickPhoto: (photo: File) => void;
  extract: () => void;
  reset: () => void;

  playerChoice: PlayerChoice | null;
  selectPlayer: (player: number) => void;
  confirmPlayer: () => void;
  backToCard: () => void;

  phase: number;
  phaseLabel: string;

  round: Round | null;
  hasScores: boolean;
}

export function useTryItYourselfViewModel(
  repository: ScanRepository = scanRepository,
  reports: ScanReportRepository = scanReportRepository,
): TryItYourselfViewModel {
  const [photo, setPhoto] = useState<PickedPhoto | null>(null);
  const [card, setCardFacts] = useState<CardFacts>(NO_CARD_FACTS);
  const setCard = useCallback(
    (patch: Partial<CardFacts>) => setCardFacts((current) => ({ ...current, ...patch })),
    [],
  );
  const [phase, setPhase] = useState(0);
  const latestPick = useRef(0);
  const extraction = useExtractScorecard(repository);
  const [failedScan, setFailedScan] = useState<FailedScanAttempt | null>(null);
  const report = useFailedScanReport(failedScan ? [failedScan] : [], reports);

  const cardText = useCardText(photo, repository);

  const [selectedPlayer, setSelectedPlayer] = useState<number | null>(null);
  const offered = extraction.error instanceof PlayerChoiceNeeded ? extraction.error.players : null;
  const playerChoice = useMemo(() => {
    if (!offered) return null;
    const choice = playerChoiceOf(offered);
    return selectedPlayer == null ? choice : { ...choice, selected: selectedPlayer };
  }, [offered, selectedPlayer]);
  const step = extraction.isPending ? "processing" : extraction.data ? "review" : playerChoice ? "player" : "upload";

  useEffect(() => {
    if (step !== "processing") return;
    const timer = setInterval(
      () => setPhase((current) => Math.min(current + 1, SCAN_STEPS.length - 1)),
      SCAN_STEP_HOLD_MS,
    );
    return () => {
      clearInterval(timer);
      setPhase(0);
    };
  }, [step]);

  const { reset: resetExtraction, mutate } = extraction;

  const pickPhoto = useCallback(
    (picked: File) => {
      const pick = ++latestPick.current;
      resetExtraction();
      setFailedScan(null);
      void preparePhotoForUpload(picked).then((file) => {
        if (pick === latestPick.current) setPhoto({ id: `${pick}`, file });
      });
    },
    [resetExtraction],
  );

  const readCard = useCallback(
    (player: number | null) => {
      if (!photo) return;
      const pick = latestPick.current;
      setFailedScan(null);
      setSelectedPlayer(null);
      mutate(
        { photo: photo.file, userContext: cardContext(card, player), ocrText: cardText },
        {
          onSuccess: (scan) => {
            if (pick === latestPick.current) keepScanForSignIn({ scan, holes: card.holes, rows: cardRows(card) });
          },
          onError: (error) => {
            if (pick !== latestPick.current || error instanceof PlayerChoiceNeeded) return;
            setFailedScan(failedScanAttempt(photo.file, scanFailureOf(error)));
          },
        },
      );
    },
    [photo, card, cardText, mutate],
  );

  const extract = useCallback(() => readCard(null), [readCard]);

  const chosen = playerChoice?.selected;
  const confirmPlayer = useCallback(() => {
    if (chosen != null) readCard(chosen);
  }, [chosen, readCard]);

  const reset = useCallback(() => {
    latestPick.current += 1;
    setPhoto(null);
    setCardFacts(NO_CARD_FACTS);
    setFailedScan(null);
    forgetPendingScan();
    resetExtraction();
  }, [resetExtraction]);

  const result = extraction.data;
  const round = useMemo(() => {
    if (!result) return null;
    const nine = playedNineOf(card.holes, result.round.hole_scores.map((score) => score.hole_number));
    return Round.fromScan(scanOnNine(result, nine, scanHoleCount(result)).round, nine);
  }, [result, card.holes]);

  return {
    step,
    photo: photo?.file ?? null,
    error: playerChoice ? null : (extraction.error?.message ?? null),
    report,
    card,
    setCard,
    pickPhoto,
    extract,
    reset,

    playerChoice,
    selectPlayer: setSelectedPlayer,
    confirmPlayer,
    backToCard: resetExtraction,

    phase,
    phaseLabel: scanStepAt(phase).label,

    round,
    hasScores: (round?.holes.length ?? 0) > 0,
  };
}
