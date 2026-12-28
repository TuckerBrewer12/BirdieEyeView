import { cn } from "@/brand/cn";
import { Card, CardAction, CardHeader, CardTitle, PickerMenu, RadarChart, StatValue } from "@/brand";
import { verdictTextClass } from "@/brand/theme";
import type { ProfileViewModel } from "../useProfileViewModel";
import {
  comparisonFromKey,
  comparisonKey,
  comparisonName,
  comparisonOptions,
  comparisonTargets,
  SHAPE_COPY,
  friendNote,
  shapeLabel,
  standingGroups,
  standingLines,
} from "../profilePresent";

export function ShapeCard({ profile }: { profile: ProfileViewModel }) {
  const name = comparisonName(profile.comparison, profile.selectedFriend);
  const note = profile.friendComparison ? friendNote(profile.friendComparison, profile.selectedFriend) : null;
  const options = comparisonOptions(profile.friends);
  const { ahead, judged } = profile.standing;
  const showStanding = profile.compared && judged > 0;
  const lines = standingLines(judged, name);

  return (
    <Card size="lg" data-slot="shape-card" className="@container gap-4 px-(--card-spacing)">
      <CardHeader className="items-center px-0">
        <CardTitle level={2} className="text-body-lg font-semibold">
          {SHAPE_COPY.title}
        </CardTitle>
        <CardAction wrap className="flex items-center gap-2">
          {profile.comparison != null && (
            <PickerMenu
              aria-label={SHAPE_COPY.compareWith}
              prefix={SHAPE_COPY.compareWithPrefix}
              label={name ?? ""}
              value={comparisonKey(profile.comparison, profile.selectedFriend)}
              options={options}
              onOpen={() => profile.fetchAhead(comparisonTargets(profile.friends))}
              onChange={(key) => {
                const picked = comparisonFromKey(key);
                if (picked) profile.pickComparison(picked.value, picked.friendId);
              }}
            />
          )}
        </CardAction>
      </CardHeader>

      {note && <p className="text-body text-muted-foreground">{note}</p>}

      <div className="flex flex-col gap-5 @3xl:flex-row @3xl:items-center @3xl:gap-8">
        <RadarChart
          className="@3xl:max-w-radar"
          aria-label={shapeLabel(name)}
          benchmarkTone={profile.comparison === "friend" ? "friend" : "benchmark"}
          axes={profile.radar.map((entry) => ({
            label: entry.axis,
            value: entry.value,
            benchmark: profile.compared ? entry.benchmark : null,
            verdict: entry.verdict,
            valueLabel: entry.userRaw,
            benchmarkLabel: entry.benchRaw,
          }))}
          empty={SHAPE_COPY.empty}
        />

        {showStanding && (
          <div data-slot="shape-standing" className="flex flex-1 flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <span className="flex items-baseline gap-1.5">
                <StatValue size="card">{ahead.length}</StatValue>
                <span className="text-lg font-semibold text-muted-foreground">{lines.of}</span>
              </span>
              <span className="text-base text-foreground-secondary">{lines.ahead}</span>
            </div>
            {standingGroups(profile.standing).map((group) => (
              <div key={group.title} className="flex flex-col gap-2.5 border-t border-border pt-3.5">
                <span className={cn("text-base font-bold", verdictTextClass(group.tone))}>{group.title}</span>
                {group.rows.map((row) => (
                  <div key={row.axis} className="flex justify-between text-base">
                    <span>{row.axis}</span>
                    <span className="text-body-lg text-muted-foreground">
                      <b className={cn("text-base", verdictTextClass(group.tone))}>{row.mine}</b> {row.against}
                    </span>
                  </div>
                ))}
              </div>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}
