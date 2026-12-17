import { useEffect, useState } from "react";
import { CheckCircle, ChevronDown, ChevronUp, Cpu, ShieldCheck, XCircle } from "lucide-react";
import { fetchAssessments, getStoredUser, submitPhysicianDecision } from "../api/client";

export default function AssessmentReviewPage() {
  const user = getStoredUser();
  const isPhysician = user?.role === "physician";

  const [assessments, setAssessments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expandedTraceId, setExpandedTraceId] = useState(null);
  const [notesById, setNotesById] = useState({});
  const [targetStatusById, setTargetStatusById] = useState({});
  const [submittingId, setSubmittingId] = useState(null);

  const loadData = () => {
    setLoading(true);
    fetchAssessments()
      .then(setAssessments)
      .catch((err) => setError(err.response?.data?.error?.message || "Failed to load assessments."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleDecision = async (assessmentId, decision) => {
    const notes = (notesById[assessmentId] || "").trim();
    if (notes.length < 5) {
      setError("Please enter at least 5 characters of clinical review notes before deciding.");
      return;
    }

    const defaultStatus = decision === "Approved" ? "Escalated" : "Under Review";
    const targetStatus = targetStatusById[assessmentId] || defaultStatus;

    setSubmittingId(assessmentId);
    setError("");
    try {
      await submitPhysicianDecision(assessmentId, {
        decision,
        target_signal_status: targetStatus,
        physician_notes: notes,
      });
      loadData();
    } catch (err) {
      setError(err.response?.data?.error?.message || "Failed to submit physician decision.");
    } finally {
      setSubmittingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          {isPhysician ? "Physician Signal Approval Queue" : "Agent Draft Assessments & Tool Traces"}
        </h1>
        <p className="text-sm text-slate-600">
          Human-in-the-loop governance: AI drafts require explicit Safety Physician approval before escalation
        </p>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-sm text-rose-800">
          {error}
        </div>
      )}

      {loading && (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-sm text-slate-500">
          Loading assessments...
        </div>
      )}

      {!loading && assessments.length === 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
          <p className="text-base font-semibold text-slate-800">No signal assessments drafted yet</p>
          <p className="text-sm text-slate-500 mt-1">
            Open any candidate signal from the Signal Overview dashboard and click &ldquo;Draft Assessment with AI Agent&rdquo;.
          </p>
        </div>
      )}

      <div className="space-y-5">
        {assessments.map((a) => {
          const isTraceOpen = expandedTraceId === a.id;
          return (
            <div key={a.id} className="bg-white rounded-xl border border-slate-200 shadow-sm p-6 space-y-4">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-mono bg-slate-100 px-2 py-0.5 rounded">
                      Assessment #{a.id}
                    </span>
                    <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-indigo-50 text-indigo-700">
                      {a.listedness_status}
                    </span>
                    <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-amber-50 text-amber-800">
                      {a.recommendation}
                    </span>
                  </div>
                  <h2 className="text-lg font-bold text-slate-900 capitalize mt-1.5">
                    {a.generic_drug_name} — <span className="font-normal">{a.meddra_pt}</span>
                  </h2>
                  <p className="text-xs text-slate-500">
                    Drafted by {a.created_by} on {new Date(a.created_at).toLocaleString()}
                  </p>
                </div>

                <span
                  className={`self-start px-3 py-1 rounded-full text-xs font-bold ${
                    a.status === "Approved"
                      ? "bg-emerald-100 text-emerald-800"
                      : a.status === "Rejected"
                      ? "bg-rose-100 text-rose-800"
                      : "bg-amber-100 text-amber-800"
                  }`}
                >
                  {a.status}
                </span>
              </div>

              <div className="text-sm text-slate-800 bg-slate-50 p-4 rounded-lg border border-slate-100 leading-relaxed">
                {a.rationale}
              </div>

              {/* Citations Summary */}
              {a.citations && a.citations.length > 0 && (
                <div className="text-xs text-slate-600">
                  <span className="font-semibold text-slate-800">Attached Label Citations: </span>
                  {a.citations
                    .map((c) => `${c.drug_name} [${c.section_name} | chunk ${c.chunk_index}]`)
                    .join("; ")}
                </div>
              )}

              {/* Inspectable Agent Tool-Call Trace (AC-13) */}
              <div className="border border-slate-200 rounded-lg overflow-hidden">
                <button
                  type="button"
                  onClick={() => setExpandedTraceId(isTraceOpen ? null : a.id)}
                  className="w-full px-4 py-2.5 bg-slate-50 hover:bg-slate-100 flex items-center justify-between text-xs font-semibold text-slate-700"
                >
                  <span className="inline-flex items-center gap-2">
                    <Cpu className="w-4 h-4 text-indigo-600" />
                    Inspect Agent Tool-Call Execution Trace ({a.tool_trace?.length || 0} steps)
                  </span>
                  {isTraceOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                </button>

                {isTraceOpen && (
                  <div className="p-4 bg-slate-900 text-slate-100 text-xs font-mono space-y-3 overflow-x-auto">
                    {(a.tool_trace || []).map((step, i) => (
                      <div key={i} className="border-b border-slate-800 pb-2 last:border-b-0">
                        <div className="text-emerald-400 font-semibold">
                          Step {step.step}: {step.tool} ({step.latency_ms} ms)
                        </div>
                        <div className="text-slate-300 mt-1">Input: {JSON.stringify(step.input)}</div>
                        <div className="text-slate-400 mt-0.5 break-all">
                          Output: {JSON.stringify(step.output).slice(0, 450)}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Role-Aware Physician Approval Gate (Visible ONLY to physician role) */}
              {a.status === "Pending Approval" && isPhysician && (
                <div className="pt-4 border-t border-slate-200 bg-emerald-50/40 p-4 rounded-xl space-y-3">
                  <div className="flex items-center gap-2 text-xs font-bold text-emerald-900 uppercase">
                    <ShieldCheck className="w-4 h-4 text-emerald-700" />
                    Safety Physician Sign-Off Required
                  </div>

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                    <div className="md:col-span-2">
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Clinical Decision Notes (Audit Logged)
                      </label>
                      <input
                        type="text"
                        placeholder="Enter clinical justification for escalation, monitoring, or rejection..."
                        value={notesById[a.id] || ""}
                        onChange={(e) => setNotesById((p) => ({ ...p, [a.id]: e.target.value }))}
                        className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Resulting Signal Status
                      </label>
                      <select
                        value={targetStatusById[a.id] || "Escalated"}
                        onChange={(e) =>
                          setTargetStatusById((p) => ({ ...p, [a.id]: e.target.value }))
                        }
                        className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
                      >
                        <option value="Escalated">Escalated</option>
                        <option value="Closed">Closed</option>
                        <option value="Under Review">Under Review</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex flex-wrap gap-3">
                    <button
                      type="button"
                      disabled={submittingId === a.id}
                      onClick={() => handleDecision(a.id, "Approved")}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold rounded-lg"
                    >
                      <CheckCircle className="w-4 h-4" />
                      Approve & Apply Status
                    </button>

                    <button
                      type="button"
                      disabled={submittingId === a.id}
                      onClick={() => {
                        setTargetStatusById((p) => ({ ...p, [a.id]: "Under Review" }));
                        handleDecision(a.id, "Rejected");
                      }}
                      className="inline-flex items-center gap-1.5 px-4 py-2 bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold rounded-lg"
                    >
                      <XCircle className="w-4 h-4" />
                      Reject Draft
                    </button>
                  </div>
                </div>
              )}

              {a.status === "Pending Approval" && !isPhysician && (
                <div className="text-xs text-amber-800 bg-amber-50 border border-amber-200 px-3.5 py-2.5 rounded-lg">
                  Awaiting Safety Physician approval. Analyst accounts cannot approve or escalate signals.
                </div>
              )}

              {a.approval && (
                <div className="text-xs bg-slate-50 border border-slate-200 p-3.5 rounded-lg space-y-1">
                  <p className="font-semibold text-slate-900">
                    Physician Decision: {a.approval.decision} &rarr; Signal Status:{" "}
                    {a.approval.target_signal_status}
                  </p>
                  <p className="text-slate-600">
                    Reviewed by <span className="font-semibold">{a.approval.physician_username}</span> on{" "}
                    {new Date(a.approval.decided_at).toLocaleString()}
                  </p>
                  <p className="text-slate-700 italic">&ldquo;{a.approval.physician_notes}&rdquo;</p>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}