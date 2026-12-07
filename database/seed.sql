-- ============================================================
-- AWS Event Project - Sample Data (optional, for API testing)
-- Run after schema.sql:  mysql -u root -p aws_event_db < seed.sql
-- ============================================================

USE aws_event_db;

INSERT INTO employee (first_name, last_name, email, phone, position, salary, hire_date) VALUES
('Hajmal', 'Irfan',  'hajmal@example.com', '9876543210', 'Manager',  55000.00, '2024-01-15'),
('Aisha',  'Khan',   'aisha@example.com',  '9876500011', 'Cashier',  28000.00, '2024-03-01'),
('Rahul',  'Sharma', 'rahul@example.com',  '9876500022', 'Sales Rep',30000.00, '2024-06-10');

INSERT INTO product (name, description, category, price, stock_qty) VALUES
('Wireless Mouse',   '2.4GHz optical wireless mouse', 'Electronics', 799.00,  120),
('Mechanical Keyboard', 'RGB backlit mechanical keyboard', 'Electronics', 2499.00, 45),
('Notebook A5',      '200-page ruled notebook',       'Stationery',   99.00,  500),
('USB-C Cable',      '1m fast-charge USB-C cable',    'Accessories',  349.00, 200);

INSERT INTO `order` (employee_id, product_id, customer_name, customer_email, quantity, unit_price, total_amount, status) VALUES
(3, 1, 'Priya Verma',  'priya@example.com',  2, 799.00,  1598.00, 'delivered'),
(2, 3, 'Arjun Nair',   'arjun@example.com',  5, 99.00,   495.00,  'confirmed'),
(3, 2, 'Sara Ali',     'sara@example.com',   1, 2499.00, 2499.00, 'shipped'),
(1, 4, 'Vikram Rao',   'vikram@example.com', 3, 349.00,  1047.00, 'pending');

INSERT INTO payment (order_id, amount, method, status, transaction_ref, paid_at) VALUES
(1, 1598.00, 'upi',  'paid',    'TXN-100001', '2024-07-01 10:15:00'),
(2, 495.00,  'card', 'paid',    'TXN-100002', '2024-07-02 12:40:00'),
(3, 2499.00, 'card', 'paid',    'TXN-100003', '2024-07-03 09:05:00'),
(4, 1047.00, 'cash', 'pending', NULL,         NULL);
