-- =====================================================================
-- Restaurant Service - MySQL 8.0
-- Database: restaurant_db
-- Chạy tự động khi mount vào /docker-entrypoint-initdb.d/ của container mysql
-- =====================================================================
SET NAMES utf8mb4;
CREATE DATABASE IF NOT EXISTS restaurant_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE restaurant_db;

CREATE TABLE IF NOT EXISTS restaurants (
    id          VARCHAR(36)    NOT NULL,
    owner_id    VARCHAR(36)    NULL,                        -- id user chủ quán (auth_db.users.id), 'owner1' ở seed
    name        VARCHAR(100)   NOT NULL,
    address     VARCHAR(255)   NOT NULL,
    phone       VARCHAR(20)    NOT NULL,
    description TEXT           NULL,
    latitude    DECIMAL(10,7)  NULL,
    longitude   DECIMAL(10,7)  NULL,
    is_open     TINYINT(1)     NOT NULL DEFAULT 1,
    created_at  DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at  DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS menu_items (
    id            VARCHAR(36)    NOT NULL,
    restaurant_id VARCHAR(36)    NOT NULL,
    name          VARCHAR(100)   NOT NULL,
    description   TEXT           NULL,
    price         DECIMAL(12,0)  NOT NULL,                  -- VND, số nguyên
    category      VARCHAR(50)    NOT NULL DEFAULT '',
    image_url     VARCHAR(255)   NULL,
    is_available  TINYINT(1)     NOT NULL DEFAULT 1,
    created_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (id),
    CONSTRAINT fk_menu_restaurant FOREIGN KEY (restaurant_id) REFERENCES restaurants (id),
    CONSTRAINT chk_menu_price CHECK (price > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- Seed data: 3 nhà hàng, mỗi quán 4 món (tổng 12 món, giá 15000-65000).
-- Id cố định để Order Service / test tham chiếu được.
-- 1 món is_available = 0 (Chả cốm) để test luồng ITEM_UNAVAILABLE.
-- ---------------------------------------------------------------------
INSERT IGNORE INTO restaurants (id, owner_id, name, address, phone, description, latitude, longitude, is_open) VALUES
    ('10000000-0000-0000-0000-000000000001', 'owner1', 'Cơm Gà Bà Buội', '12 Trần Phú, Nha Trang', '0901111111', 'Cơm gà xối mỡ, cơm gà luộc chuẩn vị Nha Trang', 12.2388000, 109.1967000, 1),
    ('10000000-0000-0000-0000-000000000002', 'owner1', 'Bún Chả Hà Nội', '45 Yersin, Nha Trang', '0902222222', 'Bún chả, nem rán đúng vị Hà Nội', 12.2456000, 109.1915000, 1),
    ('10000000-0000-0000-0000-000000000003', 'owner1', 'Trà Sữa Toco', '8 Lê Thánh Tôn, Nha Trang', '0903333333', 'Trà sữa trân châu đường đen, trà trái cây', 12.2412000, 109.1938000, 1);

INSERT IGNORE INTO menu_items (id, restaurant_id, name, description, price, category, image_url, is_available) VALUES
    -- Cơm Gà Bà Buội
    ('20000000-0000-0000-0000-000000000101', '10000000-0000-0000-0000-000000000001', 'Cơm gà xối mỡ', 'Cơm gà giòn da, kèm canh', 35000, 'Món chính', NULL, 1),
    ('20000000-0000-0000-0000-000000000102', '10000000-0000-0000-0000-000000000001', 'Cơm gà luộc', 'Gà luộc mềm, nước mắm gừng', 30000, 'Món chính', NULL, 1),
    ('20000000-0000-0000-0000-000000000103', '10000000-0000-0000-0000-000000000001', 'Gỏi gà xé phay', 'Gỏi gà hành tây, rau răm', 45000, 'Khai vị', NULL, 1),
    ('20000000-0000-0000-0000-000000000104', '10000000-0000-0000-0000-000000000001', 'Canh gà lá giang', 'Canh chua lá giang', 25000, 'Canh', NULL, 1),
    -- Bún Chả Hà Nội
    ('20000000-0000-0000-0000-000000000201', '10000000-0000-0000-0000-000000000002', 'Bún chả Hà Nội', 'Chả nướng than hoa, nước chấm', 40000, 'Món chính', NULL, 1),
    ('20000000-0000-0000-0000-000000000202', '10000000-0000-0000-0000-000000000002', 'Nem rán', 'Nem rán giòn, 2 cái', 15000, 'Khai vị', NULL, 1),
    ('20000000-0000-0000-0000-000000000203', '10000000-0000-0000-0000-000000000002', 'Bún chả đặc biệt', 'Thêm chả + nem, phần lớn', 55000, 'Món chính', NULL, 1),
    ('20000000-0000-0000-0000-000000000204', '10000000-0000-0000-0000-000000000002', 'Chả cốm', 'Chả cốm Hà Nội', 20000, 'Khai vị', NULL, 0),
    -- Trà Sữa Toco
    ('20000000-0000-0000-0000-000000000301', '10000000-0000-0000-0000-000000000003', 'Trà sữa trân châu đường đen', 'Size M, trân châu đường đen', 32000, 'Trà sữa', NULL, 1),
    ('20000000-0000-0000-0000-000000000302', '10000000-0000-0000-0000-000000000003', 'Trà sữa matcha', 'Matcha Nhật, ít ngọt', 35000, 'Trà sữa', NULL, 1),
    ('20000000-0000-0000-0000-000000000303', '10000000-0000-0000-0000-000000000003', 'Trà đào cam sả', 'Trà đào, cam tươi, sả', 28000, 'Trà trái cây', NULL, 1),
    ('20000000-0000-0000-0000-000000000304', '10000000-0000-0000-0000-000000000003', 'Trà sữa khoai môn', 'Khoai môn dẻo, size L', 65000, 'Trà sữa', NULL, 1);
