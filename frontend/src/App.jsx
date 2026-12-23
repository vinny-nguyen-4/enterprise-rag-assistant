import { useEffect, useState } from "react";

const EXAMPLES = [
  "How many PTO days can I carry over?",
  "What is the daily meal allowance and how long do I have to submit expenses?",
  "Can any employee approve a purchase?",
  "What is the dress code for the holiday party?",
];

const STATUS_LABEL = { answered: "Answered", refused: "Not in the policies", blocked: "Blocked by guardrail" };

export default function App() {
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [docs, setDocs] = useState([]);
  const [voted, setVoted] = useState(false);

  useEffect(() => {
    fetch("/api/documents").then((r) => r.json()).then(setDocs).catch(() => setDocs([]));
  }, []);

  async function ask(q) {
    const text = (q ?? question).trim();
    if (!text) return;
    setQuestion(text);
    setLoading(true);
    setError("");
    setVoted(false);
    try {
      const res = await fetch("/api/ask", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: text }),
      });
      if (!res.ok) throw new Error(`Request failed (${res.status})`);
      setResult(await res.json());
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function vote(helpful) {
    await fetch("/api/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query_id: result.query_id, helpful }),
    });
    setVoted(true);
  }

  return (
    <div className="page">
      <header>
        <h1>Northwind Policy Assistant</h1>
        <p className="sub">Answers come only from company policies, with citations. Fictional company and data.</p>
      </header>

      <main>
        <section className="ask">
          <form onSubmit={(e) => { e.preventDefault(); ask(); }}>
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about PTO, expenses, security, benefits..."
              rows={3}
              maxLength={1000}
            />
            <button type="submit" disabled={loading}>{loading ? "Thinking..." : "Ask"}</button>
          </form>
          <div className="examples">
            {EXAMPLES.map((ex) => (
              <button key={ex} className="chip" onClick={() => ask(ex)}>{ex}</button>
            ))}
          </div>
          {error && <p className="error">{error}</p>}

          {result && (
            <article className={`result ${result.status}`}>
              <span className="badge">{STATUS_LABEL[result.status]}</span>
              <p className="answer">{result.answer}</p>

              {result.warnings.map((w) => <p key={w} className="warning">⚠ {w}</p>)}
              {result.quarantined.length > 0 && (
                <p className="note">Guardrail quarantined {result.quarantined.join(", ")} (injected instructions).</p>
              )}

              {result.citations.length > 0 && (
                <ul className="citations">
                  {result.citations.map((c) => (
                    <li key={c.chunk_id}><strong>{c.title}</strong> · {c.section} <code>{c.chunk_id}</code> score {c.score}</li>
                  ))}
                </ul>
              )}

              <details>
                <summary>Agent trace</summary>
                <ol className="trace">
                  {result.trace.map((s, i) => <li key={i}><code>{s.name}</code> {s.detail} <em>{s.ms} ms</em></li>)}
                </ol>
              </details>

              {result.status === "answered" && (
                voted ? <p className="note">Thanks for the feedback.</p> : (
                  <div className="feedback">Helpful?
                    <button onClick={() => vote(true)}>Yes</button>
                    <button onClick={() => vote(false)}>No</button>
                  </div>
                )
              )}
            </article>
          )}
        </section>

        <aside>
          <h2>Indexed documents</h2>
          <ul className="docs">
            {docs.map((d) => (
              <li key={d.doc_id}>
                {d.title} <span className="muted">({d.sections} sections)</span>
                {!d.trusted && <span className="untrusted">unreviewed upload</span>}
              </li>
            ))}
          </ul>
        </aside>
      </main>
    </div>
  );
}
