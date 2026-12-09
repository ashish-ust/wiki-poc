import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useQueryClient } from "@tanstack/react-query";
import { useConfig } from "../auth/AuthContext";
import { completeLogin } from "../auth/cognito";
import { api, unwrap } from "../api/client";

/** Cognito redirects here with ?code=…&state=…; exchange it and continue. */
export function CallbackPage() {
  const config = useConfig();
  const navigate = useNavigate();
  const client = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const ran = useRef(false);

  useEffect(() => {
    if (ran.current) return;
    ran.current = true;
    if (!config.cognitoDomain || !config.cognitoClientId) return;
    completeLogin(config.cognitoDomain, config.cognitoClientId, window.location.search)
      .then(async (next) => {
        // The "me" query is disabled until tokens exist; seed it so the app sees the user.
        client.setQueryData(["me"], await unwrap(api.GET("/api/v1/auth/me")));
        void navigate(next, { replace: true });
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : "Sign-in failed"));
  }, [client, config, navigate]);

  const shown =
    !config.cognitoDomain || !config.cognitoClientId ? "Cognito is not configured." : error;
  if (shown)
    return (
      <div className="boot">
        <div>
          <p className="error">{shown}</p>
          <Link to="/login">Try again</Link>
        </div>
      </div>
    );
  return <div className="boot">Signing you in…</div>;
}
