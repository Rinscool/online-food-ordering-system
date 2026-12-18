import { useCallback, useEffect, useState } from 'react';
import { createMenuItem, createRestaurant, getMenu, getRestaurants, updateMenuItem, updateRestaurant } from '../api';
import { formatVND } from '../utils/format';

/**
 * Quản lý quán/menu (RESTAURANT_OWNER / ADMIN).
 * Lưu ý: API GET /restaurants không trả owner_id nên trang này cho chọn
 * bất kỳ quán nào trong danh sách (demo); quyền chủ quán do backend kiểm tra.
 */
export default function ManageRestaurantPage() {
  const [restaurants, setRestaurants] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [menu, setMenu] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [info, setInfo] = useState('');
  const [busy, setBusy] = useState(false);

  const [newRestaurant, setNewRestaurant] = useState({ name: '', address: '', phone: '', description: '' });
  const [newItem, setNewItem] = useState({ name: '', description: '', price: '', category: '' });
  const [priceEdits, setPriceEdits] = useState({});

  const loadRestaurants = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await getRestaurants({});
      setRestaurants(data);
      if (data.length > 0 && !selectedId) setSelectedId(data[0].id);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => { loadRestaurants(); }, [loadRestaurants]);

  const loadMenu = useCallback(async () => {
    if (!selectedId) return;
    try {
      setMenu(await getMenu(selectedId));
    } catch (err) {
      setError(err.message);
    }
  }, [selectedId]);

  useEffect(() => { loadMenu(); }, [loadMenu]);

  const selected = restaurants.find((r) => r.id === selectedId);

  const refresh = async () => {
    await loadRestaurants();
    await loadMenu();
  };

  const handleCreateRestaurant = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError('');
    setInfo('');
    try {
      const created = await createRestaurant(newRestaurant);
      setNewRestaurant({ name: '', address: '', phone: '', description: '' });
      setInfo(`Đã tạo quán ${created.name}.`);
      setSelectedId(created.id);
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleOpen = async () => {
    if (!selected) return;
    setBusy(true);
    setError('');
    try {
      await updateRestaurant(selected.id, { is_open: selected.is_open ? 0 : 1 });
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleCreateItem = async (e) => {
    e.preventDefault();
    if (!selectedId) return;
    setBusy(true);
    setError('');
    setInfo('');
    try {
      await createMenuItem(selectedId, { ...newItem, price: Number(newItem.price) });
      setNewItem({ name: '', description: '', price: '', category: '' });
      setInfo('Đã thêm món mới.');
      await loadMenu();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleItem = async (item) => {
    setError('');
    try {
      await updateMenuItem(item.id, { is_available: item.is_available ? 0 : 1 });
      await loadMenu();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleSavePrice = async (item) => {
    const price = Number(priceEdits[item.id]);
    if (!price || price <= 0) return;
    setError('');
    try {
      await updateMenuItem(item.id, { price });
      setPriceEdits((p) => {
        const copy = { ...p };
        delete copy[item.id];
        return copy;
      });
      await loadMenu();
    } catch (err) {
      setError(err.message);
    }
  };

  if (loading) return <div className="container py-4"><p className="text-muted">Đang tải...</p></div>;

  return (
    <div className="container py-4">
      <h4 className="fw-bold mb-3">Quản lý quán &amp; menu</h4>
      {error && <div className="alert alert-danger">{error}</div>}
      {info && <div className="alert alert-info">{info}</div>}

      <div className="row g-4">
        <div className="col-md-5">
          <div className="card mb-3">
            <div className="card-body">
              <h6 className="fw-bold">Mở quán mới</h6>
              <form onSubmit={handleCreateRestaurant}>
                <input className="form-control mb-2" placeholder="Tên quán" value={newRestaurant.name} onChange={(e) => setNewRestaurant({ ...newRestaurant, name: e.target.value })} required />
                <input className="form-control mb-2" placeholder="Địa chỉ" value={newRestaurant.address} onChange={(e) => setNewRestaurant({ ...newRestaurant, address: e.target.value })} required />
                <input className="form-control mb-2" placeholder="Số điện thoại" value={newRestaurant.phone} onChange={(e) => setNewRestaurant({ ...newRestaurant, phone: e.target.value })} required />
                <input className="form-control mb-2" placeholder="Mô tả" value={newRestaurant.description} onChange={(e) => setNewRestaurant({ ...newRestaurant, description: e.target.value })} />
                <button className="btn btn-primary w-100" disabled={busy}>Tạo quán</button>
              </form>
            </div>
          </div>

          <div className="card">
            <div className="card-body">
              <h6 className="fw-bold">Chọn quán để quản lý</h6>
              <select className="form-select mb-2" value={selectedId} onChange={(e) => setSelectedId(e.target.value)}>
                {restaurants.map((r) => (
                  <option key={r.id} value={r.id}>{r.name}</option>
                ))}
              </select>
              {selected && (
                <div className="d-flex justify-content-between align-items-center">
                  <span className={`badge ${selected.is_open ? 'badge-gold' : 'bg-secondary'}`}>
                    {selected.is_open ? 'Đang mở' : 'Đã đóng'}
                  </span>
                  <button className="btn btn-sm btn-outline-primary" onClick={handleToggleOpen} disabled={busy}>
                    {selected.is_open ? 'Đóng quán' : 'Mở quán'}
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="col-md-7">
          <div className="card mb-3">
            <div className="card-body">
              <h6 className="fw-bold">Thêm món mới</h6>
              <form onSubmit={handleCreateItem}>
                <div className="row g-2">
                  <div className="col-6"><input className="form-control" placeholder="Tên món" value={newItem.name} onChange={(e) => setNewItem({ ...newItem, name: e.target.value })} required /></div>
                  <div className="col-6"><input className="form-control" placeholder="Danh mục (VD: Món chính)" value={newItem.category} onChange={(e) => setNewItem({ ...newItem, category: e.target.value })} required /></div>
                  <div className="col-8"><input className="form-control" placeholder="Mô tả" value={newItem.description} onChange={(e) => setNewItem({ ...newItem, description: e.target.value })} /></div>
                  <div className="col-4"><input className="form-control" type="number" min="0" placeholder="Giá (VND)" value={newItem.price} onChange={(e) => setNewItem({ ...newItem, price: e.target.value })} required /></div>
                </div>
                <button className="btn btn-primary w-100 mt-2" disabled={busy || !selectedId}>Thêm món</button>
              </form>
            </div>
          </div>

          <div className="card">
            <div className="card-body">
              <h6 className="fw-bold">Menu — {selected?.name || ''}</h6>
              {menu.length === 0 && <p className="text-muted mb-0">Quán chưa có món nào.</p>}
              <ul className="list-group">
                {menu.map((item) => (
                  <li key={item.id} className="list-group-item d-flex justify-content-between align-items-center gap-2 flex-wrap">
                    <div>
                      <div className="fw-semibold">{item.name} <span className="text-muted small">· {item.category}</span></div>
                      <div className="small text-muted">{item.description}</div>
                    </div>
                    <div className="d-flex align-items-center gap-2">
                      <input
                        className="form-control form-control-sm"
                        style={{ width: 110 }}
                        type="number"
                        min="0"
                        value={priceEdits[item.id] ?? item.price}
                        onChange={(e) => setPriceEdits((p) => ({ ...p, [item.id]: e.target.value }))}
                      />
                      <button className="btn btn-sm btn-outline-primary" onClick={() => handleSavePrice(item)}>Lưu giá</button>
                      <button className="btn btn-sm btn-outline-primary" onClick={() => handleToggleItem(item)}>
                        {item.is_available ? 'Ẩn món' : 'Hiện món'}
                      </button>
                      <span className="small text-muted">{formatVND(item.price)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
