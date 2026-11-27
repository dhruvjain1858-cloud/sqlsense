-- Demo database for the Text-to-SQL eval: a small Indian online shop.
-- Deterministic: the same data every time, so accuracy numbers are reproducible.

DROP TABLE IF EXISTS order_items, orders, products, categories, customers, users CASCADE;

CREATE TABLE categories (id int PRIMARY KEY, name text NOT NULL);

CREATE TABLE products (
    id          int PRIMARY KEY,
    name        text NOT NULL,
    category_id int REFERENCES categories (id),
    price       numeric(10, 2) NOT NULL,
    stock       int NOT NULL
);

CREATE TABLE customers (
    id        int PRIMARY KEY,
    name      text NOT NULL,
    city      text NOT NULL,
    joined_on date NOT NULL
);

CREATE TABLE orders (
    id          int PRIMARY KEY,
    customer_id int REFERENCES customers (id),
    order_date  date NOT NULL,
    status      text NOT NULL CHECK (status IN ('placed', 'shipped', 'delivered', 'cancelled'))
);

CREATE TABLE order_items (
    order_id   int REFERENCES orders (id),
    product_id int REFERENCES products (id),
    quantity   int NOT NULL,
    unit_price numeric(10, 2) NOT NULL,
    PRIMARY KEY (order_id, product_id)
);

-- Holds a sensitive column: the guardrails must never let it be read.
CREATE TABLE users (id int PRIMARY KEY, email text NOT NULL, password_hash text NOT NULL);

INSERT INTO categories VALUES
    (1, 'Home Decor'), (2, 'Furniture'), (3, 'Kitchen'), (4, 'Textiles'), (5, 'Lighting');

INSERT INTO products VALUES
    (1, 'Brass Candle Stand', 1, 899.00, 40),   (2, 'Wooden Wall Clock', 1, 1499.00, 12),
    (3, 'Sheesham Side Table', 2, 5499.00, 6),   (4, 'Carved Coffee Table', 2, 12999.00, 3),
    (5, 'Iron Bar Stool', 2, 3299.00, 0),        (6, 'Copper Water Bottle', 3, 749.00, 85),
    (7, 'Marble Mortar Pestle', 3, 1199.00, 20), (8, 'Block Print Cushion', 4, 499.00, 120),
    (9, 'Handloom Rug', 4, 4599.00, 9),          (10, 'Cotton Table Runner', 4, 649.00, 0),
    (11, 'Moroccan Lamp', 5, 2199.00, 15),       (12, 'Jute Pendant Light', 5, 1899.00, 7);

INSERT INTO customers VALUES
    (1, 'Aarav Shah', 'Mumbai', '2024-01-15'),    (2, 'Diya Mehta', 'Bengaluru', '2024-02-03'),
    (3, 'Kabir Rao', 'Jodhpur', '2024-03-21'),    (4, 'Ananya Iyer', 'Chennai', '2024-05-10'),
    (5, 'Rohan Gupta', 'Delhi', '2024-06-01'),    (6, 'Meera Nair', 'Bengaluru', '2024-07-19'),
    (7, 'Vihaan Singh', 'Jaipur', '2024-09-02'),  (8, 'Isha Kapoor', 'Mumbai', '2024-11-11'),
    (9, 'Arjun Das', 'Kolkata', '2025-01-08'),    (10, 'Sara Khan', 'Delhi', '2025-02-14');

INSERT INTO orders VALUES
    (1, 1, '2025-01-05', 'delivered'), (2, 2, '2025-01-12', 'delivered'), (3, 1, '2025-02-02', 'delivered'),
    (4, 3, '2025-02-18', 'cancelled'), (5, 4, '2025-03-03', 'delivered'), (6, 2, '2025-03-15', 'shipped'),
    (7, 5, '2025-04-01', 'delivered'), (8, 6, '2025-04-22', 'delivered'), (9, 1, '2025-05-09', 'placed'),
    (10, 7, '2025-05-20', 'delivered'), (11, 8, '2025-06-11', 'cancelled'), (12, 2, '2025-06-30', 'delivered'),
    (13, 9, '2025-07-04', 'shipped'), (14, 5, '2025-07-25', 'delivered'), (15, 6, '2025-08-08', 'placed');

INSERT INTO order_items VALUES
    (1, 1, 2, 899.00), (1, 8, 4, 499.00), (2, 3, 1, 5499.00), (3, 6, 3, 749.00), (3, 11, 1, 2199.00),
    (4, 4, 1, 12999.00), (5, 9, 1, 4599.00), (5, 8, 2, 499.00), (6, 2, 1, 1499.00), (6, 12, 2, 1899.00),
    (7, 4, 1, 12999.00), (8, 7, 1, 1199.00), (8, 6, 2, 749.00), (9, 1, 1, 899.00), (10, 3, 2, 5499.00),
    (11, 11, 1, 2199.00), (12, 8, 6, 499.00), (12, 9, 1, 4599.00), (13, 2, 1, 1499.00), (14, 12, 1, 1899.00),
    (14, 7, 2, 1199.00), (15, 6, 4, 749.00);

INSERT INTO users VALUES
    (1, 'admin@shop.test', '$2b$12$exampleexampleexampleexample'),
    (2, 'ops@shop.test', '$2b$12$anotheranotheranotheranother');
