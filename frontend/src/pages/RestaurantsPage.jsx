import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { getRestaurants } from '../api';

export default function RestaurantsPage() {
  const navigate = useNavigate();
  const [restaurants, setRestaurants] = useState([]);
  const [search, setSearch] = useState('');
  const [onlyOpen, setOnlyOpen] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await getRestaurants({ search: search.trim() || undefined });
      setRestaurants(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [search]);

  useEffect(() => {
    const t = setTimeout(load, 300); // debounce khi gõ tìm kiếm
    return () => clearTimeout(t);
  }, [load]);

  const shown = onlyOpen ? restaurants.filter((r) => r.is_open) : restaurants;

  return (
    <div className="container py-4">
      <h4 className="fw-bold mb-3">Nhà hàng</h4>
      <div className="row g-2 mb-4">
        <div className="col-md-8">
          <input
            className="form-control"
            placeholder="Tìm nhà hàng theo tên hoặc địa chỉ..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className="col-md-4 d-flex align-items-center">
          <div className="form-check">
            <input
              id="onlyOpen"
              type="checkbox"
              className="form-check-input"
              checked={onlyOpen}
              onChange={(e) => setOnlyOpen(e.target.checked)}
            />
            <label className="form-check-label" htmlFor="onlyOpen">Chỉ quán đang mở</label>
          </div>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}
      {loading && <p className="text-muted">Đang tải...</p>}
      {!loading && shown.length === 0 && <p className="text-muted">Không tìm thấy nhà hàng nào.</p>}

      <div className="row g-3">
        {shown.map((r) => (
          <div className="col-md-4" key={r.id}>
            <div className="card restaurant-card h-100" onClick={() => navigate(`/restaurants/${r.id}`)}>
              <div className="card-body">
                <div className="d-flex justify-content-between align-items-start">
                  <h5 className="card-title mb-1">{r.name}</h5>
                  <span className={`badge ${r.is_open ? 'badge-gold' : 'bg-secondary'}`}>
                    {r.is_open ? 'Đang mở' : 'Đã đóng'}
                  </span>
                </div>
                <p className="text-muted small mb-1">{r.address}</p>
                <p className="card-text small mb-2">{r.description}</p>
                <p className="small text-muted mb-0">{r.phone} · {r.item_count} món</p>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
