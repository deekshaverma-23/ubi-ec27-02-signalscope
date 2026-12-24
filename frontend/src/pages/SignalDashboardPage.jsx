import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AlertTriangle, CheckCircle2, Filter, Search, ArrowRight } from "lucide-react";
import { fetchDqResults, fetchSignals } from "../api/client";

const DRUG_OPTIONS = [
  "",
  "atorvastatin",
  "apixaban",
  "amiodarone",
  "metformin",
  "pembrolizumab",
  "empagliflozin",
  "sertraline",
  "lisinopril",
  "ibuprofen",
  "levofloxacin",
];

const STATUS_BADGES = {
  New: "bg-slate-100 text-slate-700",
  "Under Review": "bg-amber-100 text-amber-800",
  "Pending Approval": "bg-indigo-100 text-indigo-800",
  Escalated: "bg-rose-100 text-rose-800",
  Closed: "bg-emerald-100 text-emerald-800",
};

export default function SignalDashboardPage() {
  const [signals, setSignals] = useState([]);
  const [total, setTotal] = useState(0);
  const [dqChecks, setDqChecks] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [filters, setFilters] = useState({
    drug: "",
    event: "",
    quarter: "ALL",
    min_prr: 2.0,
    min_cases: 3,
    serious_only: false,
    status: "",
    page: 1,
    page_size: 20,
  });

  useEffect(() => {
    fetchDqResults()
      .then(setDqChecks)
      .catch(() => setDqChecks([]));
  }, []);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError("");

    fetchSignals(filters)
      .then((res) => {
        if (!cancelled) {
          setSignals(res.items || []);
          setTotal(res.total || 0);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err.response?.data?.error?.message || "Failed to load candidate signals.");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [filters]);

  const updateFilter = (key, val) => {
    setFilters((prev) => ({ ...prev, [key]: val, page: 1 }));
  };

  const allDqPassed = dqChecks.length > 0 && dqChecks.every((c) => c.passed);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Candidate Safety Signals</h1>
          <p className="text-sm text-slate-600">
            Disproportionality screening across openFDA FAERS reports (PRR & ROR)
          </p>
        </div>

        {dqChecks.length > 0 && (
          <div
            className={`inline-flex items-center gap-2 px-3.5 py-2 rounded-xl border text-xs font-medium ${
              allDqPassed
                ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                : "bg-amber-50 border-amber-200 text-amber-800"
            }`}
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>
              Pipeline DQ Checks: {dqChecks.filter((c) => c.passed).length}/{dqChecks.length} Passed
            </span>
          </div>
        )}
      </div>

      {/* Filter Bar */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-4">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
          <Filter className="w-3.5 h-3.5" />
          Signal Screening Filters
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Generic Drug</label>
            <select
              value={filters.drug}
              onChange={(e) => updateFilter("drug", e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">All 10 Drugs</option>
              {DRUG_OPTIONS.filter(Boolean).map((d) => (
                <option key={d} value={d}>
                  {d.charAt(0).toUpperCase() + d.slice(1)}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">MedDRA Event</label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="e.g. Rhabdomyolysis"
                value={filters.event}
                onChange={(e) => updateFilter("event", e.target.value)}
                className="w-full pl-9 pr-3 py-2 border border-slate-300 rounded-lg text-sm"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Quarter Scope</label>
            <select
              value={filters.quarter}
              onChange={(e) => updateFilter("quarter", e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="ALL">Cumulative (All Quarters)</option>
              <option value="2024Q1">2024Q1</option>
              <option value="2024Q2">2024Q2</option>
              <option value="2024Q3">2024Q3</option>
              <option value="2024Q4">2024Q4</option>
              <option value="2025Q1">2025Q1</option>
              <option value="2025Q2">2025Q2</option>
              <option value="2025Q3">2025Q3</option>
              <option value="2025Q4">2025Q4</option>
            </select>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Min PRR Threshold</label>
            <input
              type="number"
              step="0.5"
              min="0"
              value={filters.min_prr}
              onChange={(e) => updateFilter("min_prr", parseFloat(e.target.value) || 0)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-600 mb-1">Triage Status</label>
            <select
              value={filters.status}
              onChange={(e) => updateFilter("status", e.target.value)}
              className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
            >
              <option value="">All Statuses</option>
              <option value="New">New</option>
              <option value="Pending Approval">Pending Approval</option>
              <option value="Escalated">Escalated</option>
              <option value="Closed">Closed</option>
            </select>
          </div>

          <div className="flex items-end">
            <label className="flex items-center gap-2 text-sm text-slate-700 cursor-pointer py-2">
              <input
                type="checkbox"
                checked={filters.serious_only}
                onChange={(e) => updateFilter("serious_only", e.target.checked)}
                className="rounded border-slate-300 text-indigo-600 focus:ring-indigo-500"
              />
              Serious cases only
            </label>
          </div>
        </div>
      </div>

      {/* States: Loading / Error / Empty / Data */}
      {loading && (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-sm text-slate-500">
          Loading candidate safety signals...
        </div>
      )}

      {!loading && error && (
        <div className="bg-rose-50 border border-rose-200 rounded-xl p-6 flex items-center gap-3 text-sm text-rose-800">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {!loading && !error && signals.length === 0 && (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center">
          <p className="text-base font-semibold text-slate-800">No signals match your current filters</p>
          <p className="text-sm text-slate-500 mt-1">
            Try lowering the minimum PRR threshold or clearing the drug/event search filter.
          </p>
        </div>
      )}

      {!loading && !error && signals.length > 0 && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50 text-xs font-semibold uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 text-left">Drug</th>
                  <th className="px-4 py-3 text-left">MedDRA Preferred Term</th>
                  <th className="px-4 py-3 text-right">Cases (a)</th>
                  <th className="px-4 py-3 text-right">Serious / Fatal</th>
                  <th className="px-4 py-3 text-right">PRR</th>
                  <th className="px-4 py-3 text-right">ROR</th>
                  <th className="px-4 py-3 text-center">Status</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {signals.map((sig) => (
                  <tr key={sig.id} className="hover:bg-slate-50 transition">
                    <td className="px-4 py-3.5 font-semibold text-slate-900 capitalize">
                      {sig.generic_drug_name}
                    </td>
                    <td className="px-4 py-3.5 text-slate-800">{sig.meddra_pt}</td>
                    <td className="px-4 py-3.5 text-right font-mono">{sig.case_count}</td>
                    <td className="px-4 py-3.5 text-right font-mono text-xs text-slate-600">
                      {sig.serious_count} / <span className="text-rose-600 font-semibold">{sig.death_count}</span>
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono font-bold text-indigo-700">
                      {sig.latest_prr.toFixed(2)}
                    </td>
                    <td className="px-4 py-3.5 text-right font-mono text-slate-700">
                      {sig.latest_ror.toFixed(2)}
                    </td>
                    <td className="px-4 py-3.5 text-center">
                      <span
                        className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-semibold ${
                          STATUS_BADGES[sig.status] || "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {sig.status}
                      </span>
                    </td>
                    <td className="px-4 py-3.5 text-right">
                      <Link
                        to={`/signals/${sig.id}`}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-indigo-600 hover:text-indigo-800"
                      >
                        Inspect
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="px-4 py-3 bg-slate-50 border-t border-slate-200 flex items-center justify-between text-xs text-slate-600">
            <span>
              Showing {signals.length} of {total} candidate signals
            </span>
            <div className="flex gap-2">
              <button
                disabled={filters.page <= 1}
                onClick={() => setFilters((p) => ({ ...p, page: p.page - 1 }))}
                className="px-3 py-1 border border-slate-300 rounded bg-white disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={filters.page * filters.page_size >= total}
                onClick={() => setFilters((p) => ({ ...p, page: p.page + 1 }))}
                className="px-3 py-1 border border-slate-300 rounded bg-white disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}