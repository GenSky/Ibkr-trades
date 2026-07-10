import { useImportDetail } from '../api/queries';
import { pnlClass } from '../lib/money';

interface DiagnosticsPanelProps {
  importId: number;
}

export function DiagnosticsPanel({ importId }: DiagnosticsPanelProps) {
  const { data, isLoading, isError, error } = useImportDetail(importId);

  if (isLoading) {
    return <p className="px-3 py-3 text-xs text-term-muted">Loading diagnostics…</p>;
  }
  if (isError || !data) {
    return (
      <p role="alert" className="px-3 py-3 text-xs text-red-400">
        Failed to load diagnostics: {error instanceof Error ? error.message : 'unknown error'}
      </p>
    );
  }

  return (
    <div className="space-y-4 border-t border-term-border bg-term-bg/40 px-3 py-3">
      <div className="num text-[11px] text-term-faint">
        sha256 {data.sha256.slice(0, 16)}… · {data.file_type}
      </div>

      <div>
        <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-term-muted">
          Sections
        </h4>
        {data.sections.length === 0 ? (
          <p className="text-xs text-term-faint">No sections.</p>
        ) : (
          <div className="overflow-x-auto rounded border border-term-border">
            <table className="w-full min-w-max border-collapse text-left">
              <thead className="bg-term-raised">
                <tr>
                  {['Section', 'Rows', 'Imported', 'Skipped', 'Duplicates', 'Recognized', 'Unknown fields'].map(
                    (h) => (
                      <th key={h} scope="col" className="th">
                        {h}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody className="divide-y divide-term-border">
                {data.sections.map((section) => (
                  <tr key={section.name}>
                    <td className="td font-medium text-term-text">{section.name}</td>
                    <td className="td num">{section.rows}</td>
                    <td className="td num text-green-400">{section.imported}</td>
                    <td className="td num text-term-muted">{section.skipped}</td>
                    <td className="td num text-term-muted">{section.duplicates}</td>
                    <td className="td num text-term-muted">{section.recognized_fields.length}</td>
                    <td className="td">
                      {section.unknown_fields.length === 0 ? (
                        <span className="text-term-faint">—</span>
                      ) : (
                        <span className="flex flex-wrap gap-1">
                          {section.unknown_fields.map((field) => (
                            <span
                              key={field}
                              className="num rounded-full border border-amber-500/40 bg-amber-500/10 px-1.5 py-px text-[10px] text-amber-400"
                            >
                              {field}
                            </span>
                          ))}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <div>
        <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-term-muted">
          Warnings ({data.warnings.length})
        </h4>
        {data.warnings.length === 0 ? (
          <p className="text-xs text-term-faint">No warnings.</p>
        ) : (
          <ul className="list-inside list-disc space-y-0.5 text-xs text-amber-400">
            {data.warnings.map((w, i) => (
              <li key={i}>{w}</li>
            ))}
          </ul>
        )}
      </div>

      <div>
        <h4 className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-term-muted">
          Reconciliation differences ({data.reconciliation.length})
        </h4>
        {data.reconciliation.length === 0 ? (
          <p className="text-xs text-term-faint">No differences.</p>
        ) : (
          <div className="overflow-x-auto rounded border border-term-border">
            <table className="w-full min-w-max border-collapse text-left">
              <thead className="bg-term-raised">
                <tr>
                  {['Scope', 'Key', 'Field', 'Ours', 'Reported', 'Difference', 'Status', 'Note'].map((h) => (
                    <th key={h} scope="col" className="th">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-term-border">
                {data.reconciliation.map((row, i) => (
                  <tr key={i}>
                    <td className="td text-term-muted">{row.scope}</td>
                    <td className="td num">{row.key}</td>
                    <td className="td text-term-text">{row.field}</td>
                    <td className="td num">{row.ours}</td>
                    <td className="td num">{row.reported}</td>
                    <td className={`td num ${pnlClass(row.difference)}`}>{row.difference}</td>
                    <td className="td text-term-muted">{row.status}</td>
                    <td className="td text-term-faint">{row.note ?? ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
