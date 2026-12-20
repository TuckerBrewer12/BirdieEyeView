import { playerChoiceOf } from "@/domain/scan";
import { cardPlayers } from "@/testing/fixtures/scan";
import { ScanPlayerStep } from "../components/ScanPlayerStep";

const noop = () => {};

export default function ScanPlayerStepPreview() {
  return <ScanPlayerStep choice={playerChoiceOf(cardPlayers)} onSelect={noop} onConfirm={noop} onBack={noop} />;
}
