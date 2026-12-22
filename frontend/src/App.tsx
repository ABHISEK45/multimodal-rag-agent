import { useEffect, useState } from "react";
import * as api from "./api";

const ACCEPT = ".pdf,.txt,.csv,.png,.jpg,.jpeg";

export default function App() {
  const [providers, setProviders] = useState<api.Provider[] | null>(null);
  const [provider, setProvider] = useState("gemini");
  const [files, setFiles] = useState<string[]>([]);
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState<api.Answer | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");

  // Runs an action with a loading message; any error is shown and loading always ends.
  async function run(message: string, action: () => Promise<void>) {
    setBusy(message);
    setError("");
    try {
      await action();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  useEffect(() => {
    run("Connecting to the server…", async () => {
      const list = await api.getProviders();
      setProviders(list);
      if (list.length) setProvider(list[0].id);
      setFiles(await api.listFiles());
    });
  }, []);

  const upload = (file: File) =>
    run(`Reading ${file.name}…`, async () => {
      await api.uploadFile(file);
      setFiles(await api.listFiles());
    });

  const uploadSample = () =>
    run("Loading the sample document…", async () => {
      const blob = await (await fetch("/sample.pdf")).blob();
      await api.uploadFile(new File([blob], "nasa-sls-fact-sheet.pdf", { type: "application/pdf" }));
      setFiles(await api.listFiles());
    });

  const remove = (name: string) =>
    run(`Removing ${name}…`, async () => {
      await api.removeFile(name);
      setFiles(await api.listFiles());
    });

  const clear = () =>
    run("Removing all files…", async () => {
      await api.clearAll();
      setFiles([]);
      setResult(null);
    });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    if (!question.trim()) return;
    run("Generating the answer…", async () => setResult(await api.ask(question.trim(), provider)));
  };

  return (
    <main>
      <h1>Multimodal RAG Assistant</h1>
      <p className="muted">
        Upload PDFs, text, CSV or images, then ask questions. Answers cite your files. Files are deleted after 24
        hours.
      </p>
      {providers === null && (
        <p className="note">The free server sleeps when idle, so the first request can take about a minute.</p>
      )}

      <section>
        <h2>Your files</h2>
        <div className="row">
          <label className="button">
            Upload a file
            <input
              type="file"
              accept={ACCEPT}
              hidden
              disabled={!!busy}
              onChange={(e) => {
                const file = e.target.files?.[0];
                e.target.value = "";
                if (file) upload(file);
              }}
            />
          </label>
          <button className="secondary" onClick={uploadSample} disabled={!!busy}>
            Try a sample document (NASA SLS fact sheet)
          </button>
        </div>
        <p className="muted small">PDF, TXT, CSV, PNG or JPG · up to 5 files, 10 MB each, 30 PDF pages in total</p>
        {files.length > 0 && (
          <ul className="files">
            {files.map((name) => (
              <li key={name}>
                {name}
                <button className="link" onClick={() => remove(name)} disabled={!!busy}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
        {files.length > 1 && (
          <button className="link" onClick={clear} disabled={!!busy}>
            Remove all
          </button>
        )}
      </section>

      <section>
        <h2>Ask a question</h2>
        <form onSubmit={submit} className="row">
          <select value={provider} onChange={(e) => setProvider(e.target.value)} aria-label="Model">
            {(providers ?? []).map((p) => (
              <option key={p.id} value={p.id}>
                {p.label} ({p.model})
              </option>
            ))}
          </select>
          <input
            value={question}
            maxLength={500}
            placeholder="What does the document say about…?"
            onChange={(e) => setQuestion(e.target.value)}
          />
          <button disabled={!!busy || !providers?.length || !files.length}>Ask</button>
        </form>
      </section>

      {busy && <p className="status">{busy}</p>}
      {error && <p className="error">{error}</p>}

      {result && !busy && (
        <section>
          <h2>Answer</h2>
          <p className="answer">{result.answer}</p>
          {result.sources.length > 0 && (
            <ol className="sources">
              {result.sources.map((s) => (
                <li key={s.number} value={s.number}>
                  <strong>
                    {s.file_name}
                    {s.page ? `, page ${s.page}` : ""}
                  </strong>
                  {s.thumbnail ? <img src={s.thumbnail} alt={s.file_name} /> : <p className="muted">{s.snippet.length >= 300 ? `${s.snippet}…` : s.snippet}</p>}
                </li>
              ))}
            </ol>
          )}
        </section>
      )}
    </main>
  );
}
