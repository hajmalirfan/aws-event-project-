-- ============================================================
-- AWS Event Project - Database Schema (MySQL 8+)
-- Tables: employee, product, order, payment
-- Run:  mysql -u root -p < schema.sql
-- ============================================================

CREATE DATABASE IF NOT EXISTS aws_event_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE aws_event_db;

-- Drop in FK-safe order (children first)
DROP TABLE IF EXISTS payment;
DROP TABLE IF EXISTS `order`;
DROP TABLE IF EXISTS product;
DROP TABLE IF EXISTS employee;

-- ------------------------------------------------------------
-- employee
-- ------------------------------------------------------------
CREATE TABLE employee (
  employee_id   INT           NOT NULL AUTO_INCREMENT,
  first_name    VARCHAR(50)   NOT NULL,
  last_name     VARCHAR(50)   NOT NULL,
  email         VARCHAR(120)  NOT NULL,
  phone         VARCHAR(20)   NULL,
  position      VARCHAR(60)   NULL,
  salary        DECIMAL(10,2) NULL,
  hire_date     DATE          NULL,
  is_active     TINYINT(1)    NOT NULL DEFAULT 1,
  created_at    TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (employee_id),
  UNIQUE KEY uq_employee_email (email)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- product
-- ------------------------------------------------------------
CREATE TABLE product (
  product_id    INT           NOT NULL AUTO_INCREMENT,
  name          VARCHAR(120)  NOT NULL,
  description   TEXT          NULL,
  category      VARCHAR(60)   NULL,
  price         DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  stock_qty     INT           NOT NULL DEFAULT 0,
  is_active     TINYINT(1)    NOT NULL DEFAULT 1,
  created_at    TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at    TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (product_id),
  KEY idx_product_category (category)
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- order  (reserved word -> always quoted with backticks)
-- ------------------------------------------------------------
CREATE TABLE `order` (
  order_id        INT           NOT NULL AUTO_INCREMENT,
  employee_id     INT           NULL,
  product_id      INT           NULL,
  customer_name   VARCHAR(120)  NOT NULL,
  customer_email  VARCHAR(120)  NULL,
  quantity        INT           NOT NULL DEFAULT 1,
  unit_price      DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  total_amount    DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  status          ENUM('pending','confirmed','shipped','delivered','cancelled')
                                NOT NULL DEFAULT 'pending',
  order_date      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  created_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at      TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (order_id),
  KEY idx_order_employee (employee_id),
  KEY idx_order_product (product_id),
  KEY idx_order_status (status),
  CONSTRAINT fk_order_employee FOREIGN KEY (employee_id)
    REFERENCES employee (employee_id)
    ON DELETE SET NULL ON UPDATE CASCADE,
  CONSTRAINT fk_order_product FOREIGN KEY (product_id)
    REFERENCES product (product_id)
    ON DELETE SET NULL ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ------------------------------------------------------------
-- payment
-- ------------------------------------------------------------
CREATE TABLE payment (
  payment_id       INT           NOT NULL AUTO_INCREMENT,
  order_id         INT           NOT NULL,
  amount           DECIMAL(10,2) NOT NULL,
  method           ENUM('cash','card','upi','netbanking','wallet')
                                 NOT NULL DEFAULT 'card',
  status           ENUM('pending','paid','failed','refunded')
                                 NOT NULL DEFAULT 'pending',
  transaction_ref  VARCHAR(100)  NULL,
  paid_at          DATETIME      NULL,
  created_at       TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at       TIMESTAMP     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (payment_id),
  KEY idx_payment_order (order_id),
  KEY idx_payment_status (status),
  CONSTRAINT fk_payment_order FOREIGN KEY (order_id)
    REFERENCES `order` (order_id)
    ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;
