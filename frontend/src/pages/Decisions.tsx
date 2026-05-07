import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Decision } from '@/types';

export default function Decisions() {
  const [decisions, setDecisions] = useState<Decision[]>([]);
  useEffect(() => { api.get<Decision[]>('/api/decisions').then(({ data }) => setDecisions(data)); }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Décisions d'enquête</h1>
      <div className="bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-4 py-2">Contract</th>
              <th className="px-4 py-2">Template</th>
              <th className="px-4 py-2">Fréquence</th>
              <th className="px-4 py-2">Prochain envoi</th>
              <th className="px-4 py-2">Statut</th>
              <th className="px-4 py-2">Raison</th>
            </tr>
          </thead>
          <tbody>
            {decisions.map((d) => (
              <tr key={d.id} className="border-t">
                <td className="px-4 py-2 font-mono text-xs">{d.contract_id.slice(0, 8)}…</td>
                <td className="px-4 py-2 font-mono text-xs">{d.template_id.slice(0, 8)}…</td>
                <td className="px-4 py-2">{d.frequency}</td>
                <td className="px-4 py-2">
                  {d.next_send_at ? new Date(d.next_send_at).toLocaleDateString('fr-FR') : '—'}
                </td>
                <td className="px-4 py-2">{d.status}</td>
                <td className="px-4 py-2 text-xs text-slate-500">{d.reason_code}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
