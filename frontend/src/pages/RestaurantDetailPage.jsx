import { useEffect, useMemo, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { getRestaurant } from '../api';
import { formatVND } from '../utils/format';

export default function RestaurantDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [restaurant, setRestaurant] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  // Giỏ hàng: {menu_item_id: quantity}
  const [cart, setCart] = useState({});

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const data = await getRestaurant(id);
        if (!cancelled) setRestaurant(data);
      } catch (err) {
        if (!cancelled) setError(err.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [id]);

  const menu = restaurant?.menu || [];
  const categories = useMemo(() => [...new Set(menu.map((m) => m.category || 'Khác'))], [menu]);

  const cartItems = useMemo(
    () =>
      Object.entries(cart)
        .filter(([, qty]) => qty > 0)
        .map(([menuItemId, quantity]) => {
          const item = menu.find((m) => m.id === menuItemId);
          return item ? { ...item, quantity } : null;
        })
        .filter(Boolean),
    [cart, menu],
  );
  const cartTotal = cartItems.reduce((sum, i) => sum + i.price * i.quantity, 0);
  const cartCount = cartItems.reduce((sum, i) => sum + i.quantity, 0);

  const changeQty = (item, delta) => {
    if (!item.is_available) return;
    setCart((c) => {
      const next = Math.max(0, (c[item.id] || 0) + delta);
      const copy = { ...c };
      if (next === 0) delete copy[item.id];
      else copy[item.id] = next;
      return copy;
    });
  };

  const goCheckout = () => {
    if (cartItems.length === 0) return;
    navigate('/checkout', {
      state: {
        restaurant: { id: restaurant.id, name: restaurant.name },
        items: cartItems.map((i) => ({ menu_item_id: i.id, item_name: i.name, unit_price: i.price, quantity: i.quantity })),
        subtotal: cartTotal,
      },
    });
  };

  if (loading) return <div className="container py-4"><p className="text-muted">Đang tải...</p></div>;
  if (error) return <div className="container py-4"><div className="alert alert-danger">{error}</div></div>;
  if (!restaurant) return null;

  return (
    <div className="container py-4">
      <button className="btn btn-sm btn-outline-primary mb-3" onClick={() => navigate('/')}>← Danh sách nhà hàng</button>
      <div className="d-flex justify-content-between align-items-start flex-wrap gap-2">
        <div>
          <h4 className="fw-bold mb-1">{restaurant.name}</h4>
          <p className="text-muted mb-1">{restaurant.address} · {restaurant.phone}</p>
          <p className="mb-0">{restaurant.description}</p>
        </div>
        <span className={`badge ${restaurant.is_open ? 'badge-gold' : 'bg-secondary'}`}>
          {restaurant.is_open ? 'Đang mở' : 'Đã đóng'}
        </span>
      </div>

      <hr />
      {categories.map((cat) => (
        <div key={cat} className="mb-4">
          <h5 className="fw-bold">{cat}</h5>
          <ul className="list-group">
            {menu.filter((m) => (m.category || 'Khác') === cat).map((item) => (
              <li key={item.id} className="list-group-item d-flex justify-content-between align-items-center gap-3">
                <div>
                  <div className="fw-semibold">{item.name}</div>
                  <div className="small text-muted">{item.description}</div>
                  <div style={{ color: 'var(--ink-gold)' }}>{formatVND(item.price)}</div>
                </div>
                <div className="d-flex align-items-center gap-2">
                  {!item.is_available && <span className="badge bg-secondary">Hết món</span>}
                  {item.is_available && (
                    <>
                      <button className="btn btn-sm btn-outline-primary" onClick={() => changeQty(item, -1)} disabled={!cart[item.id]}>−</button>
                      <span style={{ minWidth: 20, textAlign: 'center' }}>{cart[item.id] || 0}</span>
                      <button className="btn btn-sm btn-outline-primary" onClick={() => changeQty(item, 1)}>+</button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      ))}

      {cartCount > 0 && (
        <div className="card sticky-bottom p-3" style={{ bottom: 16 }}>
          <div className="d-flex justify-content-between align-items-center">
            <div>
              <strong>{cartCount} món</strong>
              <span className="text-muted"> · Tạm tính: </span>
              <strong style={{ color: 'var(--ink-gold)' }}>{formatVND(cartTotal)}</strong>
              <span className="text-muted small"> (chưa tính phí giao hàng)</span>
            </div>
            <button className="btn btn-primary" onClick={goCheckout} disabled={!restaurant.is_open}>
              Đặt hàng
            </button>
          </div>
          {!restaurant.is_open && <p className="text-muted small mb-0 mt-2">Quán hiện đã đóng, không thể đặt món.</p>}
        </div>
      )}
    </div>
  );
}
