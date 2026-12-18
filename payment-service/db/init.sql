-- Payment Service: tao DB + bang transactions.
-- Khong can seed: giao dich chi sinh ra khi Order Service tao don that.
CREATE DATABASE IF NOT EXISTS payment_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE payment_db;

CREATE TABLE IF NOT EXISTS transactions (
  id VARCHAR(36) PRIMARY KEY,
  order_id VARCHAR(36) NOT NULL UNIQUE,
  user_id VARCHAR(36) NULL,
  amount DECIMAL(12,0) NOT NULL,
  method ENUM('VNPAY','MOCK') NOT NULL DEFAULT 'MOCK',
  status ENUM('PENDING','SUCCESS','FAILED') NOT NULL DEFAULT 'PENDING',
  vnpay_txn_ref VARCHAR(64) NULL,
  provider_response TEXT NULL,
  -- 3 cot phu (ngoai bang hop dong): de mock-pay / vnpay-return / vnpay-ipn
  -- goi tiep delivery + notify vi luc do khong con thong tin don hang.
  restaurant_id VARCHAR(36) NULL,
  delivery_address VARCHAR(255) NULL,
  customer_email VARCHAR(255) NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_order_id (order_id),
  INDEX idx_status (status)
);
