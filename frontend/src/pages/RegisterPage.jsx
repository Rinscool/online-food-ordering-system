import { useState } from 'react';
import { Link, Navigate, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';

export default function RegisterPage() {
  const { user, signUp } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    username: '',
    password: '',
    full_name: '',
    email: '',
    phone: '',
    address: '',
    role: 'CUSTOMER',
  });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const handleSubmit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      await signUp({
        username: form.username.trim(),
        password: form.password,
        full_name: form.full_name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        address: form.address.trim(),
        role: form.role,
      });
      navigate('/');
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <div className="container" style={{ maxWidth: 480, paddingTop: '6vh' }}>
      <div className="card shadow-sm">
        <div className="card-body p-4">
          <h4 className="text-center fw-bold mb-1" style={{ color: 'var(--ink-gold)' }}>Đăng ký tài khoản</h4>
          <p className="text-center text-muted mb-4">Tạo tài khoản để đặt món và theo dõi đơn hàng</p>
          <form onSubmit={handleSubmit}>
            <div className="mb-3">
              <label className="form-label" htmlFor="username">Tên đăng nhập</label>
              <input id="username" className="form-control" value={form.username} onChange={set('username')} autoFocus required />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="password">Mật khẩu</label>
              <input id="password" type="password" className="form-control" value={form.password} onChange={set('password')} required />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="full_name">Họ và tên</label>
              <input id="full_name" className="form-control" value={form.full_name} onChange={set('full_name')} required />
            </div>
            <div className="row">
              <div className="col-6 mb-3">
                <label className="form-label" htmlFor="email">Email</label>
                <input id="email" type="email" className="form-control" value={form.email} onChange={set('email')} required />
              </div>
              <div className="col-6 mb-3">
                <label className="form-label" htmlFor="phone">Số điện thoại</label>
                <input id="phone" className="form-control" value={form.phone} onChange={set('phone')} required />
              </div>
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="address">Địa chỉ</label>
              <input id="address" className="form-control" value={form.address} onChange={set('address')} placeholder="Số nhà, đường, phường..." />
            </div>
            <div className="mb-3">
              <label className="form-label" htmlFor="role">Loại tài khoản</label>
              <select id="role" className="form-select" value={form.role} onChange={set('role')}>
                <option value="CUSTOMER">Khách hàng — đặt món</option>
                <option value="RESTAURANT_OWNER">Chủ quán — mở quán, quản lý menu</option>
              </select>
            </div>
            {error && <div className="alert alert-danger py-2">{error}</div>}
            <button className="btn btn-primary w-100" disabled={busy}>
              {busy ? 'Đang đăng ký…' : 'Đăng ký'}
            </button>
          </form>
          <p className="small text-muted text-center mt-3 mb-0">
            Đã có tài khoản? <Link to="/login">Đăng nhập</Link>
          </p>
        </div>
      </div>
    </div>
  );
}
