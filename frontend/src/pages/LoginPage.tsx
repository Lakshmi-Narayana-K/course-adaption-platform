import { useEffect, useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";

import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Button, ErrorBanner, Field, Input } from "../components/ui";
import { errorMessage } from "../lib/useApi";

interface DemoUser {
  username: string;
  full_name: string;
  role_display: string;
  university_code: string | null;
}

export function LoginPage() {
  const { user, login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [demo, setDemo] = useState<{ password: string; users: DemoUser[] } | null>(null);

  useEffect(() => {
    api
      .get<{ password: string; users: DemoUser[] }>("/auth/demo-users/")
      .then(setDemo)
      .catch(() => setDemo(null));
  }, []);

  if (user) return <Navigate to="/" replace />;

  const signIn = async (name: string, secret: string) => {
    setBusy(true);
    setError(null);
    try {
      await login(name, secret);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    void signIn(username, password);
  };

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <div className="grid w-full max-w-4xl gap-6 md:grid-cols-2">
        <form onSubmit={onSubmit} className="space-y-4 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
          <div>
            <h1 className="text-lg font-semibold text-slate-900">Course Adaptation Platform</h1>
            <p className="text-sm text-slate-500">Sign in to track university course adaptations.</p>
          </div>
          <ErrorBanner message={error} />
          <Field label="Username">
            <Input value={username} onChange={(event) => setUsername(event.target.value)} autoComplete="username" required />
          </Field>
          <Field label="Password">
            <Input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete="current-password" required />
          </Field>
          <Button type="submit" busy={busy} className="w-full">
            Sign in
          </Button>
        </form>
        {demo && demo.users.length > 0 && (
          <div className="rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-sm font-semibold text-slate-800">Demo accounts</h2>
            <p className="mb-3 text-xs text-slate-500">Switch roles instantly. Password: {demo.password}</p>
            <div className="space-y-1">
              {demo.users.map((demoUser) => (
                <button
                  key={demoUser.username}
                  type="button"
                  disabled={busy}
                  onClick={() => void signIn(demoUser.username, demo.password)}
                  className="flex w-full items-center justify-between rounded-md border border-slate-100 px-3 py-2 text-left text-sm hover:border-indigo-200 hover:bg-indigo-50"
                >
                  <span>
                    <span className="font-medium text-slate-800">{demoUser.full_name}</span>
                    <span className="ml-2 text-xs text-slate-500">{demoUser.username}</span>
                  </span>
                  <span className="text-xs text-slate-600">
                    {demoUser.role_display}
                    {demoUser.university_code ? ` · ${demoUser.university_code}` : ""}
                  </span>
                </button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
