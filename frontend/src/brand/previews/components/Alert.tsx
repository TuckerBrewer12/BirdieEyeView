import { ArrowRight, CircleAlert, CircleCheck, Info } from "lucide-react";
import { Alert, AlertAction, AlertDescription, AlertRetry, AlertTitle } from "@/brand/components/Alert";
import { Button } from "@/brand/components/Button";

const ALERTS = [
  {
    tone: "success",
    Icon: CircleCheck,
    title: "Round saved",
    body: "Half Moon Bay · 78 (+6)",
    use: "Green: something you did went through. Round saved, friend request sent, password changed.",
  },
  {
    tone: "info",
    Icon: Info,
    title: "Course not linked",
    body: "Link a course to see par-based stats.",
    use: "Blue: information or a next step, nothing is wrong. Check your email, round not linked to a course, the handicap note.",
  },
  {
    tone: "warning",
    Icon: CircleAlert,
    title: "2 scores to check",
    body: "Low confidence on holes 4 and 11.",
    use: "Amber: needs a look, but you can carry on or recover. Scores to check, a scan that couldn't read the card, offline.",
  },
  {
    tone: "danger",
    Icon: CircleAlert,
    title: "Couldn't save this round",
    body: "Check your connection and try again.",
    use: "Red: something failed and needs Retry or a fix. Couldn't load, couldn't save, wrong password.",
  },
] as const;

export default function AlertPreview() {
  return (
    <>
      <div className="text-label font-semibold text-muted-foreground">Alert · solid (default)</div>
      {ALERTS.map(({ tone, Icon, title, body, use }) => (
        <div key={tone} className="grid gap-2 md:grid-cols-2 md:items-center md:gap-4">
          <Alert tone={tone}>
            <Icon />
            <AlertTitle>{title}</AlertTitle>
            <AlertDescription>{body}</AlertDescription>
          </Alert>
          <p className="text-body text-muted-foreground">{use}</p>
        </div>
      ))}

      <div className="mt-2 text-label font-semibold text-muted-foreground">Alert · outline variant</div>
      {ALERTS.map(({ tone, Icon, title, body }) => (
        <Alert key={tone} tone={tone} variant="outline">
          <Icon />
          <AlertTitle>{title}</AlertTitle>
          <AlertDescription>{body}</AlertDescription>
        </Alert>
      ))}

      <div className="mt-2 text-label font-semibold text-muted-foreground">Alert · with an action</div>
      <Alert tone="danger">
        <AlertDescription>We couldn&apos;t load your rounds.</AlertDescription>
        <AlertRetry onClick={() => {}} />
      </Alert>
      <Alert tone="warning">
        <CircleAlert />
        <AlertTitle>Couldn&apos;t read this card</AlertTitle>
        <AlertDescription>Try a flatter, brighter photo.</AlertDescription>
        <AlertAction>
          <Button variant="outline">
            Try another photo
            <ArrowRight data-icon="inline-end" />
          </Button>
        </AlertAction>
      </Alert>
      <Alert tone="info">
        <AlertTitle>Course not linked</AlertTitle>
        <AlertDescription>Link a course to see par-based stats.</AlertDescription>
        <AlertAction>
          <Button size="sm" variant="secondary">
            Link course
          </Button>
        </AlertAction>
      </Alert>
    </>
  );
}
