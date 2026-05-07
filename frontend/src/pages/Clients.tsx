import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { Client } from '@/types';

export default function Clients() {
  const [clients, setClients] = useState<Client[]>([]);
  const [search, setSearch] = useState('');

  useEffect(() => {
    api.get<Client[]>('/api/clients', { params: search ? { search } : {} }).then(({ data }) => setClients(data));
  }, [search]);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Clients</h1>
      <input
        placeholder="Rechercher un client…"
        value={search}
        onChange={(e) => setSearch(e.target.value)}
        className="mb-4 px-3 py-2 border rounded-md w-80"
      />
      <div className="bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left text-slate-600">
            <tr>
              <th className="px-4 py-2">Nom</th>
              <th className="px-4 py-2">Account Manager</th>
              <th className="px-4 py-2">Source</th>
            </tr>
          </thead>
          <tbody>
            {clients.map((c) => (
              <tr key={c.id} className="border-t hover:bg-slate-50">
                <td className="px-4 py-2 font-medium">{c.name}</td>
                <td className="px-4 py-2">{c.account_manager || '—'}</td>
                <td className="px-4 py-2 text-xs">{c.source_systems.join(', ')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
