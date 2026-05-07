import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Decision } from '@/types';

interface KPI { label: string; value: string | number; sub?: string }

function KpiCard({ label, value, sub }: KPI) {
  return (
    <div className="bg-white rounded-lg shadow-sm p-5 border border-slate-200">
      <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
      <div className="text-3xl font-bold text-slate-800 mt-1">{value}</div>
      {sub && <div className="text-xs text-slate-500 mt-1">{sub}</div>}
    </div>
  );
}

export default function Dashboard() {
  const [decisions, setDecisions] = useState<Decision[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.get<Decision[]>('/api/decisions').then(({ data }) => {
      setDecisions(data);
      setLoading(false);
    });
  }, []);

  const total = decisions.length;
  const active = decisions.filter((d) => d.status === 'active' || d.status === 'pending').length;
  const yearly = decisions.filter((d) => d.frequency === 'yearly').length;
  const oneshot = decisions.filter((d) => d.frequency === 'oneshot').length;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Tableau de bord</h1>
      <p className="text-slate-500 mb-6">Vue d'ensemble du portefeuille d'enquêtes.</p>
      {loading ? <div>Chargement…</div> : (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-8">
            <KpiCard label="Décisions totales" value={total} />
            <KpiCard label="Actives ou en attente" value={active} />
            <KpiCard label="Annuelles" value={yearly} />
            <KpiCard label="One-shot" value={oneshot} />
          </div>
          <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-6">
            <h2 className="font-semibold mb-2">Prochains envois</h2>
            <table className="w-full text-sm">
              <thead className="text-left text-slate-500 border-b">
                <tr>
                  <th className="py-2">Décision</th>
                  <th>Template</th>
                  <th>Fréquence</th>
                  <th>Prochain envoi</th>
                  <th>Statut</th>
                </tr>
              </thead>
              <tbody>
                {decisions.slice(0, 15).map((d) => (
                  <tr key={d.id} className="border-b last:border-0">
                    <td className="py-2 text-xs font-mono">{d.id.slice(0, 8)}…</td>
                    <td className="text-xs">{d.template_id.slice(0, 8)}…</td>
                    <td>{d.frequency}</td>
                    <td>{d.next_send_at ? new Date(d.next_send_at).toLocaleDateString('fr-FR') : '—'}</td>
                    <td>
                      <span className="px-2 py-0.5 text-xs rounded bg-slate-100">{d.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
