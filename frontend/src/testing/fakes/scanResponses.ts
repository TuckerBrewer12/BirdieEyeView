import type { ScanDto, ScanPlayerChoiceDto } from "../../types/api";

export const SEVERAL_PLAYERS =
  "This card has more than one player. Enter your name as it is written on the card and scan again.";

export function playerChoiceFor(scans: readonly ScanDto[]): ScanPlayerChoiceDto {
  return {
    detail: SEVERAL_PLAYERS,
    code: "choose_player",
    players: scans.map((scan, i) => ({
      player: i + 1,
      hole_scores: scan.round.hole_scores.map((score) => ({ hole_number: score.hole_number, strokes: score.strokes })),
    })),
  };
}

export function chosenPlayer(userContext: string | undefined): number | null {
  const chosen = /\bI am player (\d+)\b/i.exec(userContext ?? "");
  return chosen ? Number(chosen[1]) : null;
}
