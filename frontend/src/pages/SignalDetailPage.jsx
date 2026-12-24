import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Bot, MessageSquare, Send } from "lucide-react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  fetchDrugEventStats,
  fetchSignalById,
  fetchSignalComments,
  postSignalComment,
  triggerAgentDraft,
} from "../api/client";

export default function SignalDetailPage() {
  const { signalId } = useParams();
  const navigate = useNavigate();

  const [signal, setSignal] = useState(null);
  const [stats, setStats] = useState(null);
  const [comments, setComments] = useState([]);
  const [newComment, setNewComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [agentRunning, setAgentRunning] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");

    fetchSignalById(signalId)
      .then(async (sig) => {
        if (cancelled) return;
        setSignal(sig);
        const [st, cmts] = await Promise.all([
          fetchDrugEventStats(sig.generic_drug_name, sig.meddra_pt),
          fetchSignalComments(signalId),
        ]);
        if (!cancelled) {
          setStats(st);
          setComments(cmts);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(err.response?.data?.error?.message || "Failed to load signal details.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [signalId]);

  const handleRunAgent = async () => {
    if (agentRunning || !["New", "Under Review"].includes(signal?.status)) return;
    setAgentRunning(true);
    setError("");
    try {
      await triggerAgentDraft(signalId);
      navigate("/assessments");
    } catch (err) {
      setError(err.response?.data?.error?.message || "Signal Assessment Agent failed.");
    } finally {
      setAgentRunning(false);
    }
  };

  const handleAddComment = async (e) => {
    e.preventDefault();
    if (!newComment.trim()) return;
    try {
      const created = await postSignalComment(signalId, newComment);
      setComments((prev) => [...prev, created]);
      setNewComment("");
    } catch (err) {
      setError(err.response?.data?.error?.message || "Failed to post comment.");
    }
  };

  if (loading) {
    return <div className="p-12 text-center text-sm text-slate-500">Loading signal telemetry...</div>;
  }

  if (error || !signal || !stats) {
    return (
      <div className="bg-rose-50 border border-rose-200 rounded-xl p-6 text-sm text-rose-800">
        {error || "Signal details not available."}
      </div>
    );
  }

  const cum = stats.cumulative;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Link to="/" className="inline-flex items-center gap-1.5 text-xs font-medium text-indigo-600 mb-2">
            <ArrowLeft className="w-3.5 h-3.5" />
            Back to Signal Overview
          </Link>
          <h1 className="text-2xl font-bold text-slate-900 capitalize">
            {signal.generic_drug_name} — <span className="font-normal">{signal.meddra_pt}</span>
          </h1>
          <p className="text-xs text-slate-500 mt-1">Current Triage Status: {signal.status}</p>
        </div>

        {["New", "Under Review"].includes(signal.status) ? (
          <button
            onClick={handleRunAgent}
            disabled={agentRunning}
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold rounded-xl shadow-sm transition"
          >
            <Bot className="w-4 h-4" />
            {agentRunning ? "Running Assessment Agent..." : "Draft Assessment with AI Agent"}
          </button>
        ) : (
          <Link to="/assessments" className="inline-flex items-center justify-center gap-2 px-4 py-2.5 border border-indigo-200 bg-indigo-50 text-indigo-700 text-sm font-semibold rounded-xl">
            View assessments
          </Link>
        )}
      </div>

      {/* Key Metric Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500">Proportional Reporting Ratio (PRR)</p>
          <p className="text-2xl font-bold text-indigo-700 mt-1">{cum.prr.toFixed(2)}</p>
          <p className="text-xs text-slate-500 mt-1">
            95% CI: [{cum.prr_ci_lower.toFixed(2)}, {cum.prr_ci_upper.toFixed(2)}]
          </p>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500">Reporting Odds Ratio (ROR)</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{cum.ror.toFixed(2)}</p>
          <p className="text-xs text-slate-500 mt-1">
            95% CI: [{cum.ror_ci_lower.toFixed(2)}, {cum.ror_ci_upper.toFixed(2)}]
          </p>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500">Target Pair Reports (a)</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{cum.a_count}</p>
          <p className="text-xs text-slate-500 mt-1">Out of N = {cum.total_reports_n.toLocaleString()} reports</p>
        </div>

        <div className="bg-white p-4 rounded-xl border border-slate-200">
          <p className="text-xs text-slate-500">Serious / Hospitalized / Death flag</p>
          <p className="text-2xl font-bold text-rose-700 mt-1">
            {cum.serious_count} / {cum.hospitalization_count} / {cum.death_count}
          </p>
          <p className="text-xs text-slate-500 mt-1">Report-level seriousness flags</p>
        </div>
      </div>

      {/* 2x2 Contingency Table & Quarterly Trend Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
          <h2 className="text-sm font-bold text-slate-900">2×2 Contingency Table (Traceable Counts)</h2>
          <table className="w-full text-xs border border-slate-200">
            <thead className="bg-slate-50">
              <tr>
                <th className="p-2 border border-slate-200 text-left">Exposure</th>
                <th className="p-2 border border-slate-200 text-right">Event (+)</th>
                <th className="p-2 border border-slate-200 text-right">Event (-)</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td className="p-2 border border-slate-200 font-medium capitalize">{signal.generic_drug_name}</td>
                <td className="p-2 border border-slate-200 text-right font-mono font-bold">a = {cum.a_count}</td>
                <td className="p-2 border border-slate-200 text-right font-mono">b = {cum.b_count}</td>
              </tr>
              <tr>
                <td className="p-2 border border-slate-200 font-medium">All Other Drugs</td>
                <td className="p-2 border border-slate-200 text-right font-mono">c = {cum.c_count}</td>
                <td className="p-2 border border-slate-200 text-right font-mono">d = {cum.d_count}</td>
              </tr>
            </tbody>
          </table>

          <div>
            <h3 className="text-xs font-semibold text-slate-700 mb-2">Reaction Outcomes (reaction-level)</h3>
            <div className="space-y-1">
              {Object.entries(cum.outcome_breakdown || {}).map(([label, count]) => (
                <div key={label} className="flex justify-between text-xs text-slate-600">
                  <span>{label}</span>
                  <span className="font-mono font-semibold">{count}</span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="lg:col-span-2 bg-white p-5 rounded-xl border border-slate-200">
          <h2 className="text-sm font-bold text-slate-900 mb-4">Quarter-over-Quarter PRR & ROR Trend</h2>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={stats.quarterly_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="quarter" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="prr" name="PRR" stroke="#4f46e5" strokeWidth={2} />
                <Line type="monotone" dataKey="ror" name="ROR" stroke="#0d9488" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Analyst & Physician Discussion Thread (FR-G03) */}
      <div className="bg-white p-5 rounded-xl border border-slate-200 space-y-4">
        <div className="flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-indigo-600" />
          <h2 className="text-sm font-bold text-slate-900">Triage Discussion Notes</h2>
        </div>

        <div className="space-y-3">
          {comments.length === 0 ? (
            <p className="text-xs text-slate-500">No analyst comments logged yet for this drug-event pair.</p>
          ) : (
            comments.map((c) => (
              <div key={c.id} className="p-3 rounded-lg bg-slate-50 border border-slate-100 text-xs">
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold text-slate-800">
                    {c.author_username} ({c.author_role})
                  </span>
                  <span className="text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                </div>
                <p className="text-slate-700">{c.body}</p>
              </div>
            ))
          )}
        </div>

        <form onSubmit={handleAddComment} className="flex gap-2">
          <input
            type="text"
            placeholder="Add confounding notes, literature context, or triage observation..."
            value={newComment}
            onChange={(e) => setNewComment(e.target.value)}
            className="flex-1 px-3 py-2 border border-slate-300 rounded-lg text-sm"
          />
          <button
            type="submit"
            className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 text-white text-xs font-semibold rounded-lg hover:bg-slate-800"
          >
            <Send className="w-3.5 h-3.5" />
            Post
          </button>
        </form>
      </div>
    </div>
  );
}