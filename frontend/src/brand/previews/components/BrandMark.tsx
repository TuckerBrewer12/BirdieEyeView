import { BrandMark } from "@/brand/components/BrandMark";

export default function BrandMarkPreview() {
  return (
    <>
      <BrandMark />
      <BrandMark size="sm" />
      <BrandMark iconOnly />
      <div className="rounded-lg bg-sidebar p-3">
        <BrandMark size="sm" tone="rail" />
      </div>
    </>
  );
}
