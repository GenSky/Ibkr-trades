import { useRef, useState } from 'react';
import type { DragEvent } from 'react';
import type { ImportResult } from '../api/client';
import { useImports, useUploadImport } from '../api/queries';
import { DiagnosticsPanel } from './DiagnosticsPanel';

function statusClass(status: string): string {
  if (status === 'imported') return 'border-green-500/40 bg-green-500/15 text-green-400';
  if (status === 'duplicate') return 'border-sky-500/40 bg-sky-500/15 text-sky-400';
  if (status === 'failed') return 'border-red-500/40 bg-red-500/15 text-red-400';
  return 'border-zinc-500/40 bg-zinc-500/15 text-zinc-400';
}

function StatusPill({ status }: { status: string }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${statusClass(status)}`}
    >
      {status}
    </span>
  );
}

function UploadResult({ result }: { result: ImportResult }) {
  return (
    <div
      role="status"
      className="mt-3 rounded border border-term-border bg-term-raised px-3 py-2 text-xs"
    >
      <div className="flex flex-wrap items-center gap-2">
        <StatusPill status={result.status} />
        <span className="font-medium text-term-text">{result.filename}</span>
        <span className="text-term-faint">({result.file_type})</span>
      </div>
      <div className="num mt-1 text-term-muted">
        {result.rows_imported} imported · {result.rows_skipped} skipped ·{' '}
        {result.rows_duplicate} duplicate
      </div>
      {result.warnings.length > 0 ? (
        <ul className="mt-1 list-inside list-disc space-y-0.5 text-amber-400">
          {result.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

export function ImportsPage() {
  const imports = useImports();
  const upload = useUploadImport();
  const [dragOver, setDragOver] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (file) upload.mutate(file);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragOver(false);
    handleFiles(e.dataTransfer.files);
  }

  return (
    <div className="space-y-4">
      <section aria-label="Upload statement" className="panel p-4">
        <h2 className="text-sm font-semibold text-term-text">Import IBKR statements</h2>
        <p className="mt-0.5 text-xs text-term-faint">
          Activity Flex and Trade Confirmation Flex reports, XML or CSV.
        </p>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={onDrop}
          className={`mt-3 flex flex-col items-center justify-center gap-2 rounded-md border-2 border-dashed px-4 py-8 text-center transition-colors ${
            dragOver ? 'border-sky-500/70 bg-sky-500/10' : 'border-term-border bg-term-raised/50'
          }`}
        >
          <p className="text-sm text-term-muted">Drag and drop a .xml or .csv file here</p>
          <p className="text-xs text-term-faint">or</p>
          <button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={upload.isPending}
            className="rounded bg-sky-600/80 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-600 disabled:opacity-50"
          >
            {upload.isPending ? 'Uploading…' : 'Choose file'}
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".xml,.csv"
            aria-label="Statement file"
            className="sr-only"
            onChange={(e) => {
              handleFiles(e.target.files);
              e.target.value = '';
            }}
          />
        </div>

        {upload.isError ? (
          <p role="alert" className="mt-3 text-xs text-red-400">
            Upload failed:{' '}
            {upload.error instanceof Error ? upload.error.message : 'unknown error'}
          </p>
        ) : null}
        {upload.data ? <UploadResult result={upload.data} /> : null}

        <p className="mt-3 text-[11px] text-term-faint">
          Account numbers are always masked (e.g. U***4567). Files are processed locally by your
          own backend and are never sent anywhere external.
        </p>
      </section>

      <section aria-label="Import history" className="panel overflow-hidden">
        <h2 className="border-b border-term-border px-4 py-2.5 text-sm font-semibold text-term-text">
          Import history
        </h2>

        {imports.isLoading ? (
          <p className="px-4 py-4 text-sm text-term-muted">Loading imports…</p>
        ) : null}
        {imports.isError ? (
          <p role="alert" className="px-4 py-4 text-sm text-red-400">
            Failed to load imports:{' '}
            {imports.error instanceof Error ? imports.error.message : 'unknown error'}
          </p>
        ) : null}
        {imports.data && imports.data.length === 0 ? (
          <p className="px-4 py-4 text-sm text-term-faint">No imports yet.</p>
        ) : null}

        {imports.data && imports.data.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full min-w-max border-collapse text-left">
              <thead className="bg-term-raised">
                <tr>
                  {['File', 'Type', 'Status', 'Imported', 'Skipped', 'Duplicate', 'Warnings', 'Time'].map(
                    (h) => (
                      <th key={h} scope="col" className="th">
                        {h}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-term-border">
                {imports.data.map((imp) => (
                  <FragmentRows key={imp.id}>
                    <tr
                      className="cursor-pointer hover:bg-term-raised/60"
                      onClick={() => setExpandedId(expandedId === imp.id ? null : imp.id)}
                    >
                      <td className="td">
                        <button
                          type="button"
                          aria-expanded={expandedId === imp.id}
                          className="font-medium text-term-text hover:text-sky-300"
                          onClick={(e) => {
                            e.stopPropagation();
                            setExpandedId(expandedId === imp.id ? null : imp.id);
                          }}
                        >
                          {imp.filename}
                        </button>
                      </td>
                      <td className="td text-term-muted">{imp.file_type}</td>
                      <td className="td">
                        <StatusPill status={imp.status} />
                      </td>
                      <td className="td num text-green-400">{imp.rows_imported}</td>
                      <td className="td num text-term-muted">{imp.rows_skipped}</td>
                      <td className="td num text-term-muted">{imp.rows_duplicate}</td>
                      <td className={`td num ${imp.warning_count > 0 ? 'text-amber-400' : 'text-term-faint'}`}>
                        {imp.warning_count}
                      </td>
                      <td className="td num text-term-faint">
                        {imp.imported_at.replace('T', ' ').replace('Z', ' UTC')}
                      </td>
                    </tr>
                    {expandedId === imp.id ? (
                      <tr>
                        <td colSpan={8} className="p-0">
                          <DiagnosticsPanel importId={imp.id} />
                        </td>
                      </tr>
                    ) : null}
                  </FragmentRows>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </section>
    </div>
  );
}

function FragmentRows({ children }: { children: React.ReactNode }) {
  return <>{children}</>;
}
