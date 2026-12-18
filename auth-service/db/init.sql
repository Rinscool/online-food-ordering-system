-- Auth Service - init.sql (MySQL 8.0)
-- File nay duoc mount vao container mysql luc khoi tao (docker-compose).
-- Tao DB auth_db + bang users + 3 tai khoan seed.
-- Mat khau seed DA BAM PBKDF2-HMAC-SHA256 (100000 vong), KHONG luu plaintext:
--   admin / admin123       (ADMIN)
--   owner1 / 123456        (RESTAURANT_OWNER)
--   customer1 / 123456     (CUSTOMER)
-- Dinh dang hash: pbkdf2_sha256$100000$<salt_hex>$<digest_hex>
-- (giong ham hash_password() trong main.py)

CREATE DATABASE IF NOT EXISTS auth_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE auth_db;

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    address VARCHAR(255) NULL,
    role ENUM('CUSTOMER', 'RESTAURANT_OWNER', 'ADMIN') NOT NULL DEFAULT 'CUSTOMER',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT IGNORE INTO users (id, username, password_hash, full_name, phone, email, address, role) VALUES
(UUID(), 'admin',
 'pbkdf2_sha256$100000$8b778e90cbdfb36dce44daffa6e6878d$865bc10ebb3835145478aa7816817f2234a435eee20161639f8127d8084f0603',
 'Quan tri vien', '0900000001', 'admin@food.local', '', 'ADMIN'),
(UUID(), 'owner1',
 'pbkdf2_sha256$100000$031687ef9110a8c765854de1f81f7f2b$097bd990092b88be1b0364e075576a63963463913d2f40e70403e17e68c794ea',
 'Chu quan mau', '0900000002', 'owner1@food.local', '', 'RESTAURANT_OWNER'),
(UUID(), 'customer1',
 'pbkdf2_sha256$100000$7c3ec2a0caf9a2db9d7af1fd2823665b$a0b03d5b89e9b6d5bd8e867203de541b90b8b0a7eadb9c832ba9727c7b9e3ce0',
 'Khach hang mau', '0900000003', 'customer1@food.local', '', 'CUSTOMER');
