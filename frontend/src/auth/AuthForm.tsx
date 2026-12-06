import { Eye, EyeOff } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Button } from "../components/ui/Button";
import { Field } from "../components/ui/Field";

export type Errors = Record<string, string>;

/** Error summary at the top of the form; it takes focus after a failed submit. */
export function FormErrors({ message, attempt }: { message: string | null; attempt: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (message) ref.current?.focus();
  }, [message, attempt]);
  if (!message) return null;
  return (
    <div ref={ref} tabIndex={-1} role="alert" className="rounded-md border border-loss/40 bg-loss/5 px-3 py-2 text-sm">
      {message}
    </div>
  );
}

export function PasswordField({ label, hint, autoComplete }: {
  label: string;
  hint?: string;
  autoComplete: "current-password" | "new-password";
}) {
  const [shown, setShown] = useState(false);
  return (
    <div className="relative">
      <Field
        label={label}
        name="password"
        type={shown ? "text" : "password"}
        autoComplete={autoComplete}
        required
        minLength={autoComplete === "new-password" ? 8 : undefined}
        maxLength={128}
        hint={hint}
        className="[&_input]:pr-11"
      />
      <button
        type="button"
        onClick={() => setShown((v) => !v)}
        aria-pressed={shown}
        aria-label="Show password"
        className="absolute right-1 top-7 flex size-9 cursor-pointer items-center justify-center rounded-md text-muted hover:text-ink"
      >
        {shown ? <EyeOff aria-hidden className="size-4" /> : <Eye aria-hidden className="size-4" />}
      </button>
    </div>
  );
}

export function SubmitButton({ busy, children }: { busy: boolean; children: ReactNode }) {
  return (
    <Button type="submit" busy={busy} className="w-full">
      {children}
    </Button>
  );
}

export function formValues(event: FormEvent<HTMLFormElement>): Record<string, string> {
  event.preventDefault();
  return Object.fromEntries(
    [...new FormData(event.currentTarget).entries()].map(([k, v]) => [k, String(v)]),
  );
}
