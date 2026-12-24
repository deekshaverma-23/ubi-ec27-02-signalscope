import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import Layout from "./components/Layout";
import AssessmentReviewPage from "./pages/AssessmentReviewPage";
import LabelChatPage from "./pages/LabelChatPage";
import LoginPage from "./pages/LoginPage";
import SignalDashboardPage from "./pages/SignalDashboardPage";
import SignalDetailPage from "./pages/SignalDetailPage";

function ProtectedRoute({ children }) {
  const token = localStorage.getItem("signalscope_token");
  if (!token) {
    return <Navigate to="/login" replace />;
  }
  return <Layout>{children}</Layout>;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <SignalDashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/signals/:signalId"
          element={
            <ProtectedRoute>
              <SignalDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/chat"
          element={
            <ProtectedRoute>
              <LabelChatPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/assessments"
          element={
            <ProtectedRoute>
              <AssessmentReviewPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}