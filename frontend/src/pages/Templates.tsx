import { useEffect, useState } from 'react';
import { api } from '@/lib/api';
import type { SurveyTemplate } from '@/types';

export default function Templates() {
  const [templates, setTemplates] = useState<SurveyTemplate[]>([]);
  useEffect(() => { api.get<SurveyTemplate[]>('/api/templates').then(({ data }) => setTemplates(data)); }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold mb-4">Templates Google Forms</h1>
      <div className="bg-white rounded-lg shadow-sm border border-slate-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-left">
            <tr>
              <th className="px-4 py-2">Code</th>
              <th className="px-4 py-2">Libellé</th>
              <th className="px-4 py-2">Langue</th>
              <th className="px-4 py-2">Département</th>
              <th className="px-4 py-2">Form</th>
            </tr>
          </thead>
          <tbody>
            {templates.map((t) => (
              <tr key={t.id} className="border-t">
                <td className="px-4 py-2 font-mono text-xs">{t.code}</td>
                <td className="px-4 py-2">{t.label}</td>
                <td className="px-4 py-2">{t.language}</td>
                <td className="px-4 py-2">{t.department_code || '—'}</td>
                <td className="px-4 py-2">
                  <a href={t.google_form_url} target="_blank" rel="noreferrer" className="text-primary text-xs underline">
                    Ouvrir
                  </a>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {templates.length === 0 && (
        <div className="mt-4 p-4 bg-amber-50 border border-amber-200 rounded text-sm">
          Aucun template configuré pour l'instant. Demandez à un super-admin de créer les templates
          TPL_HOST, TPL_DIGI, TPL_RUN, TPL_PROJ_FR, TPL_PROJ_EN via l'API.
        </div>
      )}
    </div>
  );
}
