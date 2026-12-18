import { NavLink, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

const ROLE_LABEL = { CUSTOMER: 'Khách hàng', RESTAURANT_OWNER: 'Chủ quán', ADMIN: 'Quản trị' };

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  const canManage = user?.role === 'RESTAURANT_OWNER' || user?.role === 'ADMIN';

  return (
    <nav className="navbar navbar-expand navbar-ink sticky-top">
      <div className="container">
        <span className="navbar-brand fw-bold">FoodOrder</span>
        <ul className="navbar-nav me-auto">
          <li className="nav-item">
            <NavLink className="nav-link" to="/">Nhà hàng</NavLink>
          </li>
          <li className="nav-item">
            <NavLink className="nav-link" to="/orders">Đơn của tôi</NavLink>
          </li>
          {canManage && (
            <li className="nav-item">
              <NavLink className="nav-link" to="/manage">Quản lý quán</NavLink>
            </li>
          )}
        </ul>
        <span className="navbar-text me-3 d-none d-md-inline">
          {user?.username} · {ROLE_LABEL[user?.role] || user?.role}
        </span>
        <button className="btn btn-sm btn-outline-primary" onClick={handleLogout}>Đăng xuất</button>
      </div>
    </nav>
  );
}
