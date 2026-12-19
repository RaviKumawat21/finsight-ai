import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../lib/api.js";
import { guessFromFilename } from "../lib/format.js";
import { useReports } from "../lib/reports.jsx";

const MAX_MB = 50;
const EMPTY = { file: null, company: "", year: "" };

export default function UploadDialog({ open, onClose }) {
  const dialogRef = useRef(null);
  const { refresh } = useReports();
  const navigate = useNavigate();
  const [form, setForm] = useState(EMPTY);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [dragging, setDragging] = useState(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (open && !dialog.open) {
      setForm(EMPTY);
      setError("");
      setSubmitting(false);
      dialog.showModal();
    } else if (!open && dialog.open) {
      dialog.close();
    }
  }, [open]);

  function chooseFile(file) {
    if (!file) return;
    if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") {
      setError("Please choose a PDF file.");
      return;
    }
    if (file.size > MAX_MB * 1024 * 1024) {
      setError(`The file is larger than ${MAX_MB} MB.`);
      return;
    }
    const guess = guessFromFilename(file.name);
    setForm((f) => ({ file, company: f.company || guess.company, year: f.year || guess.year }));
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const company = form.company.trim();
    const year = Number(form.year);
    if (!form.file) return setError("Choose a PDF to upload.");
    if (!company) return setError("Enter the company name.");
    if (!year || year < 1990 || year > 2100) return setError("Enter a valid fiscal year.");

    setSubmitting(true);
    try {
      const report = await api.uploadReport({ file: form.file, company, fiscalYear: year });
      await refresh();
      onClose();
      navigate(`/reports/${report.id}`);
    } catch (err) {
      setError(err.message);
      setSubmitting(false);
    }
  }

  return (
    <dialog className="dialog" ref={dialogRef} onClose={onClose} aria-labelledby="upload-title">
      <form onSubmit={handleSubmit} noValidate>
        <header className="dialog-head">
          <h2 id="upload-title">Upload annual report</h2>
          <p className="muted">PDF of an annual report or 10-K, up to {MAX_MB} MB.</p>
        </header>

        <label
          className={`dropzone${dragging ? " dragging" : ""}`}
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            chooseFile(e.dataTransfer.files[0]);
          }}
        >
          <input
            type="file"
            accept="application/pdf,.pdf"
            hidden
            onChange={(e) => {
              chooseFile(e.target.files[0]);
              e.target.value = "";
            }}
          />
          {form.file ? (
            <span className="dropzone-file">
              <span className="file-name">{form.file.name}</span>
              <span className="muted">{(form.file.size / 1024 / 1024).toFixed(1)} MB · click to change</span>
            </span>
          ) : (
            <span>
              <strong>Choose a PDF</strong> or drag it here
            </span>
          )}
        </label>

        <div className="field-row">
          <label className="field">
            <span>Company</span>
            <input
              type="text"
              value={form.company}
              onChange={(e) => setForm((f) => ({ ...f, company: e.target.value }))}
              maxLength={200}
              placeholder="e.g. Apple"
              autoComplete="off"
            />
          </label>
          <label className="field">
            <span>Fiscal year</span>
            <input
              type="number"
              value={form.year}
              onChange={(e) => setForm((f) => ({ ...f, year: e.target.value }))}
              min={1990}
              max={2100}
              placeholder="2024"
            />
          </label>
        </div>

        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}

        <footer className="dialog-foot">
          <button className="btn" type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" type="submit" disabled={submitting}>
            {submitting ? "Uploading…" : "Upload"}
          </button>
        </footer>
      </form>
    </dialog>
  );
}
