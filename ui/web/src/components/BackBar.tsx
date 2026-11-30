import { IconArrowLeft } from "icons";
import { Button, TextHeading, TextSmall } from "primitives";
import type { ReactNode } from "react";

/** Back button + screen title, shared by every screen except the Feed. */
export function BackBar({
  title,
  subtitle,
  onBack,
  aside,
}: {
  title: string;
  subtitle?: ReactNode;
  onBack: () => void;
  aside?: ReactNode;
}) {
  return (
    <>
      <div className="detail-nav">
        <Button variant="subtle" size="small" onPress={onBack}>
          <IconArrowLeft />
          Back
        </Button>
      </div>
      <div className="monitor-head">
        <div>
          <TextHeading>{title}</TextHeading>
          {subtitle && <TextSmall className="muted">{subtitle}</TextSmall>}
        </div>
        {aside}
      </div>
    </>
  );
}
