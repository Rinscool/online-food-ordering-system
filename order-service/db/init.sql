-- =====================================================================
-- Order Service - MySQL 8.0
-- Database: order_db
-- Chạy tự động khi mount vào /docker-entrypoint-initdb.d/ của container mysql
-- =====================================================================
SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS order_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE order_db;

CREATE TABLE IF NOT EXISTS orders (
    id               VARCHAR(36)    NOT NULL,
    user_id          VARCHAR(36)    NOT NULL,                  -- id user đặt đơn (auth_db.users.id)
    restaurant_id    VARCHAR(36)    NOT NULL,                  -- id nhà hàng (restaurant_db.restaurants.id)
    delivery_address VARCHAR(255)   NOT NULL,
    note             TEXT           NULL,
    subtotal         DECIMAL(12,0)  NOT NULL,                  -- tiền món, VND
    delivery_fee     DECIMAL(12,0)  NOT NULL DEFAULT 0,        -- phí ship
    total            DECIMAL(12,0)  NOT NULL,                  -- subtotal + delivery_fee
    status           VARCHAR(20)    NOT NULL DEFAULT 'PENDING_PAYMENT',
    payment_id       VARCHAR(36)    NULL,                      -- transaction id bên Payment Service
    failure_reason   VARCHAR(255)   NULL,
    created_at       DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT chk_order_status CHECK (status IN (
        'PENDING_PAYMENT', 'PAID', 'PREPARING', 'DELIVERING', 'DELIVERED', 'CANCELLED'
    )),
    CONSTRAINT chk_order_amount CHECK (subtotal >= 0 AND delivery_fee >= 0 AND total >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS order_items (
    id            BIGINT         NOT NULL AUTO_INCREMENT,
    order_id      VARCHAR(36)    NOT NULL,
    menu_item_id  VARCHAR(36)    NOT NULL,                     -- id món (restaurant_db.menu_items.id)
    item_name     VARCHAR(100)   NOT NULL,                     -- tên món lúc đặt (lưu snapshot, món đổi tên sau cũng không ảnh hưởng đơn cũ)
    unit_price    DECIMAL(12,0)  NOT NULL,                     -- giá lúc đặt (lấy từ Restaurant Service)
    quantity      INT            NOT NULL,
    line_total    DECIMAL(12,0)  NOT NULL,                     -- unit_price * quantity
    PRIMARY KEY (id),
    CONSTRAINT fk_order_item_order FOREIGN KEY (order_id) REFERENCES orders (id),
    CONSTRAINT chk_order_item_qty CHECK (quantity >= 1),
    CONSTRAINT chk_order_item_price CHECK (unit_price > 0 AND line_total > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- Không seed đơn hàng mẫu: đơn được tạo qua API (POST /api/v1/orders).
