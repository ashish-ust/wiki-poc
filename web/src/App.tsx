import type { ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router";
import { useAuth } from "./auth/AuthContext";
import { Shell } from "./layout/Shell";
import { LoginPage } from "./pages/LoginPage";
import { CallbackPage } from "./pages/CallbackPage";
import { SpacesPage } from "./pages/SpacesPage";
import { SpaceHome } from "./pages/SpaceHome";
import { PageView } from "./pages/PageView";
import { PageEdit } from "./pages/PageEdit";
import { NewPage } from "./pages/NewPage";
import { HistoryPage } from "./pages/HistoryPage";
import { DraftsPage } from "./pages/DraftsPage";
import { SearchPage } from "./pages/SearchPage";
import { TokensPage } from "./pages/TokensPage";
import { SpaceSettings } from "./pages/settings/SpaceSettings";
import { LabelPages, LabelsPage } from "./pages/LabelsPage";
import { AdminUsers } from "./pages/AdminUsers";
import { RecentPage } from "./pages/RecentPage";
import { ResolveLink } from "./pages/ResolveLink";
import { NotFound } from "./pages/NotFound";

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <div className="boot">Loading…</div>;
  if (!user)
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: location.pathname + location.search + location.hash }}
      />
    );
  return <>{children}</>;
}

export function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/auth/callback" element={<CallbackPage />} />
      <Route
        element={
          <RequireAuth>
            <Shell />
          </RequireAuth>
        }
      >
        <Route index element={<SpacesPage />} />
        <Route path="spaces/:key" element={<SpaceHome />} />
        <Route path="spaces/:key/new" element={<NewPage />} />
        <Route path="spaces/:key/settings" element={<SpaceSettings />} />
        <Route path="pages/:id" element={<PageView />} />
        <Route path="pages/:id/edit" element={<PageEdit />} />
        <Route path="pages/:id/history" element={<HistoryPage />} />
        <Route path="pages/:id/drafts" element={<DraftsPage />} />
        <Route path="resolve/:title" element={<ResolveLink />} />
        <Route path="search" element={<SearchPage />} />
        <Route path="recent" element={<RecentPage />} />
        <Route path="labels" element={<LabelsPage />} />
        <Route path="labels/:label" element={<LabelPages />} />
        <Route path="tokens" element={<TokensPage />} />
        <Route path="admin/users" element={<AdminUsers />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
