import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { SurveyTemplate } from '@/types';

export default function Responses() {
  const [templates, setTemplates] = useState<SurveyTemplate[]>([]);
  const [templateId, setTemplateId] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.get<SurveyTemplate[]>('/api/templates').then(({ data }) => {
      setTemplates(data);
      if (data.length) setTemplateId(data[0].id);
    });
  }, []);

  async function handleUpload() {
    if (!file || !templateId) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('template_id', templateId);
      const { data } = await api.post('/api/responses/upload', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setResult(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Échec de l\'upload');
    } finally {
      setBusy(false);
    }
  }

  async function handlePollSheet() {
    if (!templateId) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const { data } = await api.post(`/api/responses/poll-sheet/${templateId}`);
      setResult(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Échec du poll');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Réponses aux enquêtes</h1>
      <p className="text-slate-500 mb-6">
        Trois canaux possibles. Choisis selon ta préférence — tout finit dans la même table de réponses.
      </p>

      <div className="grid md:grid-cols-2 gap-4 max-w-5xl">
        {/* Upload XLSX */}
        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-6">
          <h2 className="font-semibold mb-1">A — Upload XLSX</h2>
          <p className="text-sm text-slate-500 mb-4">
            Télécharge depuis Google Sheets le fichier des réponses (« Réponses au formulaire 1 »)
            puis dépose-le ici. Format identique aux 5 fichiers du rar fourni au départ.
          </p>
          <select value={templateId} onChange={(e) => setTemplateId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-md mb-3">
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.code} — {t.label}</option>
            ))}
          </select>
          <input type="file" accept=".xlsx,.xls"
                 onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                 className="w-full text-sm mb-3" />
          <button onClick={handleUpload} disabled={!file || busy}
                  className="bg-primary text-white px-4 py-2 rounded-md hover:bg-primary-dark disabled:opacity-50">
            {busy ? 'Upload en cours…' : 'Importer les réponses'}
          </button>
        </div>

        {/* Poll Sheet directly */}
        <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-6">
          <h2 className="font-semibold mb-1">B — Lecture directe Google Sheet</h2>
          <p className="text-sm text-slate-500 mb-4">
            Le système lit la Sheet liée au template via l'API Google Sheets. Nécessite
            qu'un service account soit configuré (<code>GOOGLE_SERVICE_ACCOUNT_JSON</code>) et
            que la Sheet soit partagée avec son adresse e-mail. Polling automatique toutes les
            15 minutes ; bouton ci-dessous = poll immédiat.
          </p>
          <select value={templateId} onChange={(e) => setTemplateId(e.target.value)}
                  className="w-full px-3 py-2 border rounded-md mb-3">
            {templates.map((t) => (
              <option key={t.id} value={t.id}>{t.code} — {t.label}</option>
            ))}
          </select>
          <button onClick={handlePollSheet} disabled={!templateId || busy}
                  className="bg-primary text-white px-4 py-2 rounded-md hover:bg-primary-dark disabled:opacity-50">
            {busy ? 'Lecture…' : 'Poll Sheet maintenant'}
          </button>
        </div>
      </div>

      {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded text-sm text-red-700">{error}</div>}
      {result && (
        <div className="mt-6 p-4 bg-emerald-50 border border-emerald-200 rounded text-sm max-w-3xl">
          <div className="font-semibold mb-2">Résultat</div>
          <pre className="text-xs bg-white p-3 rounded overflow-auto">{JSON.stringify(result, null, 2)}</pre>
        </div>
      )}

      <div className="mt-6 max-w-3xl bg-slate-50 border border-slate-200 rounded p-4 text-xs">
        <strong>C — Apps Script webhook (instantané)</strong><br />
        En plus des deux options ci-dessus, chaque template configuré possède un endpoint webhook
        signé HMAC-SHA256 que le Google Form peut appeler à chaque soumission via Apps Script.
        Voir <code>docs/apps-script-template.gs</code>. Ce canal est le plus rapide (réponse
        capturée en moins de 2 secondes après soumission).
      </div>
    </div>
  );
}
