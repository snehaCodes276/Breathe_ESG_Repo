import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import { useEffect, useState } from "react";
import Dashboard from "./components/Dashboard";
import Login from "./components/Login";
import ReviewPage from "./components/ReviewPage";

export default function App() {
  const navigate = useNavigate();
  const [accessToken, setAccessToken] = useState<string | null>(null);

  useEffect(() => {
    setAccessToken(localStorage.getItem("access_token"));
  }, []);

  // If token isn't present, keep user in login (simple prototype logic).
  if (!accessToken) {
    return (
      <Routes>
        <Route
          path="*"
          element={
            <Login
              onAuthed={() => {
                setAccessToken(localStorage.getItem("access_token"));
                navigate("/dashboard");
              }}
            />
          }
        />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/" element={<Navigate to="/dashboard" replace />} />
      <Route path="/dashboard" element={<Dashboard />} />
      <Route path="/review/:batchId" element={<ReviewPage />} />
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}

