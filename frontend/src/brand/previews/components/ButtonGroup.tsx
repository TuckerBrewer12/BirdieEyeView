import { MoreHorizontal, Pencil, Share } from "lucide-react";
import { Button } from "@/brand/components/Button";
import { ButtonGroup } from "@/brand/components/ButtonGroup";

export default function ButtonGroupPreview() {
  return (
    <div className="flex flex-col items-start gap-4">
      <ButtonGroup aria-label="Round actions">
        <Button variant="grouped">
          <Pencil data-icon="inline-start" />
          Edit
        </Button>
        <Button variant="grouped">
          <Share data-icon="inline-start" />
          Share
        </Button>
        <Button variant="grouped" size="icon" aria-label="More actions">
          <MoreHorizontal />
        </Button>
      </ButtonGroup>
      <ButtonGroup aria-label="Two actions">
        <Button variant="grouped">Edit</Button>
        <Button variant="grouped" disabled>
          Share
        </Button>
      </ButtonGroup>
    </div>
  );
}
