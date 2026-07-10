import { useState } from 'react';
import { useMeta } from './api/queries';
import { DemoBanner } from './components/Banner';
import { CalendarPage } from './components/CalendarPage';
import { ImportsPage } from './components/ImportsPage';

type Tab = 'calendar' | 'imports';

const TABS: { id: Tab; label: string }[] = [
  { id: 'calendar', label: 'Calendar' },
  { id: 'imports', label: 'Imports' },
];

export default function App() {
  const [tab, setTab] = useState<Tab>('calendar');
  const meta = useMeta();

  return (
    <div className="min-h-screen">
      {meta.data?.demo_mode ? <DemoBanner /> : null}

      <header className="sticky top-0 z-30 border-b border-term-border bg-term-bg/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-3 py-2.5 sm:px-4">
          <h1 className="text-sm font-bold tracking-tight text-term-text">
            <span className="text-sky-400">Weather</span>Sniper{' '}
            <span className="hidden font-normal text-term-muted sm:inline">Trade Journal</span>
          </h1>
          <nav aria-label="Main navigation" className="flex gap-1">
            {TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                aria-current={tab === t.id ? 'page' : undefined}
                onClick={() => setTab(t.id)}
                className={`rounded px-3 py-1 text-xs font-medium transition-colors ${
                  tab === t.id
                    ? 'bg-sky-600/25 text-sky-300'
                    : 'text-term-muted hover:text-term-text'
                }`}
              >
                {t.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-3 py-3 sm:px-4 sm:py-4">
        {tab === 'calendar' ? <CalendarPage meta={meta.data} /> : <ImportsPage />}
      </main>
    </div>
  );
}
