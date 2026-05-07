import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { api } from '@/lib/api';

interface Preview {
  invitation_id: string;
  to: string;
  to_name: string | null;
  language: string;
  project_label: string | null;
  subject: string;
  html: string;
  text: string;
}

export default function CyclePreview() {
  const { id } = useParams();
  const [data, setData] = useState<{ cycle: any; template: any; previews: Preview[] } | null>(null);
  const [selectedPreview, setSelectedPreview] = useState<Preview | null>(null);
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function load() {
    if (!id) return;
    const { data } = await api.get(`/api/cycles/${id}/preview`);
    setData(data);
    if (data.previews?.length) setSelectedPreview(data.previews[0]);
  }

  useEffect(() => { load(); }, [id]);

  async function handleApprove() {
    if (!confirm('Confirmer l\'envoi des e-mails à tous les destinataires listés ?')) return;
    setBusy(true);
    try {
      const { data } = await api.post(`/api/cycles/${id}/approve`);
      alert(`${data.sent} e-mails envoyés.`);
      navigate('/decisions');
    } catch (err: any) {
      alert(err?.response?.data?.detail || 'Échec de l\'approbation');
    } finally {
      setBusy(false);
    }
  }

  async function handleCancel() {
    if (!confirm('Annuler ce brouillon ?')) return;
    setBusy(true);
    try {
      await api.post(`/api/cycles/${id}/cancel`);
      navigate('/decisions');
    } finally {
      setBusy(false);
    }
  }

  async function handleRemove(invitationId: string) {
    if (!confirm('Retirer ce destinataire du brouillon ?')) return;
    await api.delete(`/api/cycles/invitations/${invitationId}`);
    await load();
    setSelectedPreview(null);
  }

  if (!data) return <div>Chargement…</div>;

  return (
    <div>
      <div className="flex justify-between items-start mb-6">
        <div>
          <h1 className="text-2xl font-bold">Validation brouillon — {data.template.code}</h1>
          <p className="text-slate-500 text-sm">{data.template.label}</p>
          <p className="text-xs text-slate-400 mt-1">
            Cycle <code>{data.cycle.id}</code> · {data.cycle.total_invited} destinataires · langue {data.template.language}
          </p>
        </div>
        <div className="space-x-2">
          <button onClick={handleCancel} disabled={busy}
                  className="px-4 py-2 border border-slate-300 rounded-md hover:bg-slate-50 disabled:opacity-50">
            Annuler le brouillon
          </button>
          <button onClick={handleApprove} disabled={busy || !data.previews.length}
                  className="px-4 py-2 bg-primary text-white rounded-md hover:bg-primary-dark disabled:opacity-50">
            ✓ Approuver et envoyer ({data.previews.length})
          </button>
        </div>
      </div>

      {data.previews.length === 0 ? (
        <div className="bg-amber-50 border border-amber-200 rounded p-6 text-sm">
          Aucun destinataire dans ce brouillon. Probablement parce que tous les contacts du contrat
          sont désabonnés ou en hard bounce. Annule ce brouillon.
        </div>
      ) : (
        <div className="grid grid-cols-12 gap-4">
          <aside className="col-span-4 bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden max-h-[70vh] overflow-y-auto">
            {data.previews.map((p) => (
              <div key={p.invitation_id}
                   onClick={() => setSelectedPreview(p)}
                   className={`p-3 border-b cursor-pointer text-xs ${
                     selectedPreview?.invitation_id === p.invitation_id ? 'bg-primary/10 border-l-4 border-l-primary' : 'hover:bg-slate-50'
                   }`}>
                <div className="font-semibold">{p.to_name || '—'}</div>
                <div className="text-slate-500">{p.to}</div>
                <div className="text-slate-400 mt-1 truncate">{p.project_label || '—'}</div>
                <button onClick={(e) => { e.stopPropagation(); handleRemove(p.invitation_id); }}
                        className="text-red-600 text-[10px] mt-1 hover:underline">
                  Retirer du brouillon
                </button>
              </div>
            ))}
          </aside>
          <main className="col-span-8 bg-white rounded-lg shadow-sm border border-slate-200 p-5">
            {selectedPreview ? (
              <>
                <div className="border-b pb-3 mb-3 text-sm">
                  <div><span className="font-semibold">À :</span> {selectedPreview.to}</div>
                  <div><span className="font-semibold">Sujet :</span> {selectedPreview.subject}</div>
                </div>
                <div className="border rounded bg-slate-50 p-2">
                  <iframe srcDoc={selectedPreview.html} className="w-full h-[60vh] bg-white" title="email preview" />
                </div>
              </>
            ) : (
              <div className="text-slate-500">Sélectionne un destinataire pour voir le rendu.</div>
            )}
          </main>
        </div>
      )}
    </div>
  );
}
