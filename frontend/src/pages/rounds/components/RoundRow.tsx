import { useNavigate } from "react-router-dom";
import { Collapse, RoundPreview, useFromBreakpoint } from "@/brand";
import type { RoundSummary } from "@/domain";
import { useRestingInView } from "@/lib/useRestingInView";
import type { RoundsPageViewModel } from "../useRoundsPageViewModel";
import { LinkCoursePanel } from "./LinkCoursePanel";

interface RoundRowProps {
  userId: string;
  round: RoundSummary;
  viewModel: RoundsPageViewModel;
}

export function RoundRow({ userId, round, viewModel }: RoundRowProps) {
  const navigate = useNavigate();
  const linkInline = useFromBreakpoint("md");
  const row = useRestingInView<HTMLDivElement>(() => viewModel.fetchAhead(round.id));

  return (
    <div ref={row}>
      <RoundPreview
        round={round}
        records={viewModel.recordsFor(round.id)}
        onClick={() => void navigate(`/rounds/${round.id}`)}
        onLinkClick={() => viewModel.toggleLink(round.id)}
      />
      {linkInline && (
        <Collapse open={viewModel.isLinkOpen(round.id)}>
          <div className="max-w-115 pr-5 pb-4 pl-18">
            <LinkCoursePanel
              userId={userId}
              roundId={round.id}
              onClose={viewModel.closeLink}
              onLinked={viewModel.closeLink}
            />
          </div>
        </Collapse>
      )}
    </div>
  );
}
