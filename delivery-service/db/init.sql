-- Delivery Service: tao DB + bang deliveries.
-- Khong can seed: shipment chi sinh ra khi co don hang da thanh toan.
CREATE DATABASE IF NOT EXISTS delivery_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE delivery_db;

CREATE TABLE IF NOT EXISTS deliveries (
  id VARCHAR(36) PRIMARY KEY,
  order_id VARCHAR(36) NOT NULL UNIQUE,
  restaurant_id VARCHAR(36) NOT NULL,
  delivery_address VARCHAR(255) NOT NULL,
  courier_name VARCHAR(100) NOT NULL,
  fee DECIMAL(12,0) NOT NULL,
  distance_km DECIMAL(5,2) NOT NULL,
  estimated_minutes INT NOT NULL,
  status ENUM('CREATED','PICKED_UP','DELIVERING','DELIVERED','CANCELLED') NOT NULL DEFAULT 'CREATED',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_order_id (order_id),
  INDEX idx_status (status)
);
