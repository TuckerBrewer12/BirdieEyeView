import { memo } from "react";
import {
  Alert,
  AlertDescription,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Collection,
} from "@/brand";
import type { Friendship } from "@/data/friendsModel";
import { FriendRow } from "./FriendRow";

interface FriendsCardProps {
  friends: Friendship[];
  loading: boolean;
  loadError: string | null;
  showEmpty: boolean;
  onRest: (friendId: string) => void;
}

export const FriendsCard = memo(function FriendsCard({ friends, loading, loadError, showEmpty, onRest }: FriendsCardProps) {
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
        renderItem={(friend) => <FriendRow friend={friend.other} onRest={onRest} />}
      />
    </Card>
  );
});
