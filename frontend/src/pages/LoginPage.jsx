import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { USE_MOCK } from '../config';

export default function LoginPage() {
  const { user, signIn } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await signIn(username.trim(), password);
      navigate('/');
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="container" style={{ maxWidth: 420, paddingTop: '10vh' }}>
      <div className="card shadow-sm">
        <div className="card-body p-4">
          <h4 className="text-center fw-bold mb-1" style={{ color: 'var(--ink-gold)' }}>FoodOrder</h4>
          <p className="text-center text-muted mb-4">Đăng nhập để đặt món</p>
          <form onSubmit={handleSubmit}>
            <div className="mb-3">
              <label className="form-label" htmlFor="username">Tên đăng nhập</label>
              <input id="username" className="form-control" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="password">Mật khẩu</label>
              <input id="password" type="password" className="form-control" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </div>
            {error && <div className="alert alert-danger py-2">{error}</div>}
            <button className="btn btn-primary w-100" disabled={busy}>
              {busy ? 'Đang đăng nhập…' : 'Đăng nhập'}
            </button>
          </form>
          <p className="small text-muted text-center mt-3 mb-0">
            Chưa có tài khoản? <Link to="/register">Đăng ký</Link>
          </p>
          {USE_MOCK && (
            <p className="small text-muted text-center mt-3 mb-0">
              Tài khoản demo: <code>customer1</code> / <code>123456</code> (chủ quán: <code>owner1</code>, admin: <code>admin</code> / <code>admin123</code>)
            </p>
          )}
        </div>
      </div>
    </div>
  );
}
