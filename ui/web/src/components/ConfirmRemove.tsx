// Destructive actions are never immediate (Vercel Web Interface Guidelines): the trash button
// turns into "Remove" / "Keep" in place, without a modal.
import { IconTrash2 } from "icons";
import { Button, ButtonDanger, DestructiveIconButton } from "primitives";
import { useState } from "react";

export function ConfirmRemove({ label, onConfirm }: { label: string; onConfirm: () => void }) {
  const [asking, setAsking] = useState(false);
  if (!asking) {
    return (
      <DestructiveIconButton size="small" variant="danger-subtle" aria-label={label} onPress={() => setAsking(true)}>
        <IconTrash2 />
      </DestructiveIconButton>
    );
  }
  return (
    <span className="detail-actions">
      <ButtonDanger
        size="small"
        aria-label={`Confirm: ${label}`}
        onPress={() => {
          setAsking(false);
          onConfirm();
        }}
      >
        Remove
      </ButtonDanger>
      <Button size="small" variant="neutral" onPress={() => setAsking(false)}>
        Keep
      </Button>
    </span>
  );
}
