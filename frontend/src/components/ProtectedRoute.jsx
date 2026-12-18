import { Navigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

/** Chặn route khi chưa đăng nhập; roles (nếu có) giới hạn theo role. */
export default function ProtectedRoute({ children, roles }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role)) return <Navigate to="/" replace />;
  return children;
}
