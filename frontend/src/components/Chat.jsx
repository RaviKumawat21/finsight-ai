import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { streamChat } from "../lib/api.js";
import Markdown from "../lib/Markdown.jsx";
import { useReports } from "../lib/reports.jsx";

const suggestionsFor = (report) =>
  report
    ? [
        `Why did revenue change in ${report.fiscal_year}?`,
        "What are the major risks in the report?",
        "Summarize the company's growth strategy.",
        "How much cash did the company return to shareholders?",
      ]
    : [
        "Compare revenue growth across the uploaded reports.",
        "Which company has the highest operating margin?",
        "What risks do these companies have in common?",
      ];

export default function Chat({ report }) {
  const { chats, readyReports } = useReports();
  const navigate = useNavigate();
  const key = report ? `report-${report.id}` : "all";
  const [messages, setMessages] = useState(() => chats.get(key) ?? []);
  const [input, setInput] = useState("");
  const busy = messages.some((m) => m.role === "assistant" && !m.done);
  const listRef = useRef(null);
  const inputRef = useRef(null);
  const stickToBottom = useRef(true);

  // Keep the conversation when switching between Overview and Ask.
  useEffect(() => {
    chats.set(key, messages);
  }, [chats, key, messages]);

  useEffect(() => {
    const list = listRef.current;
    if (list && stickToBottom.current) list.scrollTop = list.scrollHeight;
  }, [messages]);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  function updateLast(patch) {
    setMessages((current) => {
      const next = [...current];
      const last = next[next.length - 1];
      next[next.length - 1] = { ...last, ...(typeof patch === "function" ? patch(last) : patch) };
      return next;
    });
  }

  async function ask(question) {
    const text = question.trim();
    if (!text || busy) return;
    const history = messages.filter((m) => m.content && !m.error).map(({ role, content }) => ({ role, content }));
    stickToBottom.current = true;
    setInput("");
    setMessages((current) => [
      ...current,
      { id: crypto.randomUUID(), role: "user", content: text },
      { id: crypto.randomUUID(), role: "assistant", content: "", sources: [], done: false },
    ]);

    try {
      await streamChat({
        question: text,
        reportId: report?.id ?? null,
        history,
        onEvent: (event) => {
          if (event.type === "sources") updateLast({ sources: event.sources });
          else if (event.type === "delta") updateLast((last) => ({ content: last.content + event.text }));
          else if (event.type === "error") updateLast({ error: event.message });
        },
      });
    } catch (error) {
      updateLast({ error: error.message });
    } finally {
      updateLast({ done: true });
    }
  }

  return (
    <div className="chat">
      <div className="chat-toolbar">
        <label className="chat-scope">
          Searching
          <select value={key === "all" ? "/ask" : `/reports/${report.id}/ask`} onChange={(e) => navigate(e.target.value)}>
            {readyReports.map((r) => (
              <option key={r.id} value={`/reports/${r.id}/ask`}>
                {r.company} FY{r.fiscal_year}
              </option>
            ))}
            {readyReports.length > 1 && <option value="/ask">All reports</option>}
          </select>
        </label>
        {messages.length > 0 && (
          <button className="btn btn-ghost btn-sm" type="button" disabled={busy} onClick={() => setMessages([])}>
            Clear conversation
          </button>
        )}
      </div>

      <div
        className="messages"
        ref={listRef}
        onScroll={(e) => {
          const el = e.currentTarget;
          stickToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
        }}
      >
        {messages.length === 0 ? (
          <div className="chat-empty">
            <h2>{report ? `Ask about ${report.company} FY${report.fiscal_year}` : "Ask across all reports"}</h2>
            <p>Answers come from the report text and cite the pages they use.</p>
            <div className="suggestions">
              {suggestionsFor(report).map((s) => (
                <button key={s} className="suggestion" type="button" onClick={() => ask(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} className="msg-user">
                {m.content}
              </div>
            ) : (
              <AssistantMessage key={m.id} message={m} />
            ),
          )
        )}
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          ask(input);
        }}
      >
        <textarea
          ref={inputRef}
          rows={1}
          value={input}
          maxLength={2000}
          placeholder="Ask a question…"
          aria-label="Question"
          onChange={(e) => {
            setInput(e.target.value);
            e.target.style.height = "auto";
            e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`;
          }}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault();
              ask(input);
            }
          }}
        />
        <button className="btn btn-primary" type="submit" disabled={busy || !input.trim()}>
          Send
        </button>
      </form>
      <div className="composer-hint">Enter to send · Shift + Enter for a new line</div>
    </div>
  );
}

function AssistantMessage({ message }) {
  const [openSources, setOpenSources] = useState(false);
  const [active, setActive] = useState(null);
  const sourceRefs = useRef({});

  function showSource(n) {
    setOpenSources(true);
    setActive(n);
    requestAnimationFrame(() => sourceRefs.current[n]?.scrollIntoView({ block: "nearest", behavior: "smooth" }));
  }

  let body;
  if (message.error) body = <p className="muted">{message.error}</p>;
  else if (!message.content) body = <p className="typing">Reading the report</p>;
  else body = <Markdown text={message.content} sourceCount={message.sources.length} activeSource={active} onCite={showSource} />;

  return (
    <div className="msg-assistant">
      <div className="prose">{body}</div>
      {message.done && !message.error && message.sources.length > 0 && (
        <details className="sources" open={openSources} onToggle={(e) => setOpenSources(e.currentTarget.open)}>
          <summary>{message.sources.length} sources</summary>
          <ol className="source-list">
            {message.sources.map((s) => (
              <li
                key={s.number}
                ref={(node) => (sourceRefs.current[s.number] = node)}
                className={`source${active === s.number ? " highlight" : ""}`}
              >
                <span className="source-num">{s.number}</span>
                <div>
                  <div className="source-meta">
                    {[s.company && `${s.company} FY${s.year}`, s.page && `page ${s.page}`].filter(Boolean).join(" · ") ||
                      s.source_file}
                  </div>
                  <div className="source-snippet">{s.snippet}</div>
                </div>
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  );
}
