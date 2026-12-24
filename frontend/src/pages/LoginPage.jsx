import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldAlert, UserCheck, Stethoscope } from "lucide-react";
import { loginUser } from "../api/client";

export default function LoginPage() {
  const navigate = useNavigate();
  const [username, setUsername] = useState("analyst1");
  const [password, setPassword] = useState("AnalystPassword123!");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await loginUser(username, password);
      navigate("/");
    } catch (err) {
      setError(err.response?.data?.error?.message || "Invalid username or password.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-100 flex items-center justify-center px-4">
      <div className="max-w-md w-full bg-white rounded-2xl shadow-sm border border-slate-200 p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="bg-indigo-600 text-white p-2.5 rounded-xl">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-slate-900">SignalScope</h1>
            <p className="text-xs text-slate-500">Pharmacovigilance Adverse Event Triage</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Username</label>
            <input
              type="text"
              required
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full px-3.5 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-indigo-500 focus:outline-none"
            />
          </div>

          {error && (
            <div className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 px-4 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white font-medium text-sm rounded-lg transition"
          >
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>

        <div className="mt-6 pt-5 border-t border-slate-100">
          <p className="text-xs font-medium text-slate-500 mb-2.5">Quick Demo Role Autofill:</p>
          <div className="grid grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => {
                setUsername("analyst1");
                setPassword("AnalystPassword123!");
              }}
              className="flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium bg-sky-50 text-sky-800 border border-sky-200 rounded-lg hover:bg-sky-100"
            >
              <UserCheck className="w-3.5 h-3.5" />
              Safety Analyst
            </button>
            <button
              type="button"
              onClick={() => {
                setUsername("physician1");
                setPassword("PhysicianPassword123!");
              }}
              className="flex items-center justify-center gap-1.5 px-3 py-2 text-xs font-medium bg-emerald-50 text-emerald-800 border border-emerald-200 rounded-lg hover:bg-emerald-100"
            >
              <Stethoscope className="w-3.5 h-3.5" />
              Safety Physician
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}