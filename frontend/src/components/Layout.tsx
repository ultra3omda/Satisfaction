import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom';
import { LayoutDashboard, Users, FileText, ListChecks, Upload, LogOut, ClipboardCheck, Inbox } from 'lucide-react';
import { fetchMe, logout } from '@/lib/auth';
import type { User } from '@/types';

const navItems = [
  { to: '/dashboard', label: 'Tableau de bord',  icon: LayoutDashboard },
  { to: '/drafts',    label: 'Brouillons à valider', icon: ClipboardCheck },
  { to: '/clients',   label: 'Clients',          icon: Users },
  { to: '/templates', label: 'Templates',        icon: FileText },
  { to: '/decisions', label: 'Décisions',        icon: ListChecks },
  { to: '/responses', label: 'Réponses',         icon: Inbox },
  { to: '/imports',   label: 'Imports Odoo',     icon: Upload },
];

export default function Layout() {
  const [user, setUser] = useState<User | null>(null);
  const navigate = useNavigate();

  useEffect(() => { fetchMe().then(setUser).catch(() => null); }, []);

  async function handleLogout() {
    await logout();
    navigate('/login');
  }

  return (
    <div className="flex min-h-screen bg-slate-50">
      <aside className="w-64 bg-primary text-white flex flex-col">
        <div className="px-6 py-6 border-b border-white/10">
          <Link to="/dashboard" className="text-xl font-bold">Satisfaction</Link>
          <div className="text-xs opacity-80 mt-1">MEDIANET</div>
        </div>
        <nav className="flex-1 px-3 py-4 space-y-1">
          {navItems.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                `flex items-center gap-3 px-3 py-2 rounded-md text-sm transition ${
                  isActive ? 'bg-white/15 font-semibold' : 'hover:bg-white/10'
                }`
              }
            >
              <Icon size={18} /> {label}
            </NavLink>
          ))}
        </nav>
        <div className="px-4 py-4 border-t border-white/10 text-sm">
          {user && (
            <>
              <div className="font-semibold truncate">{user.full_name}</div>
              <div className="text-xs opacity-80">{user.email}</div>
              <div className="text-xs opacity-60 mt-1">
                {user.role}{user.department_code ? ` · ${user.department_code}` : ''}
              </div>
              <button
                onClick={handleLogout}
                className="mt-3 flex items-center gap-2 text-xs opacity-80 hover:opacity-100"
              >
                <LogOut size={14} /> Se déconnecter
              </button>
            </>
          )}
        </div>
      </aside>
      <main className="flex-1 p-8 overflow-auto">
        <Outlet />
      </main>
    </div>
  );
}
