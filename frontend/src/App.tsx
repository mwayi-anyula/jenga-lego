import { lazy, Suspense, useEffect } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import { I18nProvider } from "./i18n";
import { useAuth } from "./lib/auth";
import { applyTheme, storedTheme } from "./lib/theme";
import { ToastProvider } from "./components/Toast";
import Layout from "./components/Layout";
import { Loading } from "./components/ui";
import LoginPage from "./pages/Login";
import SetupPage from "./pages/Setup";
import Dashboard from "./pages/Dashboard";
import LibraryPage from "./pages/Library";
import SetDetailPage from "./pages/SetDetail";
import { CollectionPage, BuildingPage, CompletedPage } from "./pages/Lists";
import WishlistPage from "./pages/Wishlist";
import CategoriesPage from "./pages/Categories";
import RecentPage from "./pages/Recent";
import DiscoverPage from "./pages/Discover";
import UploadPage from "./pages/Upload";
import SettingsPage from "./pages/Settings";

const SimplePage = lazy(() => import("./pages/Simple"));
const ReaderPage = lazy(() => import("./pages/Reader"));

export default function App() {
  const { me, loading, needsSetup } = useAuth();

  useEffect(() => {
    applyTheme(me?.theme ?? storedTheme());
  }, [me?.theme]);

  return (
    <I18nProvider userLanguage={me?.language ?? null}>
      <ToastProvider>
        {loading ? (
          <div className="flex min-h-screen items-center justify-center">
            <Loading />
          </div>
        ) : !me ? (
          needsSetup ? <SetupPage /> : <LoginPage />
        ) : me.ui_mode === "simple" ? (
          // Child-friendly two-step interface: booklet tiles, then the reader.
          <Suspense fallback={<Loading />}>
            <Routes>
              <Route path="/read/:manualId" element={<ReaderPage />} />
              <Route path="*" element={<SimplePage />} />
            </Routes>
          </Suspense>
        ) : (
          <Routes>
            <Route
              path="/read/:manualId"
              element={
                <Suspense fallback={<Loading />}>
                  <ReaderPage />
                </Suspense>
              }
            />
            <Route element={<Layout />}>
              <Route index element={<Dashboard />} />
              <Route path="library" element={<LibraryPage />} />
              <Route path="sets/:setId" element={<SetDetailPage />} />
              <Route path="collection" element={<CollectionPage />} />
              <Route path="building" element={<BuildingPage />} />
              <Route path="completed" element={<CompletedPage />} />
              <Route path="wishlist" element={<WishlistPage />} />
              <Route path="discover" element={<DiscoverPage />} />
              <Route path="categories" element={<CategoriesPage />} />
              <Route path="recent" element={<RecentPage />} />
              <Route path="upload" element={<UploadPage />} />
              <Route path="settings/*" element={<SettingsPage />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Route>
          </Routes>
        )}
      </ToastProvider>
    </I18nProvider>
  );
}
