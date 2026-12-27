import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Button, PersonRow, RowButton, useFromBreakpoint } from "@/brand";
import type { Friendship } from "@/data/friendsModel";
import { useRestingInView } from "@/lib/useRestingInView";
import { compareLink, friendDetail, personInitials, personName } from "../present";

interface FriendRowProps {
  friend: Friendship["other"];
  onRest: (friendId: string) => void;
}

export function FriendRow({ friend, onRest }: FriendRowProps) {
  const wide = useFromBreakpoint("md");
  const seen = useRestingInView<HTMLDivElement>(() => onRest(friend.id));
  const name = personName(friend);
  const row = (
    <PersonRow
      name={name}
      initials={personInitials(friend)}
      detail={friendDetail(friend)}
      actions={
        wide ? (
          <Button variant="outline" size="sm" render={<Link to={compareLink(friend.id)} />} aria-label={`Compare with ${name}`}>
            Compare
          </Button>
        ) : (
          <ChevronRight aria-hidden className="size-4 text-muted-foreground" />
        )
      }
    />
  );
  return (
    <div ref={seen}>
      {wide ? (
        row
      ) : (
        <RowButton
          render={<Link to={compareLink(friend.id)} />}
          aria-label={`Compare with ${name}`}
          className="block w-full active:bg-muted"
        >
          {row}
        </RowButton>
      )}
    </div>
  );
}
