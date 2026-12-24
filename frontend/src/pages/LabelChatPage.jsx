import { useState } from "react";
import { BookOpen, FileText, Send, Sparkles } from "lucide-react";
import { askLabelChat } from "../api/client";

const DRUGS = [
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

const SAMPLE_PROMPTS = [
  "Is hepatotoxicity listed on the label for amiodarone?",
  "What warnings does the label give about QT prolongation for levofloxacin?",
  "Does the label for atorvastatin mention rhabdomyolysis?",
  "What is the recommended pediatric intravenous dose for aspirin?",
];

export default function LabelChatPage() {
  const [drugFilter, setDrugFilter] = useState("");
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);

  const handleAsk = async (queryText) => {
    const q = (queryText ?? question).trim();
    if (!q) return;
    setQuestion("");
    setLoading(true);

    try {
      const res = await askLabelChat(q, drugFilter || null, 4);
      setHistory((prev) => [...prev, { question: q, drugFilter, response: res }]);
    } catch (err) {
      setHistory((prev) => [
        ...prev,
        {
          question: q,
          drugFilter,
          response: {
            answer: err.response?.data?.error?.message || "Error querying FDA label corpus.",
            citations: [],
            grounded: false,
          },
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900">FDA Label Evidence & RAG Assistant</h1>
        <p className="text-sm text-slate-600">
          Grounded strictly in Boxed Warning, Warnings & Precautions, and Adverse Reactions SPL sections
        </p>
      </div>

      {/* Controls */}
      <div className="bg-white p-4 rounded-xl border border-slate-200 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row gap-3">
          <select
            value={drugFilter}
            onChange={(e) => setDrugFilter(e.target.value)}
            className="sm:w-56 px-3 py-2 border border-slate-300 rounded-lg text-sm bg-white"
          >
            <option value="">All Selected Drugs</option>
            {DRUGS.filter(Boolean).map((d) => (
              <option key={d} value={d}>
                {d.charAt(0).toUpperCase() + d.slice(1)}
              </option>
            ))}
          </select>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              handleAsk();
            }}
            className="flex-1 flex gap-2"
          >
            <input
              type="text"
              placeholder="Ask about listed adverse reactions, boxed warnings, or precautions..."
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              className="flex-1 px-3.5 py-2 border border-slate-300 rounded-lg text-sm"
            />
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 text-white text-sm font-semibold rounded-lg"
            >
              <Send className="w-4 h-4" />
              Ask
            </button>
          </form>
        </div>

        <div className="flex flex-wrap gap-2 pt-1">
          {SAMPLE_PROMPTS.map((sp) => (
            <button
              key={sp}
              type="button"
              onClick={() => handleAsk(sp)}
              className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 transition"
            >
              <Sparkles className="w-3 h-3" />
              {sp}
            </button>
          ))}
        </div>
      </div>

      {/* Conversation History */}
      {history.length === 0 && !loading && (
        <div className="bg-white rounded-xl border border-slate-200 p-10 text-center text-sm text-slate-500">
          <BookOpen className="w-8 h-8 text-indigo-400 mx-auto mb-2" />
          Ask any label listedness question above. Unsupported questions outside the SPL corpus are explicitly declined.
        </div>
      )}

      <div className="space-y-4">
        {history.map((item, idx) => (
          <div key={idx} className="bg-white rounded-xl border border-slate-200 p-5 space-y-4 shadow-sm">
            <div className="border-b border-slate-100 pb-3">
              <span className="text-xs font-semibold uppercase text-indigo-600">
                Query {item.drugFilter ? `(${item.drugFilter})` : "(All Drugs)"}
              </span>
              <p className="text-sm font-semibold text-slate-900 mt-0.5">{item.question}</p>
            </div>

            <div className="text-sm text-slate-800 whitespace-pre-line leading-relaxed">
              {item.response.answer}
            </div>

            {item.response.citations && item.response.citations.length > 0 && (
              <div className="pt-3 border-t border-slate-100 space-y-2">
                <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                  Verifiable SPL Source Citations ({item.response.citations.length})
                </p>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                  {item.response.citations.map((cit) => (
                    <div
                      key={cit.chunk_id}
                      className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between font-semibold text-indigo-800">
                        <span className="inline-flex items-center gap-1 capitalize">
                          <FileText className="w-3.5 h-3.5" />
                          {cit.drug_name} — {cit.section_name.replaceAll("_", " ")}
                        </span>
                        <span className="font-mono text-[11px] text-slate-500">
                          sim: {cit.score}
                        </span>
                      </div>
                      <p className="text-[11px] text-slate-500 font-mono">
                        SPL Set ID: {cit.set_id} | Chunk #{cit.chunk_index}
                      </p>
                      <p className="text-slate-700">{cit.excerpt}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}

        {loading && (
          <div className="bg-white rounded-xl border border-slate-200 p-6 text-center text-sm text-slate-500">
            Retrieving FDA SPL sections and generating cited response via Ollama...
          </div>
        )}
      </div>
    </div>
  );
}