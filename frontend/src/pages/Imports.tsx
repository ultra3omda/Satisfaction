import { useState } from 'react';
import { api } from '@/lib/api';

type Source = 'BD_Client' | 'RUN_SERVICES';

export default function Imports() {
  const [source, setSource] = useState<Source>('BD_Client');
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  async function handleUpload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      fd.append('source', source);
      const { data } = await api.post('/api/imports/odoo', fd, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      setResult(data);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Échec de l\'import');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Imports Odoo</h1>
      <p className="text-slate-500 mb-6">Charger un export XLSX. Les imports sont idempotents (SHA256).</p>

      <div className="bg-white rounded-lg shadow-sm border border-slate-200 p-6 max-w-2xl">
        <div className="mb-4">
          <label className="block text-sm font-medium mb-2">Source du fichier</label>
          <select value={source} onChange={(e) => setSource(e.target.value as Source)}
                  className="w-full px-3 py-2 border rounded-md">
            <option value="BD_Client">BD_Client.xlsx (contrats Odoo)</option>
            <option value="RUN_SERVICES">Base_Clients_RUN_SERVICES.xlsx (services RUN)</option>
          </select>
        </div>
        <div className="mb-4">
          <label className="block text-sm font-medium mb-2">Fichier XLSX</label>
          <input
            type="file" accept=".xlsx,.xls"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            className="w-full text-sm"
          />
        </div>
        <button
          onClick={handleUpload}
          disabled={!file || busy}
          className="bg-primary hover:bg-primary-dark text-white px-4 py-2 rounded-md font-semibold disabled:opacity-50"
        >
          {busy ? 'Import en cours…' : 'Importer'}
        </button>

        {error && <div className="mt-4 p-3 bg-red-50 border border-red-200 rounded text-sm text-red-700">{error}</div>}

        {result && (
          <div className="mt-6 p-4 bg-emerald-50 border border-emerald-200 rounded text-sm">
            <div className="font-semibold mb-2">Résultat de l'import</div>
            <pre className="text-xs bg-white p-3 rounded overflow-auto">{JSON.stringify(result, null, 2)}</pre>
          </div>
        )}
      </div>
    </div>
  );
}
