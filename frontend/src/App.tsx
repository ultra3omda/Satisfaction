import { Navigate, Route, Routes } from 'react-router-dom';
import Login from './pages/Login';
import Dashboard from './pages/Dashboard';
import Clients from './pages/Clients';
import Templates from './pages/Templates';
import Decisions from './pages/Decisions';
import Imports from './pages/Imports';
import CycleDetail from './pages/CycleDetail';
import CyclePreview from './pages/CyclePreview';
import Drafts from './pages/Drafts';
import Responses from './pages/Responses';
import ProtectedRoute from './components/ProtectedRoute';
import Layout from './components/Layout';

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route element={<ProtectedRoute><Layout /></ProtectedRoute>}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/clients" element={<Clients />} />
        <Route path="/templates" element={<Templates />} />
        <Route path="/decisions" element={<Decisions />} />
        <Route path="/drafts" element={<Drafts />} />
        <Route path="/responses" element={<Responses />} />
        <Route path="/imports" element={<Imports />} />
        <Route path="/cycles/:id" element={<CycleDetail />} />
        <Route path="/cycles/:id/preview" element={<CyclePreview />} />
      </Route>
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
