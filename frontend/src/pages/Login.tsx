import { useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { useLogin, useMe } from "../api/auth";
import { ApiError, describeError } from "../api/errors";
import { AuthLayout } from "../auth/AuthLayout";
import { FormErrors, PasswordField, SubmitButton, formValues } from "../auth/AuthForm";
import { safeNext } from "../auth/safeNext";
import { Field } from "../components/ui/Field";

export function LoginPage() {
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"));
  const me = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(0);

  if (me.data) return <Navigate to={next} replace />;

  const failed = login.error instanceof ApiError && login.error.status === 401;
  const message = login.error ? describeError(login.error) : null;

  return (
    <AuthLayout
      title="Log in to TradeOff"
      intro={
        <>
          New here?{" "}
          <Link to={`/register${params.size ? `?${params}` : ""}`} className="text-accent underline-offset-4 hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          const { email, password } = formValues(event);
          setAttempt((n) => n + 1);
          login.mutate({ email, password }, { onSuccess: () => navigate(next, { replace: true }) });
        }}
      >
        <FormErrors message={message} attempt={attempt} />
        <Field label="Email" name="email" type="email" autoComplete="email" required maxLength={254}
          aria-invalid={failed || undefined} />
        <PasswordField label="Password" autoComplete="current-password" />
        <SubmitButton busy={login.isPending}>Log in</SubmitButton>
      </form>
    </AuthLayout>
  );
}
