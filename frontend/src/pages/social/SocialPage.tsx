import { useNavigate } from "react-router-dom";
import {
  Alert,
  AlertDescription,
  Button,
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardTitle,
  CountBadge,
  Field,
  FieldError,
  Input,
  PageHeader,
  PageTitle,
} from "@/brand";
import { pluralize } from "@/domain/format";
import { FriendsCard } from "./components/FriendsCard";
import { YourCode } from "./components/YourCode";
import { requestsLabel } from "./present";
import { useSocialPageViewModel } from "./useSocialPageViewModel";

const CODE_INPUT = "friend-code";

interface SocialPageProps { userId: string; }

export function SocialPage({ userId }: SocialPageProps) {
  const navigate = useNavigate();
  const viewModel = useSocialPageViewModel(userId);
  const codeError = viewModel.codeMissing ? "Enter a friend code first." : viewModel.sendError;

  return (
    <div>
      <PageHeader title="Social" subtitle={pluralize(viewModel.friends.length, "friend")} revealAt={100} />

      <div className="flex max-w-2xl flex-col gap-4 pb-6">
        <div className="flex items-center justify-between gap-3">
          <PageTitle>Social</PageTitle>
          <Button
            variant="outline"
            aria-label={requestsLabel(viewModel.openRequests)}
            onClick={() => void navigate("/inbox")}
          >
            Requests
            <CountBadge count={viewModel.openRequests} />
          </Button>
        </div>

        <Card>
          <CardHeader>
            <CardTitle level={2}>Add a friend</CardTitle>
            <CardAction className="hidden self-center md:block">
              <YourCode code={viewModel.myCode} />
            </CardAction>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            <form
              onSubmit={(event) => {
                event.preventDefault();
                viewModel.sendRequest();
              }}
            >
              <Field>
                <div className="flex items-center gap-2">
                  <Input
                    id={CODE_INPUT}
                    size="inline"
                    value={viewModel.friendCode}
                    onChange={(event) => viewModel.setFriendCode(event.target.value)}
                    placeholder="Friend’s code"
                    aria-label="Friend code"
                    autoComplete="off"
                    aria-invalid={codeError ? true : undefined}
                    aria-describedby={codeError ? `${CODE_INPUT}-error` : undefined}
                  />
                  <Button type="submit" disabled={viewModel.sending}>
                    {viewModel.sending ? "Sending…" : "Send"}
                  </Button>
                </div>
                <FieldError id={`${CODE_INPUT}-error`}>{codeError}</FieldError>
              </Field>
            </form>

            {viewModel.sent && (
              <Alert tone="success">
                <AlertDescription>Friend request sent. You'll find it under Requests.</AlertDescription>
              </Alert>
            )}

            <div className="border-t border-border pt-3 md:hidden">
              <YourCode code={viewModel.myCode} />
            </div>
          </CardContent>
        </Card>

        <FriendsCard
          friends={viewModel.friends}
          loading={viewModel.loading}
          loadError={viewModel.loadError}
          showEmpty={viewModel.showEmpty}
          onRest={viewModel.fetchAhead}
        />
      </div>
    </div>
  );
}
