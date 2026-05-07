import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { api } from '@/lib/api';
import type { Cycle, CycleKPIs, Invitation } from '@/types';

export default function CycleDetail() {
  const { id } = useParams();
  const [data, setData] = useState<{ cycle: Cycle; invitations: Invitation[]; kpis: CycleKPIs } | null>(null);

  useEffect(() => {
    if (id) api.get(`/api/cycles/${id}`).then(({ data }) => setData(data));
  }, [id]);

  if (!data) return <div>Chargement…</div>;
  const { cycle, invitations, kpis } = data;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Cycle {cycle.cycle_label}</h1>
      <p className="text-slate-500 mb-6">Démarré le {new Date(cycle.started_at).toLocaleDateString('fr-FR')}</p>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-6">
        {[
          ['Invités', kpis.total_invited],
          ['Envoyés', kpis.total_sent],
          ['Ouverts', kpis.total_opened],
          ['Répondus', kpis.total_responded],
          ['Score moyen', kpis.avg_score?.toFixed(1) ?? '—'],
        ].map(([label, value]) => (
          <div key={label as string} className="bg-white rounded-lg shadow-sm p-4 border border-slate-200">
            <div className="text-xs text-slate-500">{label}</div>
            <div className="text-2xl font-bold">{value}</div>
          </div>
        ))}
      </div>
      <a href={`/api/cycles/${cycle.id}/export.csv`}
         className="inline-block mb-4 text-sm text-primary underline">Exporter les réponses (CSV)</a>
      <div className="bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-4 py-2">Statut</th>
              <th className="px-4 py-2">Envoyé</th>
              <th className="px-4 py-2">Ouvert</th>
              <th className="px-4 py-2">Répondu</th>
              <th className="px-4 py-2">Open count</th>
            </tr>
          </thead>
          <tbody>
            {invitations.map((i) => (
              <tr key={i.id} className="border-t">
                <td className="px-4 py-2">{i.status}</td>
                <td className="px-4 py-2 text-xs">{i.sent_at ? new Date(i.sent_at).toLocaleDateString('fr-FR') : '—'}</td>
                <td className="px-4 py-2 text-xs">{i.opened_at ? new Date(i.opened_at).toLocaleDateString('fr-FR') : '—'}</td>
                <td className="px-4 py-2 text-xs">{i.responded_at ? new Date(i.responded_at).toLocaleDateString('fr-FR') : '—'}</td>
                <td className="px-4 py-2">{i.open_count}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
