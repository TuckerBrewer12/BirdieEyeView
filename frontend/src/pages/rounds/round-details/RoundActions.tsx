import { ChevronLeft, Link2, MoreHorizontal, Pencil, Share, Trash2 } from "lucide-react";
import {
  Button,
  ButtonGroup,
  ConfirmDialog,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/brand";

export interface RoundActionsProps {
  editMode: boolean;
  saving: boolean;
  confirmDelete: boolean;
  deleting: boolean;
  sharing: boolean;
  deleteLine: string;
  canLink: boolean;
  onEdit: () => void;
  onSave: () => void;
  onCancelEdit: () => void;
  onShare: () => void;
  onLink: () => void;
  onDelete: () => void;
  onConfirmDelete: () => void;
  onCancelDelete: () => void;
  onBack: () => void;
}

export function BackToRounds({ onClick }: { onClick: () => void }) {
  return (
    <Button variant="outline" onClick={onClick}>
      <ChevronLeft data-icon="inline-start" />
      Rounds
    </Button>
  );
}

function MoreMenu({
  variant,
  canLink,
  onLink,
  onDelete,
}: {
  variant: "outline" | "grouped";
  canLink: boolean;
  onLink: () => void;
  onDelete: () => void;
}) {
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger variant={variant} chevron={false} size="icon" aria-label="More actions">
        <MoreHorizontal />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-52">
        {canLink && (
          <DropdownMenuItem onClick={onLink}>
            <Link2 />
            Link to a course
          </DropdownMenuItem>
        )}
        <DropdownMenuItem destructive onClick={onDelete}>
          <Trash2 />
          Delete round
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

export function RoundActions({
  editMode,
  saving,
  confirmDelete,
  deleting,
  sharing,
  deleteLine,
  canLink,
  onEdit,
  onSave,
  onCancelEdit,
  onShare,
  onLink,
  onDelete,
  onConfirmDelete,
  onCancelDelete,
  onBack,
}: RoundActionsProps) {
  return (
    <div data-slot="round-actions" className="flex items-center justify-between gap-3">
      <BackToRounds onClick={onBack} />

      {editMode ? (
        <div className="flex items-center gap-2">
          <Button variant="outline" onClick={onCancelEdit}>
            Cancel
          </Button>
          <Button disabled={saving} onClick={onSave}>
            {saving ? "Saving…" : "Save"}
          </Button>
        </div>
      ) : (
        <>
          <div role="group" aria-label="Round actions" className="flex items-center gap-2 md:hidden">
            <Button variant="outline" size="icon" aria-label="Edit" onClick={onEdit}>
              <Pencil />
            </Button>
            <Button variant="outline" size="icon" aria-label="Share" disabled={sharing} onClick={onShare}>
              <Share />
            </Button>
            <MoreMenu variant="outline" canLink={canLink} onLink={onLink} onDelete={onDelete} />
          </div>
          <ButtonGroup aria-label="Round actions" className="max-md:hidden">
            <Button variant="grouped" onClick={onEdit}>
              <Pencil data-icon="inline-start" />
              Edit
            </Button>
            <Button variant="grouped" disabled={sharing} onClick={onShare}>
              <Share data-icon="inline-start" />
              Share
            </Button>
            <MoreMenu variant="grouped" canLink={canLink} onLink={onLink} onDelete={onDelete} />
          </ButtonGroup>
        </>
      )}

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={(open) => {
          if (!open) onCancelDelete();
        }}
        title="Delete this round?"
        detail={`${deleteLine}. Your stats and handicap will update. This can’t be undone.`}
        confirmLabel={deleting ? "Deleting…" : "Delete round"}
        pending={deleting}
        onConfirm={onConfirmDelete}
      />
    </div>
  );
}
