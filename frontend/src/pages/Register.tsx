import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { useMe, useRegister } from "../api/auth";
import { ApiError, describeError } from "../api/errors";
import { AuthLayout } from "../auth/AuthLayout";
import { FormErrors, PasswordField, SubmitButton, formValues } from "../auth/AuthForm";
import { safeNext } from "../auth/safeNext";
import { Field } from "../components/ui/Field";

export function RegisterPage() {
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const me = useMe();
  const register = useRegister();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);

  if (me.data) return <Navigate to={next} replace />;

  const taken = register.error instanceof ApiError && register.error.reason === "email_taken";
  const loginLink = `/login${params.size ? `?${params}` : ""}`;

  return (
    <AuthLayout
      title="Create your account"
      intro={
        <>
          Already have one?{" "}
          <Link to={loginLink} className="text-accent underline-offset-4 hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          const { display_name, email, password } = formValues(event);
          setAttempt((n) => n + 1);
          register.mutate({ display_name, email, password }, { onSuccess: () => navigate(next, { replace: true }) });
        }}
      >
        <FormErrors message={register.error ? describeError(register.error) : null} attempt={attempt} />
        <Field label="Name" name="display_name" autoComplete="nickname" required maxLength={60}
          hint="Shown to other players on arena leaderboards." />
        <Field label="Email" name="email" type="email" autoComplete="email" required maxLength={254}
          error={taken ? "An account with this email already exists. Log in instead." : undefined} />
        <PasswordField label="Password" autoComplete="new-password" hint="At least 8 characters." />
        <SubmitButton busy={register.isPending}>Create account</SubmitButton>
      </form>
    </AuthLayout>
  );
}
