"use client";

import type { ReactNode } from "react";
import { useFormStatus } from "react-dom";

/** A submit button that asks first. Place it inside a <form> whose action does the work. */
export function ConfirmSubmit({
  message,
  className,
  children,
}: {
  message: string;
  className: string;
  children: ReactNode;
}) {
  const { pending } = useFormStatus();
  return (
    <button
      className={className}
      disabled={pending}
      onClick={(event) => {
        if (!window.confirm(message)) {
          event.preventDefault();
        }
      }}
    >
      {pending ? "Working…" : children}
    </button>
  );
}
