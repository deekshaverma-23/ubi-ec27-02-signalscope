import { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { Activity, CheckCircle2, LogOut, Menu, MessageSquareText, ShieldAlert, X } from "lucide-react";
import { getStoredUser, logoutUser } from "../api/client";

const DATA_MODE = import.meta.env.VITE_DATA_MODE || "unverified";

export default function Layout({ children }) {
  const user = getStoredUser();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);

  const handleLogout = () => {
    logoutUser();
    navigate("/login");
  };

  const navItems = [
    { to: "/", label: "Signal Overview", icon: Activity },
    { to: "/chat", label: "Label Evidence & RAG Chat", icon: MessageSquareText },
    {
      to: "/assessments",
      label: user?.role === "physician" ? "Physician Approval Queue" : "Assessments & Traces",
      icon: CheckCircle2,
    },
  ];

  const linkClass = ({ isActive }) =>
    `flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium transition ${
      isActive
        ? "bg-indigo-600 text-white shadow-sm"
        : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
    }`;

  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-white border-b border-slate-200 sticky top-0 z-30">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link to="/" className="flex items-center gap-2.5">
              <div className="bg-indigo-600 text-white p-2 rounded-lg">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div>
                <span className="font-bold text-slate-900 text-lg tracking-tight">SignalScope</span>
                <span className="hidden sm:inline-block ml-2 text-xs font-medium text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded">
                  PV Triage
                </span>
              </div>
            </Link>
          </div>

          {/* Desktop Navigation */}
          <nav className="hidden md:flex items-center gap-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink key={item.to} to={item.to} end={item.to === "/"} className={linkClass}>
                  <Icon className="w-4 h-4" />
                  {item.label}
                </NavLink>
              );
            })}
          </nav>

          {/* User Role Badge & Logout */}
          <div className="hidden md:flex items-center gap-3">
            {user && (
              <div className="text-right">
                <p className="text-xs font-semibold text-slate-800">{user.full_name}</p>
                <span
                  className={`inline-block text-[11px] font-semibold uppercase px-2 py-0.5 rounded ${
                    user.role === "physician"
                      ? "bg-emerald-100 text-emerald-800"
                      : "bg-sky-100 text-sky-800"
                  }`}
                >
                  Role: {user.role}
                </span>
              </div>
            )}
            <button
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-sm text-slate-600 hover:text-rose-600 border border-slate-200 rounded-lg hover:bg-rose-50 transition"
            >
              <LogOut className="w-4 h-4" />
              Logout
            </button>
          </div>

          {/* Mobile Hamburger */}
          <button
            onClick={() => setMobileOpen(!mobileOpen)}
            className="md:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
            aria-label="Toggle Menu"
          >
            {mobileOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
          </button>
        </div>

        {/* Mobile Drawer */}
        {mobileOpen && (
          <div className="md:hidden border-t border-slate-200 bg-white px-4 py-3 space-y-2">
            {navItems.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.to === "/"}
                  className={linkClass}
                  onClick={() => setMobileOpen(false)}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </NavLink>
              );
            })}
            <div className="pt-2 border-t border-slate-100 flex items-center justify-between">
              <div>
                <p className="text-xs font-semibold text-slate-800">{user?.full_name}</p>
                <p className="text-xs text-slate-500 uppercase">Role: {user?.role}</p>
              </div>
              <button
                onClick={handleLogout}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-rose-600 border border-rose-200 rounded-lg"
              >
                <LogOut className="w-3.5 h-3.5" />
                Logout
              </button>
            </div>
          </div>
        )}
      </header>

      <div role="note" className="border-b border-amber-200 bg-amber-50 px-4 py-2 text-xs text-amber-900">
        <div className="max-w-7xl mx-auto">
          {DATA_MODE === "synthetic_seeded"
            ? "Synthetic demo dataset (configured mode) — artificial safety reports and seeded reference labels. Not verified FDA evidence."
            : "Dataset provenance not confirmed by the UI. Verify the ingestion manifest; the data may be synthetic or contain seeded reference labels."}
        </div>
      </div>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-6">{children}</main>

      <footer className="bg-white border-t border-slate-200 py-4 px-4 text-center text-xs text-slate-500">
        SignalScope Pharmacovigilance Decision Support — Statistical
        disproportionality does not establish causality. Not medical advice.
      </footer>
    </div>
  );
}