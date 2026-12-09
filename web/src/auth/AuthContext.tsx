import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, api, unwrap, type Schemas } from "../api/client";
import { loadConfig, type AppConfig } from "./config";
import { authorizeUrl, logoutUrl, refreshWith } from "./cognito";
import { getTokens, setRefresher, setTokens } from "./session";

interface AuthState {
  config: AppConfig;
  user: Schemas["UserView"] | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  startCognitoLogin: (returnTo: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function useAuth(): AuthState {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

export function useConfig(): AppConfig {
  return useAuth().config;
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const client = useQueryClient();

  useEffect(() => {
    void loadConfig().then((loaded) => {
      if (loaded.auth === "cognito" && loaded.cognitoDomain && loaded.cognitoClientId) {
        setRefresher(refreshWith(loaded.cognitoDomain, loaded.cognitoClientId));
      }
      setConfig(loaded);
    });
  }, []);

  const me = useQuery({
    queryKey: ["me"],
    enabled: config !== null && (config.auth === "local" || getTokens() !== null),
    retry: false,
    queryFn: async () => {
      try {
        return await unwrap(api.GET("/api/v1/auth/me"));
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null;
        throw error;
      }
    },
  });

  const login = useCallback(
    async (email: string, password: string) => {
      const user = await unwrap(api.POST("/api/v1/auth/login", { body: { email, password } }));
      client.setQueryData(["me"], user);
    },
    [client],
  );

  const startCognitoLogin = useCallback(
    async (returnTo: string) => {
      if (!config?.cognitoDomain || !config.cognitoClientId)
        throw new Error("Cognito is not configured");
      window.location.assign(
        await authorizeUrl(config.cognitoDomain, config.cognitoClientId, returnTo),
      );
    },
    [config],
  );

  const logout = useCallback(async () => {
    if (config?.auth === "cognito" && config.cognitoDomain && config.cognitoClientId) {
      setTokens(null);
      client.clear();
      window.location.assign(logoutUrl(config.cognitoDomain, config.cognitoClientId));
      return;
    }
    await unwrap(api.POST("/api/v1/auth/logout")).catch(() => undefined);
    client.clear();
    client.setQueryData(["me"], null);
  }, [client, config]);

  const value = useMemo<AuthState | null>(
    () =>
      config && {
        config,
        user: me.data ?? null,
        loading: me.isLoading,
        login,
        startCognitoLogin,
        logout,
      },
    [config, me.data, me.isLoading, login, startCognitoLogin, logout],
  );

  if (!value) return <div className="boot">Loading…</div>;
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
