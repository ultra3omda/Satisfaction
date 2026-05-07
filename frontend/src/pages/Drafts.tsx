import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '@/lib/api';

interface DraftCycle {
  id: string;
  cycle_label: string;
  status: string;
  total_invited: number;
  started_at: string;
}

export default function Drafts() {
  const [drafts, setDrafts] = useState<DraftCycle[]>([]);
  const [loading, setLoading] = useState(true);
  const navigate = useNavigate();

  async function load() {
    setLoading(true);
    // We list invitations with status=draft and group by cycle — quick & dirty for v1
    const { data } = await api.get('/api/invitations', { params: { status: 'draft' } });
    const map = new Map<string, DraftCycle>();
    for (const inv of data) {
      if (!map.has(inv.cycle_id)) {
        map.set(inv.cycle_id, {
          id: inv.cycle_id,
          cycle_label: '—',
          status: 'draft',
          total_invited: 0,
          started_at: inv.created_at || '',
        });
      }
      map.get(inv.cycle_id)!.total_invited++;
    }
    setDrafts(Array.from(map.values()));
    setLoading(false);
  }

  useEffect(() => { load(); }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Brouillons à valider</h1>
      <p className="text-slate-500 mb-6">
        Cycles préparés par le scheduler en attente de votre validation manuelle. Les e-mails ne sont
        envoyés qu'après approbation.
      </p>
      {loading ? <div>Chargement…</div> : drafts.length === 0 ? (
        <div className="bg-emerald-50 border border-emerald-200 rounded p-6 text-sm">
          Aucun brouillon en attente. Le scheduler en créera automatiquement à la prochaine date d'envoi
          calendaire (15 janvier pour TPL_HOST/TPL_DIGI, 1er février pour TPL_RUN).
        </div>
      ) : (
        <div className="bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden">
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left">
              <tr>
                <th className="px-4 py-2">Cycle</th>
                <th className="px-4 py-2">Destinataires prévus</th>
                <th className="px-4 py-2">Action</th>
              </tr>
            </thead>
            <tbody>
              {drafts.map((d) => (
                <tr key={d.id} className="border-t">
                  <td className="px-4 py-2 font-mono text-xs">{d.id.slice(0, 12)}…</td>
                  <td className="px-4 py-2">{d.total_invited}</td>
                  <td className="px-4 py-2 space-x-2">
                    <button
                      onClick={() => navigate(`/cycles/${d.id}/preview`)}
                      className="text-primary underline text-xs"
                    >
                      Prévisualiser
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
