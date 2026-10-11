import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Logo } from "../components/Logo";
import { Alert, Button, Card, Field, Input } from "../components/ui";
import { api } from "../lib/api";
import type { User } from "../lib/types";

function AuthLayout({ title, subtitle, children, footer }: { title: string; subtitle?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <div className="min-h-dvh bg-ink-50">
      <div className="bg-brand-950 bg-[radial-gradient(120%_80%_at_50%_0%,rgb(242_165_22/0.12),transparent_60%)] px-4 pb-28 pt-8 sm:pt-14">
        <Link to="/" className="mx-auto block w-fit"><Logo onDark /></Link>
      </div>
      <div className="-mt-20 flex flex-col items-center px-4 pb-10">
        <Card className="w-full max-w-sm p-6 shadow-raise sm:p-8">
          <h1 className="text-2xl font-semibold tracking-[-0.025em]">{title}</h1>
          {subtitle && <p className="mt-1.5 text-sm leading-relaxed text-ink-500">{subtitle}</p>}
          <div className="mt-7">{children}</div>
        </Card>
        {footer && <div className="mt-6 text-sm text-ink-600">{footer}</div>}
      </div>
    </div>
  );
}

function useSignedIn() {
  const qc = useQueryClient();
  const nav = useNavigate();
  const [params] = useSearchParams();
  return (user: User) => {
    qc.clear();
    qc.setQueryData(["me"], user);
    const next = params.get("next");
    nav(next && next.startsWith("/") && !next.startsWith("//") ? next : "/app", { replace: true });
  };
}

export function Login() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const done = useSignedIn();
  const m = useMutation({ mutationFn: () => api.login(username, password), onSuccess: done });
  const submit = (e: FormEvent) => { e.preventDefault(); m.mutate(); };
  return (
    <AuthLayout title="Sign in" subtitle="Welcome back. Manage your reviews and insights."
      footer={<>No login yet? Ask your ReviewPilot provider.</>}>
      <form onSubmit={submit} className="space-y-4">
        <Field label="Username or email">{(id) => <Input id={id} autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />}</Field>
        <Field label="Password">{(id) => <Input id={id} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />}</Field>
        {m.isError && <Alert tone="red">{m.error.message}</Alert>}
        <Button type="submit" className="w-full" loading={m.isPending}>Sign in</Button>
        <p className="text-center text-sm"><Link to="/forgot-password" className="text-ink-600 hover:text-ink-900 hover:underline">Forgot password?</Link></p>
      </form>
    </AuthLayout>
  );
}

export function ForgotPassword() {
  const [email, setEmail] = useState("");
  const m = useMutation({ mutationFn: () => api.requestReset(email) });
  return (
    <AuthLayout title="Reset your password" subtitle="We'll email you a link to choose a new password."
      footer={<Link to="/login" className="font-medium text-brand-700 hover:underline">Back to sign in</Link>}>
      {m.isSuccess ? (
        <Alert tone="green">{m.data.message}</Alert>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="space-y-4">
          <Field label="Email">{(id) => <Input id={id} type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />}</Field>
          {m.isError && <Alert tone="red">{m.error.message}</Alert>}
          <Button type="submit" className="w-full" loading={m.isPending}>Send reset link</Button>
        </form>
      )}
    </AuthLayout>
  );
}

export function ResetPassword() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const m = useMutation({ mutationFn: () => api.confirmReset(token, password) });
  return (
    <AuthLayout title="Choose a new password">
      {m.isSuccess ? (
        <div className="space-y-4">
          <Alert tone="green">Your password was changed. Please sign in again.</Alert>
          <Link to="/login" className="block text-center text-sm font-medium text-brand-700 hover:underline">Go to sign in</Link>
        </div>
      ) : !token ? (
        <Alert tone="red">This reset link is incomplete. Please request a new one.</Alert>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); m.mutate(); }} className="space-y-4">
          <Field label="New password" hint="At least 8 characters.">
            {(id) => <Input id={id} type="password" autoComplete="new-password" required minLength={8} maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} />}
          </Field>
          {m.isError && <Alert tone="red">{m.error.message}</Alert>}
          <Button type="submit" className="w-full" loading={m.isPending}>Update password</Button>
        </form>
      )}
    </AuthLayout>
  );
}
