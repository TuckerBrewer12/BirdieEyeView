import { Card, CardContent, CardHeader, CardTitle, RadarChart } from "@/brand";
import type { RadarEntry } from "@/domain";
import { PROFILE_EMPTY, PROFILE_TITLE, profileAxes } from "../present";

interface PlayerProfileCardProps {
  profile: RadarEntry[];
  compact?: boolean;
  className?: string;
}

export function PlayerProfileCard({ profile, compact = false, className }: PlayerProfileCardProps) {
  return (
    <Card data-slot="player-profile-card" className={className}>
      <CardHeader>
        <CardTitle>{PROFILE_TITLE}</CardTitle>
      </CardHeader>
      <CardContent>
        <RadarChart
          axes={profileAxes(profile)}
          empty={PROFILE_EMPTY}
          compact={compact}
          valueTone="neutral"
          aria-label="Your player profile"
        />
      </CardContent>
    </Card>
  );
}
