import { memo } from "react";
import { ChevronRight } from "lucide-react";
import { Link } from "react-router-dom";
import {
  Alert,
  AlertDescription,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Collection,
  PersonRow,
  RowButton,
} from "@/brand";
import { useFromBreakpoint } from "@/brand/useFromBreakpoint";
import type { Friendship } from "@/data/friendsModel";
import { compareLink, friendDetail, personInitials, personName } from "../present";

interface FriendsCardProps {
  friends: Friendship[];
  loading: boolean;
  loadError: string | null;
  showEmpty: boolean;
}

export const FriendsCard = memo(function FriendsCard({ friends, loading, loadError, showEmpty }: FriendsCardProps) {
  const wide = useFromBreakpoint("md");

  const renderFriend = (friend: Friendship) => {
    const name = personName(friend.other);
    const row = (
      <PersonRow
        name={name}
        initials={personInitials(friend.other)}
        detail={friendDetail(friend.other)}
        actions={
          wide ? (
            <Button variant="outline" size="sm" render={<Link to={compareLink(friend.other.id)} />} aria-label={`Compare with ${name}`}>
              Compare
            </Button>
          ) : (
            <ChevronRight aria-hidden className="size-4 text-muted-foreground" />
          )
        }
      />
    );
    if (wide) return row;
    return (
      <RowButton
        render={<Link to={compareLink(friend.other.id)} />}
        aria-label={`Compare with ${name}`}
        className="block w-full active:bg-muted"
      >
        {row}
      </RowButton>
    );
  };

  return (
    <Card className="pb-0">
      <CardHeader>
        <CardTitle level={2} className="flex items-baseline gap-2">
          Friends
          {friends.length > 0 && (
            <span className="font-normal text-muted-foreground">{friends.length}</span>
          )}
        </CardTitle>
      </CardHeader>

      {loadError && (
        <CardContent>
          <Alert tone="danger">
            <AlertDescription>{loadError}</AlertDescription>
          </Alert>
        </CardContent>
      )}

      <Collection
        layout="divided"
        className="border-t border-border"
        items={friends}
        keyFor={(friend) => friend.id}
        loading={loading}
        loadingLabel="Loading friends…"
        empty={showEmpty ? "No friends yet. Send a friend your code, or add theirs above." : undefined}
        renderItem={renderFriend}
      />
    </Card>
  );
});
